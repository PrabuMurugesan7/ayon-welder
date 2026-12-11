"""Shared AYON container handling for file-backed Welder nodes."""

from pathlib import Path

import welder
from ayon_core.pipeline import AVALON_CONTAINER_ID, load

from .workfiles import CONTAINER_PARAM


class FileContainerLoader(load.LoaderPlugin):
    hosts = {"welder"}
    representations = {"*"}
    node_type = None
    reset_on_update = ()

    def source_settings(self, context):
        resolved = self.filepath_from_context(context)
        if not resolved or not Path(resolved).is_file():
            raise FileNotFoundError(f"Published file is unavailable: {resolved}")
        return {"file": Path(resolved).as_posix()}

    def load(self, context, name, namespace, options):
        settings = self.source_settings(context)
        settings[CONTAINER_PARAM] = {
            "schema": "ayon:container-3.0",
            "id": AVALON_CONTAINER_ID,
            "name": name,
            "namespace": namespace or context["folder"]["name"],
            "loader": type(self).__name__,
            "representation": context["representation"]["id"],
            "project_name": context["project"]["name"],
        }
        welder.comp().create(self.node_type, **settings)

    def update(self, container, context):
        settings = self.source_settings(context)
        node = welder.comp()[container["objectName"]]
        data = node[CONTAINER_PARAM].raw
        data.update(
            representation=context["representation"]["id"],
            project_name=context["project"]["name"],
        )
        with welder.batch():
            for knob in self.reset_on_update:
                settings.setdefault(knob, None)
            for knob, value in settings.items():
                node[knob] = value
            node[CONTAINER_PARAM] = data

    def switch(self, container, context):
        self.update(container, context)

    def remove(self, container):
        welder.comp()[container["objectName"]].delete()
