"""Encode completed Welder farm reviews for AYON web playback."""

from pathlib import Path
from tempfile import NamedTemporaryFile

import pyblish.api

from ayon_core.lib import get_ffmpeg_tool_args, run_subprocess


class EncodeWelderFarmReview(pyblish.api.InstancePlugin):
    label = "Encode Welder Farm Review"
    targets = ["farm"]
    order = pyblish.api.ExtractorOrder + 0.04

    def process(self, instance):
        for representation in instance.data.get("representations", []):
            tags = representation.get("tags", [])
            if "welder_farm_review" not in tags or "delete" in tags:
                continue

            source = Path(representation["stagingDir"]) / representation["files"]
            output = source.with_name(f"{source.stem}.web{source.suffix}")
            with NamedTemporaryFile(
                prefix=f".{source.stem}.web-", suffix=source.suffix,
                dir=source.parent, delete=False,
            ) as stream:
                temporary_output = Path(stream.name)
            try:
                run_subprocess(get_ffmpeg_tool_args(
                    "ffmpeg", "-nostdin", "-y", "-i", str(source),
                    "-map", "0:v:0", "-map", "0:a?", "-map_metadata", "0",
                    "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                    "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "192k",
                    "-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709",
                    "-color_primaries", "bt709", "-color_trc", "bt709",
                    "-colorspace", "bt709", "-movflags", "+faststart+write_colr",
                    str(temporary_output),
                ))
                if not temporary_output.stat().st_size:
                    raise RuntimeError(f"FFmpeg did not create a web review for {source.name}.")
                temporary_output.replace(output)
            finally:
                temporary_output.unlink(missing_ok=True)

            representation["files"] = output.name
            tags.remove("welder_farm_review")
