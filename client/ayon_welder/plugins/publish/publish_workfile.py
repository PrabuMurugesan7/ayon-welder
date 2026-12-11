"""Collect, validate, and stage a native Welder workfile."""

import json
from math import isclose
from pathlib import Path
from shutil import copy2

import pyblish.api
from ayon_core.pipeline import registered_host
from ayon_core.pipeline.publish import Extractor, PublishValidationError
from ayon_welder.validation import skip_product_validation


class CollectWelderWorkfile(pyblish.api.ContextPlugin):
    label = "Collect Welder Workfile"
    hosts = ["welder"]
    order = pyblish.api.CollectorOrder - 0.45

    def process(self, context):
        context.data["currentFile"] = registered_host().get_current_workfile()


class ValidateWelderWorkfile(pyblish.api.InstancePlugin):
    label = "Validate Welder Workfile"
    hosts = ["welder"]
    families = ["workfile"]
    order = pyblish.api.ValidatorOrder

    def process(self, instance):
        current_file = instance.context.data.get("currentFile")
        if not current_file or Path(current_file).suffix.lower() != ".weld":
            raise PublishValidationError("Save a .weld workfile before publishing.")
        if not Path(current_file).is_file():
            raise PublishValidationError("The current .weld file is unavailable on disk.")


class ValidateWelderShotSettings(pyblish.api.InstancePlugin):
    label = "Validate Welder Shot Settings"
    hosts = ["welder"]
    families = ["workfile"]
    order = pyblish.api.ValidatorOrder + 0.01

    def process(self, instance):
        settings = instance.context.data.get("project_settings", {}).get("welder", {}).get("publish", {})
        if not settings.get("validate_shot_settings", True) or skip_product_validation(instance, settings):
            return
        folder = instance.data.get("folderEntity") or {}
        task = instance.data.get("taskEntity") or {}
        attributes = {
            key: value for entity in (folder, task)
            for key, value in entity.get("attrib", {}).items()
            if value is not None
        }
        expected = {
            knob: attributes[key]
            for knob, key in (
                ("width", "resolutionWidth"), ("height", "resolutionHeight"),
                ("pixel_aspect", "pixelAspect"), ("fps", "fps"),
            )
            if key in attributes and attributes[key] > 0
        }
        if "frameStart" in attributes:
            expected["first_frame"] = attributes["frameStart"] - attributes.get("handleStart", 0)
        if "frameEnd" in attributes:
            expected["last_frame"] = attributes["frameEnd"] + attributes.get("handleEnd", 0)
        actual = registered_host().welder.comp().info()
        differences = [
            f"{key}: {actual[key]} (expected {value})"
            for key, value in expected.items()
            if not isclose(actual[key], value, abs_tol=0.0001)
        ]
        if differences:
            raise PublishValidationError("Match the comp to the AYON shot settings:\n" + "\n".join(differences))


class ExtractWelderWorkfile(Extractor):
    label = "Extract Welder Workfile"
    hosts = ["welder"]
    families = ["workfile"]
    order = pyblish.api.ExtractorOrder + 0.05

    def process(self, instance):
        path = Path(instance.context.data["currentFile"])
        host = registered_host()
        if Path(host.get_current_workfile() or "") != path:
            raise RuntimeError("The active workfile changed during publish.")
        staging = self.staging_dir(instance)
        destination = Path(staging) / path.name
        farm_workfile = instance.data.pop("welderFarmWorkfile", None)
        if farm_workfile is None:
            host.save_workfile()
            copy2(path, destination)
        else:
            with destination.open("w", encoding="utf-8") as stream:
                json.dump(farm_workfile, stream, ensure_ascii=False, allow_nan=False)
        instance.data.setdefault("representations", []).append({
            "name": "weld",
            "ext": "weld",
            "files": path.name,
            "stagingDir": staging,
        })
