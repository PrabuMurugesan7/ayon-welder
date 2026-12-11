from pathlib import Path

import click
from ayon_core.addon import AYONAddon, IHostAddon, IPluginPaths

from .version import __version__


class WelderAddon(AYONAddon, IHostAddon, IPluginPaths):
    name = "welder"
    host_name = "welder"
    version = __version__

    def add_implementation_envs(self, env, _app):
        pass

    def get_launch_hook_paths(self, app):
        if app.host_name == self.host_name:
            return [str(Path(__file__).parent / "hooks")]
        return []

    def get_publish_plugin_paths(self, host_name):
        return [str(Path(__file__).parent / "plugins" / "farm_publish")]

    def get_workfile_extensions(self):
        return [".weld"]

    def cli(self, addon_click_group):
        addon_click_group.add_command(welder_cli)


@click.group("welder")
def welder_cli():
    """Welder integration commands."""


@welder_cli.command("workfiles")
def open_workfiles():
    """Open AYON Workfiles for the live Welder document."""
    from .workfiles import show_tool

    show_tool("workfiles")


@welder_cli.command("loader")
def open_loader():
    """Browse published media for the live Welder document."""
    from .workfiles import show_tool

    show_tool("loader")


@welder_cli.command("inventory")
def open_inventory():
    """Manage published media linked to the live Welder document."""
    from .workfiles import show_tool

    show_tool("inventory")


@welder_cli.command("publisher")
def open_publisher():
    """Publish the current Welder workfile through AYON."""
    from .workfiles import show_tool

    show_tool("publisher")


@welder_cli.command("create")
def open_create():
    """Create AYON-managed Write nodes."""
    from .workfiles import show_tool

    show_tool("create")


@welder_cli.command("apply-settings")
@click.option(
    "--section", type=click.Choice(["all", "resolution", "frame-range", "colorspace"]),
    default="all",
)
def apply_settings(section):
    """Fetch current AYON context settings and apply them to Welder."""
    from .shot_settings import refresh_scene_settings

    refresh_scene_settings(section)
