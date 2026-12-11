"""Executed by Welder after the editor and its active composition are ready."""

import json
import os
from pathlib import Path
import subprocess

import welder


def current_context():
    return {
        "project_name": os.environ.get("AYON_PROJECT_NAME"),
        "folder_path": os.environ.get("AYON_FOLDER_PATH"),
        "task_name": os.environ.get("AYON_TASK_NAME"),
    }


def install_menu(context):
    if not all(context.values()):
        raise RuntimeError("Welder must be launched from an AYON task.")

    menu_label = os.environ.get("AYON_MENU_LABEL", "").strip() or "AYON"
    menu = welder.menu(menu_label)
    menu.remove()
    menu = welder.menu(menu_label)
    labels = [
        f"Project: {context['project_name']}",
        f"Folder: {context['folder_path']}",
        f"Task: {context['task_name']}",
    ]
    report = "\n".join(labels)
    # Welder reserves slashes for submenu paths. Keep the original in the report.
    report_command = f"print({report!r})"
    folder_label = context["folder_path"].replace("/", "\u2215")
    for label in (labels[0], f"Folder: {folder_label}", labels[2]):
        menu.add_command(label, report_command)
    if os.environ.get("AYON_WELDER_WORKFILES_ARGS"):
        for label, *command in (
            ("Workfiles...", "workfiles"),
            ("Loader...", "loader"),
            ("Scene Inventory...", "inventory"),
            ("Create...", "create"),
            ("Publish...", "publisher"),
            ("Set Resolution", "apply-settings", "--section", "resolution"),
            ("Set Frame Range", "apply-settings", "--section", "frame-range"),
            ("Set Colorspace", "apply-settings", "--section", "colorspace"),
            ("Apply All Settings", "apply-settings"),
        ):
            menu.add_command(
                label,
                "import runpy\n"
                f"runpy.run_path({__file__!r})['open_tool']({context!r}, *{command!r})",
            )
    print(report)


def open_tool(context, tool, *options):
    args = json.loads(os.environ["AYON_WELDER_WORKFILES_ARGS"])
    if tool != "workfiles":
        args[-1] = tool
    args.extend(options)
    env = os.environ.copy()
    env.update({
        "AYON_PROJECT_NAME": context["project_name"],
        "AYON_FOLDER_PATH": context["folder_path"],
        "AYON_TASK_NAME": context["task_name"],
        "AYON_WELDER_MODULE_DIR": str(Path(welder.__file__).resolve().parent.parent),
    })
    subprocess.run(args, env=env, check=True)


def open_workfiles(context):
    # Existing Welder sessions can still have the old menu command.
    open_tool(context, "workfiles")


def apply_shot_settings(attributes, ocio_config=None, section="all"):
    comp = welder.comp()
    settings = {}
    if section in ("all", "resolution"):
        settings.update({
            knob: attributes[key]
            for knob, key in (
                ("width", "resolutionWidth"), ("height", "resolutionHeight"),
                ("pixel_aspect", "pixelAspect"),
            )
            if attributes.get(key) is not None and attributes[key] > 0
        })
    if section in ("all", "frame-range"):
        fps = attributes.get("fps")
        if fps is not None and fps > 0:
            settings["fps"] = fps
        start, end = attributes.get("frameStart"), attributes.get("frameEnd")
        if start is not None and end is not None and end >= start:
            settings.update(
                first_frame=start - max(0, attributes.get("handleStart") or 0),
                last_frame=end + max(0, attributes.get("handleEnd") or 0),
            )
    if section in ("all", "colorspace") and ocio_config:
        settings["ocio_config"] = ocio_config
    current = comp.info()
    changes = {key: value for key, value in settings.items() if current[key] != value}
    if changes:
        welder._call("comp.set", changes)
        if "ocio_config" in changes and comp.info()["ocio_config"] != ocio_config:
            raise RuntimeError("This Welder build cannot apply OCIO settings through the script API.")
    return changes


if __name__ == "__main__":
    install_menu(current_context())
    if not welder.comp().path:
        apply_shot_settings(json.loads(os.environ.get("AYON_WELDER_SHOT_ATTRIBUTES", "{}")))
