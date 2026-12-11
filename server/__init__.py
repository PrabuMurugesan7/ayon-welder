from copy import deepcopy
import json

from ayon_server.addons import BaseServerAddon
from ayon_server.settings import BaseSettingsModel, SettingsField
from ayon_server.types import ColorRGBA_float, ColorRGB_uint8


class PrecedingNodeSettings(BaseSettingsModel):
    node_name: str = SettingsField("Reformat01", title="Node name")
    node_class: str = SettingsField("Reformat", title="Welder node class")
    incoming_dependency: str = SettingsField(
        "", title="Incoming dependency",
        description="Name of an earlier node. Leave blank to connect the previous node.",
    )
    knobs: str = SettingsField(
        "{}", title="Knobs", widget="textarea", syntax="json",
        description="JSON object mapping Welder knob names to values.",
    )


class WriteKnobSettings(BaseSettingsModel):
    _layout = "expanded"

    type: str = SettingsField(
        "text", title="Type", conditional_enum=True,
        enum_resolver=lambda: [
            {"value": "text", "label": "Text"},
            {"value": "boolean", "label": "Boolean"},
            {"value": "integer", "label": "Integer"},
            {"value": "number", "label": "Decimal number"},
            {"value": "color_gui", "label": "Color GUI"},
            {"value": "color", "label": "Color"},
            {"value": "json_value", "label": "JSON"},
        ],
    )
    name: str = SettingsField("", title="Name", placeholder="Knob name")
    text: str = SettingsField("", title="Value")
    boolean: bool = SettingsField(False, title="Value")
    integer: int = SettingsField(0, title="Value")
    number: float = SettingsField(0.0, title="Value")
    color_gui: ColorRGB_uint8 = SettingsField((0, 0, 255), title="RGB Uint8")
    color: ColorRGBA_float = SettingsField((0.0, 0.0, 1.0, 1.0), title="RGBA Float")
    json_value: str = SettingsField("null", title="Value", widget="textarea", syntax="json")


WRITE_DEFAULTS = (
    ("file_type", "text", "exr"),
    ("frame_padding", "integer", 4),
    ("channels", "text", "all"),
    ("colorspace", "text", "default"),
    ("raw", "boolean", False),
    ("datatype", "text", "half"),
    ("compression", "text", "zip"),
)
WRITE_CREATORS = ("CreateWriteRender", "CreateWritePrerender", "CreateWriteImage")


def default_write_knobs(overrides=None):
    overrides = overrides if overrides is not None else {}
    rows = []
    for name, value_type, default in WRITE_DEFAULTS:
        value = overrides.pop(name, default)
        rows.append({
            "name": name,
            "type": value_type,
            value_type: value,
        })
    return rows


class WriteSettings(BaseSettingsModel):
    enabled: bool = SettingsField(True, title="Enabled")
    default_variants: list[str] = SettingsField(default_factory=list, title="Default variants")
    preceding_nodes: list[PrecedingNodeSettings] = SettingsField(
        default_factory=list, title="Preceding nodes"
    )
    write_knobs: list[WriteKnobSettings] = SettingsField(
        default_factory=lambda: [WriteKnobSettings(**row) for row in default_write_knobs()],
        title="Knobs",
    )


class RenderSettings(WriteSettings):
    default_variants: list[str] = SettingsField(
        default_factory=lambda: ["Main", "Mask"], title="Default variants"
    )


class PrerenderSettings(WriteSettings):
    default_variants: list[str] = SettingsField(
        default_factory=lambda: ["Key01", "Bg01", "Fg01", "Branch01", "Part01"],
        title="Default variants",
    )


class ImageSettings(WriteSettings):
    default_variants: list[str] = SettingsField(
        default_factory=lambda: ["StillFrame", "MPFrame", "LayoutFrame"],
        title="Default variants",
    )


