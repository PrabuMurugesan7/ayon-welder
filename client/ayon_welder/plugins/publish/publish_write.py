"""Render AYON-managed Write nodes locally into publish staging."""

from pathlib import Path
import re
from tempfile import mkdtemp

import pyblish.api
from ayon_core.pipeline import registered_host
from ayon_core.pipeline.publish import Extractor, PublishValidationError
from ayon_welder.output_group import managed_outputs, output_write
from ayon_welder.review import is_reviewable_render
from ayon_welder.validation import skip_product_validation
from ayon_welder.write_knobs import (
    CREATOR_SETTINGS_KEYS, OUTPUT_EXTENSIONS, configured_write_knobs, unknown_write_knobs,
)


OUTPUT_TYPES = ["render", "prerender", "image"]


def existing_frames(path, first, last):
    pattern = re.compile(r"#+|%0?(\d*)d")
    if first != last and not pattern.search(path.name):
        raise PublishValidationError("The existing Write sequence needs a frame number pattern.")
    return [
        path.with_name(pattern.sub(
            lambda token: f"{frame:0{int(token[1] or 1) if token[0].startswith('%') else len(token[0])}d}",
            path.name,
        ))
        for frame in range(first, last + 1)
    ]


class CollectWelderReview(pyblish.api.InstancePlugin):
    label = "Collect Welder Render Options"
    hosts = ["welder"]
    families = OUTPUT_TYPES
    targets = ["local"]
    order = pyblish.api.CollectorOrder

    def process(self, instance):
        attrs = instance.data.get("creator_attributes", {})
        target = attrs.get("render_target", "local")
        instance.data["welderRenderTarget"] = target
        if target in {"deadline", "frames_farm"}:
            instance.data["farm"] = True
            family = f"{instance.data['productBaseType']}.farm"
            families = instance.data.setdefault("families", [])
            if family not in families:
                families.append(family)
        elif is_reviewable_render(instance):
            families = instance.data.setdefault("families", [])
            if "review" not in families:
                families.append("review")


