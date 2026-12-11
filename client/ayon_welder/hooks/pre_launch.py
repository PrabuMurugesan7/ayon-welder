import json
from pathlib import Path

from ayon_applications import LaunchTypes, PreLaunchHook
from ayon_core.lib import get_ayon_launcher_args

from ayon_welder.shot_settings import shot_attributes


class LaunchWelder(PreLaunchHook):
    hosts = {"welder"}
    launch_types = {LaunchTypes.local}
    order = 11

    def execute(self):
        args = self.launch_context.launch_args
        workfile = self.data.get("workfile_path")
        if not workfile and self.data.get("start_last_workfile"):
            workfile = self.data.get("last_workfile_path")
        if workfile:
            path = Path(workfile)
            if path.suffix.lower() == ".weld" and path.is_file():
                args.append(str(path))
            else:
                self.log.warning("Welder workfile unavailable: %s", path)

        startup = Path(__file__).resolve().parents[1] / "startup.py"
        env = self.launch_context.env
        env["WELDER_QUIET_STARTUP_SCRIPT"] = "1"
        env["AYON_WELDER_WORKFILES_ARGS"] = json.dumps(
            get_ayon_launcher_args("addon", "welder", "workfiles")
        )
        attributes = shot_attributes(
            self.data.get("folder_entity"), self.data.get("task_entity"),
        )
        keys = (
            "fps", "frameStart", "frameEnd", "handleStart", "handleEnd",
            "resolutionWidth", "resolutionHeight", "pixelAspect",
        )
        env["AYON_WELDER_SHOT_ATTRIBUTES"] = json.dumps({
            key: attributes[key] for key in keys if key in attributes
        })
        args.extend(["--run-script", str(startup)])
