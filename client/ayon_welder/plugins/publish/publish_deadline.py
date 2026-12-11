"""Submit managed Welder sequences through the studio Deadline worker plug-in."""

import json
from pathlib import Path
from uuid import uuid4

import pyblish.api
from ayon_core.pipeline import registered_host
from ayon_core.pipeline.publish import Extractor, PublishValidationError
from ayon_core.pipeline.publish.lib import get_published_workfile_instance
from ayon_welder.deadline_version import deadline_welder_version
from ayon_welder.review import is_reviewable_render


def needs_welder_scene(instance):
    return not instance.data.get("welderExistingFiles") or is_reviewable_render(instance)


class ValidateWelderDeadline(pyblish.api.InstancePlugin):
    label = "Validate Welder Deadline Render"
    hosts = ["welder"]
    families = ["render", "prerender", "image"]
    targets = ["local"]
    order = pyblish.api.ValidatorOrder + 0.02

    def process(self, instance):
        if not instance.data.get("farm"):
            return
        if instance.data["productType"] == "image":
            raise PublishValidationError("Use Local to publish an Image Write.")
        job_info = instance.data.get("deadline", {}).get("job_info")
        if job_info is None:
            raise PublishValidationError(
                "Enable the Deadline addon and configure a matching Collect Deadline JobInfo profile."
            )
        try:
            deadline_welder_version(instance.data["deadline"].get("plugin_info_data"))
        except ValueError as exc:
            raise PublishValidationError(str(exc)) from exc
        if job_info.Frames or job_info.reuse_last_version:
            raise PublishValidationError(
                "Welder farm jobs use the validated Write range and overwrite matching work-area outputs. "
                "Clear the Deadline frame override and reuse-last-version options."
            )
        if needs_welder_scene(instance) and get_published_workfile_instance(instance.context) is None:
            raise PublishValidationError("Enable the workfile product in this publish to render on Deadline.")
        current_file = instance.context.data.get("currentFile")
        if not current_file:
            raise PublishValidationError("Save the comp in the AYON work area before using Deadline.")
        node_name, first, _last, _extension, _padding = instance.data["welderWrite"]
        if any(c in node_name for c in (",", '"', "\n", "\r")):
            raise PublishValidationError("Rename the Write to remove commas, quotes, or line breaks.")
        node = registered_host().welder.comp()[node_name]
        if node["frame"].get(first) or any(
            node[knob].get(first)
            for knob in ("before_render", "before_frame", "after_frame", "after_render", "render_progress")
        ):
            raise PublishValidationError("Remove Write frame remapping and Python callbacks for Deadline.")
        anatomy = instance.context.data["anatomy"]
        for path in (current_file, node["file"].raw):
            if not anatomy.find_root_template_from_path(path)[0]:
                raise PublishValidationError(
                    f"Deadline needs a shared AYON project-root path: {path}"
                )


class StageWelderDeadline(Extractor):
    label = "Stage Welder Deadline Workfile"
    hosts = ["welder"]
    families = ["render", "prerender"]
    targets = ["local"]
    order = pyblish.api.ExtractorOrder

    def process(self, instance):
        if not instance.data.get("farm"):
            return
        node_name, first, last, extension, padding = instance.data["welderWrite"]
        host = registered_host()
        comp = host.welder.comp()
        source = Path(instance.context.data["currentFile"])
        if Path(host.get_current_workfile() or "") != source:
            raise RuntimeError("The active workfile changed during publish.")
        if needs_welder_scene(instance):
            workfile = get_published_workfile_instance(instance.context)
            data = workfile.data.get("welderFarmWorkfile")
            if data is None:
                host.save_workfile()
                data = json.loads(source.read_text(encoding="utf-8-sig"))
                project = data.setdefault("project", {})
                directory = project.get("project_directory", "")
                if not directory.startswith("/") and not Path(directory).is_absolute():
                    project["project_directory"] = (source.parent / directory).as_posix()
                workfile.data["welderFarmWorkfile"] = data
            write = next(
                node for node in data["nodes"]
                if node["name"] == node_name and node["type"] == "Write"
            )
        write_path = Path(comp[node_name]["file"].raw)
        output = write_path.parent
        output.mkdir(parents=True, exist_ok=True)
        basename = instance.data["productName"]
        pattern = output / f"{basename}.{'#' * padding}.{extension}"
        existing = instance.data.get("welderExistingFiles")
        if existing:
            expected_files = existing
            pattern = write_path
        else:
            write.setdefault("params", {}).update(
                file=pattern.as_posix(), file_type=extension,
                also_write="", read_file=False, create_directories=True,
            )
            expected_files = [
                (output / f"{basename}.{frame:0{padding}d}.{extension}").as_posix()
                for frame in range(first, last + 1)
            ]
            instance.data["welderFarmRender"] = True
        review = is_reviewable_render(instance)
        instance.data.update(
            outputDir=output.as_posix(), path=pattern.as_posix(),
            expectedFiles=expected_files,
            review=review, useSequenceForReview=False,
            frameStartHandle=first, frameEndHandle=last,
        )
        if review:
            self.stage_baking(instance, data, write, pattern, output, first, last, comp.info())

    def stage_baking(self, instance, data, write, pattern, output, first, last, info):
        addon_settings = instance.context.data.get("project_settings", {}).get("welder", {})
        settings = addon_settings.get("publish", {})
        display = settings.get("review_display") or "Rec.1886 Rec.709 - Display"
        view = settings.get("review_view") or "ACES 2.0 - SDR 100 nits (Rec.709)"
        movie = output / f"{instance.data['productName']}.baking.mov"
        suffix = uuid4().hex[:12]
        read_name, display_name, movie_name = (
            f"AYONReviewRead_{suffix}", f"AYONReviewDisplay_{suffix}", f"AYONReviewWrite_{suffix}"
        )
        original = write["params"]
        colorspace = "working" if original.get("raw") else original.get("colorspace", "default")
        if original.get("aces_compliant"):
            colorspace = "ACES2065-1"
        data["nodes"].extend([
            {"name": read_name, "type": "Read", "params": {
                "file": pattern.as_posix(), "colorspace": colorspace,
                "first": first, "last": last, "origfirst": first, "origlast": last,
            }},
            {"name": display_name, "type": "OCIODisplay", "inputs": [read_name], "params": {
                "in_colorspace": "working", "display": display, "view": view, "unpremult": True,
            }},
            {"name": movie_name, "type": "Write", "inputs": [display_name], "params": {
                "file": movie.as_posix(), "file_type": "mov", "codec": "prores 422 hq",
                "channels": "rgb", "colorspace": info["working_space"],
                "ycbcr_matrix": "rec709", "fps": instance.data["fps"], "create_directories": True,
            }},
        ])
        instance.data["welderFarmBake"] = {
            "write": movie_name, "movie": movie.as_posix(),
        }
        instance.data.setdefault("representations", []).append({
            "name": "review", "outputName": "review", "ext": "mov",
            "files": movie.name, "stagingDir": output.as_posix(),
            "tags": ["webreview", "burnin", "publish_on_farm", "welder_farm_review"],
        })
