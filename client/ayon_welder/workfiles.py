"""AYON tools running in Launcher's Python and connected to Welder."""

import os
from pathlib import Path
import sys

import pyblish.api
from ayon_core.host import HostBase, ILoadHost, IPublishHost, IWorkfileHost
from ayon_core.pipeline import AVALON_CONTAINER_ID
from ayon_core.pipeline.create import register_creator_plugin_path
from ayon_core.pipeline.load import register_loader_plugin_path

CONTAINER_PARAM = "_ayon_container"


class WelderHost(HostBase, IWorkfileHost, ILoadHost, IPublishHost):
    name = "welder"
    change_context_before_workfile_open = False

    def __init__(self, welder):
        super().__init__()
        self.welder = welder
        self.publish_context_data = {}
        self.workfile_instance_data = {}

    def get_workfile_extensions(self):
        return [".weld"]

    def get_current_workfile(self):
        return self.welder.comp().path

    def save_workfile(self, dst_path=None):
        self.welder.comp().save(dst_path)

    def open_workfile(self, filepath):
        self.welder.open(filepath)

    def install(self):
        plugins = Path(__file__).parent / "plugins"
        register_loader_plugin_path(str(plugins / "load"))
        register_creator_plugin_path(str(plugins / "create"))
        pyblish.api.register_plugin_path(str(plugins / "publish"))
        pyblish.api.register_host(self.name)

    def get_context_data(self):
        return self.publish_context_data

    def update_context_data(self, data, changes):
        self.publish_context_data = data

    def get_containers(self):
        containers = []
        nodes = self.welder.comp()
        for node in (*nodes.nodes("Read"), *nodes.nodes("ReadGeo")):
            data = node[CONTAINER_PARAM].raw
            if (
                isinstance(data, dict)
                and data.get("id") == AVALON_CONTAINER_ID
                and data.get("representation")
            ):
                containers.append({**data, "objectName": node.name})
        return containers


def show_tool(tool):
    if not os.environ.get("WELDER_API") or not os.environ.get("AYON_WELDER_MODULE_DIR"):
        raise RuntimeError("Open this tool from Welder's AYON menu.")

    sys.path.insert(0, os.environ["AYON_WELDER_MODULE_DIR"])
    import welder
    from ayon_core.pipeline import install_host
    from ayon_core.tools.utils import host_tools
    from .startup import install_menu

    # Verify the editor session is alive before opening a window.
    welder.comp().info()
    host = WelderHost(welder)
    install_host(host)
    context = host.get_current_context()
    if tool == "workfiles":
        host_tools.show_workfiles(on_top=True)
    elif tool == "loader":
        host_tools.show_loader()
    elif tool in {"create", "publisher"}:
        host_tools.show_publisher(tab="create" if tool == "create" else "publish")
    else:
        host_tools.show_scene_inventory()
    new_context = host.get_current_context()
    if new_context != context:
        install_menu(new_context)