class ValidateWelderWrite(pyblish.api.InstancePlugin):
    label = "Validate Welder Write"
    hosts = ["welder"]
    families = OUTPUT_TYPES
    targets = ["local"]
    order = pyblish.api.ValidatorOrder

    def process(self, instance):
        comp = registered_host().welder.comp()
        instance_id = instance.data.get("instance_id")
        matches = [
            node for node, data in managed_outputs(comp)
            if instance_id and data.get("instance_id") == instance_id
        ]
        if len(matches) != 1:
            raise PublishValidationError("Each output must have exactly one managed Group or Write node.")
        managed = matches[0]
        if managed.type == "Group" and (managed.disabled or not managed.input(0)):
            raise PublishValidationError(f"Enable {managed.name} and connect its image input.")
        try:
            node = output_write(comp, managed)
        except ValueError as exc:
            raise PublishValidationError(str(exc)) from exc
        if node.disabled or not node.input(0):
            raise PublishValidationError(f"Enable {node.name} and connect its image input.")
        file_value = node["file"].raw
        if not isinstance(file_value, str):
            raise PublishValidationError(f"Set a static file path on {node.name}.")
        extension = Path(file_value).suffix[1:].lower()
        if extension not in OUTPUT_EXTENSIONS:
            raise PublishValidationError(f"Unsupported publish file type on {node.name}.")
        addon_settings = instance.context.data.get("project_settings", {}).get("welder", {})
        settings = addon_settings.get("publish", {})
        skip_validation = skip_product_validation(instance, settings)
        expected_padding = None
        info = comp.info()
        if not skip_validation:
            expected_padding = self._validate_write_settings(instance, node, extension, addon_settings)
            if settings.get("validate_proxy_mode", True) and info["proxy_mode"]:
                raise PublishValidationError("Turn off Welder proxy mode before publishing.")
        first, last = map(int, comp.frame_range)
        if node["use_limit"].value:
            first = max(first, int(node["first"].value))
            last = min(last, int(node["last"].value))
        if instance.data["productType"] == "image" and first != last:
            raise PublishValidationError("An Image Write must be limited to one frame.")
        if first > last:
            raise PublishValidationError(f"{node.name} has no frames in the comp range.")
        if instance.data.get("welderRenderTarget") in {"frames", "frames_farm"}:
            path = Path(file_value)
            if not path.is_absolute() or node["frame"].value:
                raise PublishValidationError("Use an absolute Write path with no frame remapping.")
            paths = existing_frames(path, first, last)
            missing = [str(file) for file in paths if not file.is_file() or not file.stat().st_size]
            if missing:
                raise PublishValidationError(
                    f"{len(missing)} existing render files are missing or empty. First: {missing[0]}"
                )
            instance.data["welderExistingFiles"] = [file.as_posix() for file in paths]
        output_format = node.input(0).format(first)
        width, height = output_format["width"], output_format["height"]
        if (
            not skip_validation
            and instance.data["productType"] == "render"
            and settings.get("validate_output_resolution", True)
            and (width, height) != (info["width"], info["height"])
        ):
            raise PublishValidationError(
                f"{node.name} outputs {width}×{height}; expected {info['width']}×{info['height']}."
            )
        marker = re.search(r"(#+|%0(\d+)d)", Path(file_value).name)
        padding = int(marker[2]) if marker and marker[2] else len(marker[1]) if marker else 4
        if (
            expected_padding is not None and instance.data["productType"] != "image"
            and (not marker or padding != expected_padding)
        ):
            raise PublishValidationError(f"{node.name} must use {expected_padding} digits of frame padding.")
        instance.data["welderWrite"] = (node.name, first, last, extension, padding)
        instance.data.update(
            frameStart=first, frameEnd=last, handleStart=0, handleEnd=0,
            fps=comp.fps, resolutionWidth=width, resolutionHeight=height,
            pixelAspect=output_format["pixel_aspect"],
        )


    @staticmethod
    def _validate_write_settings(instance, node, extension, addon_settings):
        creator_key = CREATOR_SETTINGS_KEYS.get(instance.data.get("creator_identifier"))
        creator_settings = addon_settings.get("create", {}).get(creator_key, {})
        try:
            expected = configured_write_knobs(creator_settings)
        except ValueError as exc:
            raise PublishValidationError(f"Invalid project Write settings: {exc}") from exc
        expected_padding = expected.pop("frame_padding", None)
        if extension != "exr":
            expected.pop("datatype", None)
            expected.pop("compression", None)
        unknown = unknown_write_knobs(node, expected) if expected else []
        if unknown:
            raise PublishValidationError(f"Unknown Welder Write knobs: {', '.join(unknown)}.")
        mismatches = []
        for key, value in expected.items():
            knob = node[key].info()
            if knob["animated"] or knob["expression"] or knob["value"] != value:
                mismatches.append(f"{key}: {knob['value']!r} (expected static value {value!r})")
        if mismatches:
            raise PublishValidationError(f"{node.name} does not match the project Write settings:\n"
                                         + "\n".join(mismatches))
        return expected_padding


class ExtractWelderWrite(Extractor):
    label = "Render Welder Write Locally"
    hosts = ["welder"]
    families = OUTPUT_TYPES
    targets = ["local"]

    def process(self, instance):
        if instance.data.get("farm"):
            return
        comp = registered_host().welder.comp()
        name, first, last, extension, padding = instance.data["welderWrite"]
        node = comp[name]
        existing = instance.data.get("welderExistingFiles")
        if existing:
            files = [Path(file).name for file in existing]
            instance.data.setdefault("representations", []).append({
                "name": extension, "ext": extension,
                "files": files if len(files) > 1 else files[0],
                "stagingDir": str(Path(existing[0]).parent),
                "frameStart": first, "frameEnd": last,
            })
            return
        staging = Path(mkdtemp(prefix="welder-", dir=self.staging_dir(instance)))
        marker = "" if instance.data["productType"] == "image" else "." + "#" * padding
        filename = f"{instance.data['productName']}{marker}.{extension}"
        original = node["file"].raw
        try:
            node["file"] = (staging / filename).as_posix()
            comp.render([node], frames=range(first, last + 1))
        finally:
            node["file"] = original

        files = [
            filename.replace("#" * padding, f"{frame:0{padding}d}")
            for frame in range(first, last + 1)
        ]
        if any(not (staging / file).is_file() for file in files):
            raise RuntimeError(f"{name} did not render all {len(files)} expected files.")
        representation = {
            "name": extension, "ext": extension,
            "files": files if len(files) > 1 else files[0],
            "stagingDir": str(staging),
        }
        if marker:
            representation.update(frameStart=first, frameEnd=last)
        instance.data.setdefault("representations", []).append(representation)


