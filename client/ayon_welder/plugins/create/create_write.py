"""Create AYON-managed Write nodes using project defaults."""

import json
from pathlib import Path
from tempfile import gettempdir

from ayon_core.lib import BoolDef, EnumDef, NumberDef
from ayon_core.pipeline import CreatedInstance, Creator
from ayon_core.pipeline.create import CreatorError
from ayon_core.pipeline.workfile import get_workdir
from ayon_welder.output_group import GROUP_BUTTON_SCRIPT, managed_outputs, output_write
from ayon_welder.workfiles import CONTAINER_PARAM
from ayon_welder.write_knobs import configured_write_knobs, unknown_write_knobs


class WelderWriteCreator(Creator):
    host_name = "welder"
    settings_category = "welder"
    enabled = False  # Only the concrete output creators appear in Publisher.
    icon = "sign-out"

    def get_instance_attr_defs(self):
        attrs = []
        if self.product_type == "render":
            attrs.append(BoolDef("reviewable", label="Generate reviewable", default=True))
        targets = {
            "local": "Local machine rendering",
            "frames": "Use existing frames",
        }
        if self.product_type != "image":
            targets.update(
                frames_farm="Use existing frames - farm",
                deadline="Farm rendering",
            )
        attrs.append(EnumDef("render_target", items=targets, label="Render target", default="local"))
        return attrs

    def get_pre_create_attr_defs(self):
        attrs = [BoolDef("use_selection", label="Connect selected node", default=True)]
        if self.product_type == "image":
            attrs.append(NumberDef(
                "active_frame", label="Active frame", decimals=0,
                default=int(self.host.welder.frame()),
            ))
        return attrs

    def output_directory(self, instance):
        directory = self.apply_staging_dir(instance)
        if directory:
            return Path(directory)
        context = self.create_context
        folder_path = instance["folderPath"]
        workdir = get_workdir(
            context.get_current_project_entity(),
            context.get_folder_entity(folder_path),
            context.get_task_entity(folder_path, instance["task"]),
            context.host_name,
            anatomy=context.get_current_project_anatomy(),
            project_settings=self.project_settings,
        )
        return Path(str(workdir)) / "renders" / "welder" / instance["productName"]

    def output_path(self, instance, extension, padding):
        marker = "" if self.product_type == "image" else "." + "#" * padding
        return (self.output_directory(instance) / f"{instance['productName']}{marker}.{extension}").as_posix()

    def create(self, product_name, instance_data, pre_create_data):
        welder = self.host.welder
        comp = welder.comp()
        selection = welder.selected() if pre_create_data.get("use_selection") else []
        if len(selection) > 1:
            raise CreatorError("Select one input node before creating a Write.")
        settings = self.project_settings.get("welder", {}).get("create", {}).get(
            type(self).__name__, {}
        )
        try:
            custom_knobs = configured_write_knobs(settings)
        except ValueError as exc:
            raise CreatorError(str(exc)) from exc
        padding = custom_knobs.pop("frame_padding", settings.get("frame_padding", 4))
        extension = custom_knobs.get("file_type", settings.get("file_type", "exr"))
        still = self.product_type == "image"
        instance = CreatedInstance(
            product_base_type=self.product_base_type, product_type=self.product_type,
            product_name=product_name, data=instance_data, creator=self,
        )
        knobs = {
            "file": self.output_path(instance, extension, padding),
            "file_type": extension,
        }
        for key in ("channels", "colorspace", "raw"):
            if key in settings:
                knobs[key] = settings[key]
        if extension == "exr":
            for key in ("datatype", "compression"):
                if key in settings:
                    knobs[key] = settings[key]
        else:
            custom_knobs.pop("datatype", None)
            custom_knobs.pop("compression", None)
        if still:
            frame = int(pre_create_data.get("active_frame", welder.frame()))
            knobs.update(use_limit=True, first=frame, last=frame)
        preceding = self._parse_preceding_nodes(comp, settings)
        group = self.create_group(comp, product_name, instance, selection, preceding, knobs, custom_knobs)
        instance.transient_data["welder_node"] = group
        self._add_instance_to_context(instance)

    def _parse_preceding_nodes(self, comp, settings):
        available = set(comp.types()) - {"Group", "Input", "Output", "Write"}
        names = set()
        preceding = []
        for entry in settings.get("preceding_nodes", []):
            name = entry["node_name"].strip()
            node_type = entry["node_class"].strip()
            dependency = entry.get("incoming_dependency", "").strip()
            if not name or name in names:
                raise CreatorError("Preceding node names must be nonempty and unique.")
            if node_type not in available:
                raise CreatorError(f"{name}: unsupported preceding node class {node_type!r}.")
            if dependency and dependency not in names:
                raise CreatorError(f"{name}: dependency {dependency!r} must appear earlier.")
            try:
                params = json.loads(entry.get("knobs") or "{}")
            except ValueError as exc:
                raise CreatorError(f"{name}: invalid knob JSON: {exc}") from exc
            if not isinstance(params, dict):
                raise CreatorError(f"{name}: knobs must be a JSON object.")
            preceding.append((name, node_type, dependency, params))
            names.add(name)
        return preceding

    def create_group(self, comp, product_name, instance, selection, preceding, knobs, custom_knobs):
        name = product_name
        index = 2
        while name in comp:
            name = f"{product_name}_{index}"
            index += 1
        parent = selection[0].group if selection else None
        group = comp.create("Group", name=name, group=parent)
        created = [group]
        try:
            current = comp.create("Input", group=group.name, number=0, label="rgba", position=(0, 0))
            created.append(current)
            if selection:
                group.set_input(0, selection[0])
            sources = {}
            for row, (label, node_type, dependency, params) in enumerate(preceding, start=1):
                current = comp.create(
                    node_type, name=f"{group.name}_{label}", group=group.name,
                    inputs=[sources[dependency] if dependency else current],
                    position=(0, row * 100), **params,
                )
                created.append(current)
                sources[label] = current
            write = comp.create(
                "Write", group=group.name, inputs=[current],
                position=(0, (len(preceding) + 1) * 100), **knobs,
            )
            created.append(write)
            unknown = unknown_write_knobs(write, custom_knobs)
            if unknown:
                raise CreatorError(f"Unknown Welder Write knobs: {', '.join(unknown)}.")
            with self.host.welder.batch():
                for key, value in custom_knobs.items():
                    write[key] = value
            created.append(comp.create(
                "Output", group=group.name, inputs=[write],
                position=(0, (len(preceding) + 2) * 100),
            ))
            group.add_button("Render Local", GROUP_BUTTON_SCRIPT + "comp.render([write])\n")
            group.add_button(
                "Read From Rendered", GROUP_BUTTON_SCRIPT
                + "write['read_file'] = not bool(write['read_file'].value)\n",
            )
            group[CONTAINER_PARAM] = instance.data_to_store()
        except Exception:
            for node in reversed(created):
                node.delete()
            raise
        return group

    def collect_instances(self):
        comp = self.host.welder.comp()
        for node, data in managed_outputs(comp):
            if data.get("creator_identifier") == self.identifier:
                instance = CreatedInstance.from_existing(
                    data, self, {"welder_node": node}
                )
                self._repair_temp_output(comp, node, instance)
                self._add_instance_to_context(instance)

    def _repair_temp_output(self, comp, node, instance):
        try:
            write = output_write(comp, node)
        except ValueError:
            return
        file_value = write["file"].raw
        if not isinstance(file_value, str):
            return
        path = Path(file_value)
        if path.parent.parent != Path(gettempdir()) or not path.parent.name.startswith("ay_tmp_"):
            return
        try:
            directory = self.output_directory(instance)
        except Exception:
            self.log.warning("Could not resolve the work directory for %s", node.name, exc_info=True)
            return
        write["file"] = (directory / path.name).as_posix()

    def update_instances(self, update_list):
        for instance, changes in update_list:
            node = instance.transient_data["welder_node"]
            if {"productName", "folderPath", "task", "productType"} & set(changes.changed_keys):
                try:
                    write = output_write(self.host.welder.comp(), node)
                except ValueError as exc:
                    raise CreatorError(str(exc)) from exc
                old_name = Path(write["file"].value)
                padding = max((len(part) for part in old_name.stem.split(".") if part and set(part) == {"#"}), default=4)
                write["file"] = self.output_path(instance, old_name.suffix[1:], padding)
            node[CONTAINER_PARAM] = instance.data_to_store()

    def remove_instances(self, instances):
        for instance in instances:
            instance.transient_data["welder_node"][CONTAINER_PARAM] = None
            self._remove_instance_from_context(instance)


class CreateWriteRender(WelderWriteCreator):
    enabled = True
    identifier = "create_write_render"
    label = "Render (write)"
    product_base_type = "render"
    product_type = product_base_type
    default_variants = ["Main", "Mask"]


class CreateWritePrerender(WelderWriteCreator):
    enabled = True
    identifier = "create_write_prerender"
    label = "Prerender (write)"
    product_base_type = "prerender"
    product_type = product_base_type
    default_variants = ["Key01", "Bg01", "Fg01", "Branch01", "Part01"]


class CreateWriteImage(WelderWriteCreator):
    enabled = True
    identifier = "create_write_image"
    label = "Image (write)"
    product_base_type = "image"
    product_type = product_base_type
    default_variants = ["StillFrame", "MPFrame", "LayoutFrame"]