class CreateSettings(BaseSettingsModel):
    CreateWriteRender: RenderSettings = SettingsField(default_factory=RenderSettings, title="Render (write)")
    CreateWritePrerender: PrerenderSettings = SettingsField(default_factory=PrerenderSettings, title="Prerender (write)")
    CreateWriteImage: ImageSettings = SettingsField(default_factory=ImageSettings, title="Image (write)")


class PublishSettings(BaseSettingsModel):
    skip_validation_product_types: list[str] = SettingsField(
        default_factory=list,
        title="Skip validation for product types",
        description=(
            "Enter product types or base types, such as prerender. Skips Write "
            "settings, proxy mode, output resolution, and workfile shot checks. "
            "Required render and publish inputs are still checked."
        ),
    )
    deadline_workfile_dependency: bool = SettingsField(
        False,
        title="Require published workfile as a Deadline asset dependency",
        description="Wait for the published workfile before starting the first Deadline job for each output.",
    )
    validate_shot_settings: bool = SettingsField(True, title="Validate workfile shot settings")
    validate_output_resolution: bool = SettingsField(True, title="Validate render resolution")
    validate_proxy_mode: bool = SettingsField(True, title="Require proxy mode off")
    review_display: str = SettingsField("Rec.1886 Rec.709 - Display", title="Review OCIO display")
    review_view: str = SettingsField("ACES 2.0 - SDR 100 nits (Rec.709)", title="Review OCIO view")


class ImageIOSettings(BaseSettingsModel):
    activate_host_color_management: bool = SettingsField(
        True, title="Use Core color management",
        description="Apply the matching Core OCIO configuration to Welder scenes.",
    )


class WelderSettings(BaseSettingsModel):
    create: CreateSettings = SettingsField(default_factory=CreateSettings, title="Create")
    publish: PublishSettings = SettingsField(default_factory=PublishSettings, title="Publish")
    imageio: ImageIOSettings = SettingsField(default_factory=ImageIOSettings, title="Color management")


class WelderAddon(BaseServerAddon):
    settings_model = WelderSettings

    async def convert_settings_overrides(self, source_version, overrides):
        version = source_version.split("+", 1)[0]
        if version not in {f"0.1.{minor}" for minor in range(12)}:
            return await super().convert_settings_overrides(source_version, overrides)
        overrides = deepcopy(overrides)
        creators = overrides.get("create", {})
        for name in WRITE_CREATORS:
            creator = creators.get(name)
            if creator is None or (
                "write_knobs" not in creator
                and not any(key in creator for key, _, _ in WRITE_DEFAULTS)
            ):
                continue
            rows = creator.get("write_knobs", [])
            if version not in {"0.1.10", "0.1.11"}:
                by_name = {row["name"]: row for row in default_write_knobs(creator)}
                by_name.update((row["name"], row) for row in rows)
                rows = list(by_name.values())
            creator["write_knobs"] = [convert_write_knob(row) for row in rows]
        return await super().convert_settings_overrides(source_version, overrides)


def convert_write_knob(row):
    row = row.copy()
    row.pop("apply_on_create", None)
    row.pop("validate_on_publish", None)
    if "type" in row:
        return row

    value_type = row.pop("value_type", "text")
    raw_value = row.pop("expected_value", "")
    if value_type == "text":
        return {**row, "type": "text", "text": raw_value}

    try:
        value = json.loads(raw_value)
    except (TypeError, ValueError):
        return {**row, "type": "json_value", "json_value": raw_value}

    if value_type == "color" and isinstance(value, list) and len(value) == 3:
        if all(type(channel) in (int, float) and 0 <= channel <= 1 for channel in value):
            rgb = [round(channel * 255) for channel in value]
            if [channel / 255 for channel in rgb] == value:
                return {**row, "type": "color_gui", "color_gui": rgb}
        return {**row, "type": "json_value", "json_value": raw_value}
    if value_type == "json":
        return {**row, "type": "json_value", "json_value": raw_value}
    return {**row, "type": value_type, value_type: value}