class ExtractWelderBakingMov(Extractor):
    label = "Extract Baking MOV"
    hosts = ["welder"]
    families = ["review"]
    targets = ["local"]
    order = pyblish.api.ExtractorOrder + 0.01

    def process(self, instance):
        if instance.data.get("farm") or not is_reviewable_render(instance):
            return
        from tempfile import TemporaryDirectory

        from ayon_core.lib import get_ffmpeg_tool_args, run_subprocess

        comp = registered_host().welder.comp()
        name, first, last, _extension, _padding = instance.data["welderWrite"]
        node = comp[name]
        source = node.input(0)
        settings = instance.context.data.get("project_settings", {}).get("welder", {}).get("publish", {})
        display = settings.get("review_display") or "Rec.1886 Rec.709 - Display"
        view = settings.get("review_view") or "ACES 2.0 - SDR 100 nits (Rec.709)"
        existing = instance.data.get("welderExistingFiles")
        if existing:
            staging = Path(mkdtemp(prefix="welder-review-", dir=self.staging_dir(instance)))
        else:
            staging = Path(instance.data["representations"][0]["stagingDir"])
        movie = staging / f"{instance.data['productName']}_review.mov"
        with TemporaryDirectory(prefix="review-frames-", dir=staging) as directory:
            frames = Path(directory)
            reader = transform = writer = None
            try:
                if existing:
                    reader = comp.create(
                        "Read", group=source.group, file=node["file"].raw,
                        first=first, last=last, origfirst=first, origlast=last,
                        colorspace="working" if node["raw"].value else node["colorspace"].value,
                    )
                transform = comp.create(
                    "OCIODisplay", group=source.group, inputs=[reader or source],
                    in_colorspace="working", display=display, view=view, unpremult=True,
                )
                writer = comp.create(
                    "Write", group=source.group, inputs=[transform],
                    file=(frames / "review.########.png").as_posix(),
                    file_type="png", channels="rgb", raw=True,
                )
                comp.render([writer], frames=range(first, last + 1))
            finally:
                if writer is not None:
                    writer.delete()
                if transform is not None:
                    transform.delete()
                if reader is not None:
                    reader.delete()

            expected = last - first + 1
            if len(list(frames.glob("review.*.png"))) != expected:
                raise RuntimeError(f"The Rec.709 review render did not produce {expected} frames.")
            run_subprocess(get_ffmpeg_tool_args(
                "ffmpeg", "-nostdin", "-y",
                "-framerate", str(instance.data["fps"]), "-start_number", str(first),
                "-i", (frames / "review.%08d.png").as_posix(),
                "-frames:v", str(expected),
                "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2,scale=out_color_matrix=bt709,format=yuv420p",
                "-c:v", "libx264", "-crf", "18", "-movflags", "+faststart+write_colr",
                "-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709",
                "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                movie.as_posix(),
            ))
        if not movie.is_file() or not movie.stat().st_size:
            raise RuntimeError("The Rec.709 review MOV was not created.")
        instance.data["representations"].append({
            "name": "review",
            "outputName": "review",
            "ext": "mov",
            "files": movie.name,
            "stagingDir": str(staging),
            "tags": ["webreview", "burnin"],
        })
