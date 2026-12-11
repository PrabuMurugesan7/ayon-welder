"""Load published images, sequences, and clips as Welder Read nodes."""

from pathlib import Path
import re

from ayon_welder import container_loader


class LoadWelderMedia(container_loader.FileContainerLoader):
    label = "Load Media"
    icon = "image"
    node_type = "Read"
    reset_on_update = ("first", "last", "origfirst", "origlast")
    product_base_types = {"*"}
    product_types = product_base_types
    extensions = {
        "exr", "dpx", "png", "jpg", "jpeg", "tif", "tiff",
        "mov", "mp4", "mxf",
    }

    def source_settings(self, context):
        settings = super().source_settings(context)
        path = Path(settings["file"])
        frame = str(context["representation"].get("context", {}).get("frame") or "")
        if not frame.isdecimal() or not path.stem.endswith(frame):
            return settings

        prefix = path.stem[:-len(frame)]
        pattern = re.compile(
            rf"{re.escape(prefix)}(-?\d{{{len(frame)}}}){re.escape(path.suffix)}",
            re.IGNORECASE,
        )
        frames = []
        for candidate in path.parent.iterdir():
            match = pattern.fullmatch(candidate.name)
            if match and candidate.is_file():
                frames.append(int(match[1]))
        if len(frames) > 1:
            first, last = min(frames), max(frames)
            sequence = path.with_name(prefix + "#" * len(frame) + path.suffix)
            settings.update(file=sequence.as_posix(), first=first, last=last,
                            origfirst=first, origlast=last)
        return settings
