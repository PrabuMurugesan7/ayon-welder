"""Apply fresh AYON task settings to an open Welder scene."""

import os
import sys

import ayon_api


def shot_attributes(folder, task):
    attributes = dict((folder or {}).get("attrib") or {})
    attributes.update({
        key: value
        for key, value in ((task or {}).get("attrib") or {}).items()
        if value is not None
    })
    return attributes


def refresh_scene_settings(section="all"):
    module_dir = os.environ.get("AYON_WELDER_MODULE_DIR")
    if not os.environ.get("WELDER_API") or not module_dir:
        raise RuntimeError("Run this command from Welder's studio menu.")

    sys.path.insert(0, module_dir)
    import welder
    from ayon_core.pipeline.colorspace import get_imageio_config_preset
    from .startup import apply_shot_settings, current_context

    source_workfile = welder.comp().path
    context = current_context()
    project = context["project_name"]
    folder_path = context["folder_path"]
    task_name = context["task_name"]
    if not all(context.values()):
        raise RuntimeError("Launch Welder from an AYON task before applying settings.")

    folder = ayon_api.get_folder_by_path(project, folder_path)
    if not folder:
        raise RuntimeError(f"AYON folder {folder_path!r} was not found in {project!r}.")
    task = ayon_api.get_task_by_name(project, folder["id"], task_name)
    if not task:
        raise RuntimeError(f"AYON task {task_name!r} was not found in {folder_path!r}.")

    ocio_config = None
    if section in ("all", "colorspace"):
        config = get_imageio_config_preset(
            project, folder_path, task_name, "welder",
            app_name=os.environ.get("AYON_APP_NAME"),
        )
        ocio_config = (config or {}).get("path")
        if section == "colorspace" and not ocio_config:
            print("No Core OCIO configuration matches this Welder task.")
            return
    if welder.comp().path != source_workfile:
        raise RuntimeError("The active workfile changed while fetching AYON settings.")
    changes = apply_shot_settings(shot_attributes(folder, task), ocio_config, section)
    if changes:
        print("Updated scene settings: " + ", ".join(changes))
    else:
        print("The scene already matches the configured AYON settings.")
