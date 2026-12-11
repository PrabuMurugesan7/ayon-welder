"""Expose the current composition as a workfile product in Publisher."""

from ayon_core.pipeline import AutoCreator, CreatedInstance


class CreateWelderWorkfile(AutoCreator):
    identifier = "workfile"
    host_name = "welder"
    settings_category = "welder"
    product_base_type = "workfile"
    product_type = product_base_type
    default_variant = "Main"

    def create(self, options=None):
        pass

    def collect_instances(self):
        context = self.create_context
        project = context.get_current_project_entity()
        folder = context.get_current_folder_entity()
        task = context.get_current_task_entity()
        if not all((project, folder, task)):
            return
        data = {
            **self.host.workfile_instance_data,
            "folderPath": folder["path"],
            "task": task["name"],
            "variant": self.default_variant,
        }
        name = self.get_product_name(
            project_name=project["name"],
            project_entity=project,
            folder_entity=folder,
            task_entity=task,
            variant=self.default_variant,
        )
        instance = CreatedInstance(
            product_base_type=self.product_base_type,
            product_type=self.product_type,
            product_name=name,
            data=data,
            creator=self,
        )
        self._add_instance_to_context(instance)

    def update_instances(self, update_list):
        for instance, _changes in update_list:
            self.host.workfile_instance_data = instance.data_to_store()
