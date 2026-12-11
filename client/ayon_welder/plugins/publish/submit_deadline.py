"""Send the published Welder workfile and Write name to Deadline."""

from copy import deepcopy
from pathlib import Path

import pyblish.api
from ayon_deadline import abstract_submit_deadline
from ayon_deadline.lib import MAX_CHUNK_SIZE
from ayon_core.pipeline.publish.lib import get_published_workfile_instance
from ayon_welder.deadline_version import deadline_welder_version


class SubmitWelderDeadline(abstract_submit_deadline.AbstractSubmitDeadline):
    label = "Submit Welder to Deadline"
    hosts = ["welder"]
    families = ["render", "prerender"]
    targets = ["local"]
    order = pyblish.api.IntegratorOrder + 0.1
    settings_category = "welder"

    def process(self, instance):
        if not instance.data.get("farm"):
            return
        self._instance = instance
        self._deadline_url = instance.data["deadline"]["url"]
        self.job_info = self.get_job_info(self.get_generic_job_info(instance))
        base_job = deepcopy(self.job_info)
        self.aux_files = self.get_aux_files()
        settings = instance.context.data.get("project_settings", {})
        publish_settings = settings.get("welder", {}).get("publish", {})
        require_workfile = publish_settings.get("deadline_workfile_dependency", False)
        render_job_id = None
        render = instance.data.get("welderFarmRender")
        bake = instance.data.get("welderFarmBake")
        if render or bake:
            workfile = get_published_workfile_instance(instance.context)
            scene = next((
                item["published_path"]
                for item in workfile.data.get("representations", [])
                if item.get("ext") == "weld" and item.get("published_path")
            ), None) if workfile is not None else None
            if not scene or not Path(scene).is_file():
                raise RuntimeError("The published Welder workfile is unavailable. Deadline jobs were not submitted.")
        if render:
            self.job_info.Name = Path(instance.data["path"]).name
            if require_workfile:
                self.job_info.AssetDependency += scene
            self._append_job_output_paths(instance, self.job_info)
            self.plugin_info = self.get_plugin_info(
                scene=scene, node=instance.data["welderWrite"][0]
            )
            render_job_id = self.process_submission()
            if not render_job_id:
                raise RuntimeError("Deadline did not return an EXR render job ID.")

        if bake:
            self.job_info = base_job
            self.job_info.Name = Path(bake["movie"]).name
            self.job_info.ChunkSize = MAX_CHUNK_SIZE
            if render_job_id:
                self.job_info.JobDependencies = [
                    *(self.job_info.JobDependencies or []), render_job_id,
                ]
            elif require_workfile:
                self.job_info.AssetDependency += scene
            self.job_info.OutputDirectory += str(Path(bake["movie"]).parent)
            self.job_info.OutputFilename += Path(bake["movie"]).name
            self.plugin_info = self.get_plugin_info(scene=scene, node=bake["write"])
            bake_job_id = self.process_submission()
            # Keep Deadline's latest submission response pointing at the bake.
            # Post-job submitters that use only this response must wait for it too.
            instance.data["bakingSubmissionJobs"] = [bake_job_id]
        instance.data["jobBatchName"] = base_job.BatchName

    def get_job_info(self, job_info=None, **kwargs):
        _node, first, last, _extension, _padding = self._instance.data["welderWrite"]
        job_info.Plugin = "Welder"
        job_info.Frames = f"{first}-{last}"
        return job_info

    def get_plugin_info(self, *, scene, node):
        data = self._instance.data
        extra = data["deadline"].get("plugin_info_data") or {}
        return {
            **extra,
            "Version": deadline_welder_version(extra),
            "SceneFile": scene,
            "WriteNode": node,
            "ContinueOnError": False,
            "Scale": "1.0",
        }
