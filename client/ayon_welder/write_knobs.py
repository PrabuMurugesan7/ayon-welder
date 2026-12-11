"""Project-defined settings for native Welder Write knobs."""

import json
from math import isfinite


CREATOR_SETTINGS_KEYS = {
    "create_write_render": "CreateWriteRender",
    "create_write_prerender": "CreateWritePrerender",
    "create_write_image": "CreateWriteImage",
}
OUTPUT_EXTENSIONS = {"exr", "png", "tiff", "tif", "dpx"}
MANAGED_KNOBS = {
    "file", "proxy", "also_write", "frame", "frame_mode", "first", "last",
    "use_limit", "read_file", "disable", "before_render", "before_frame",
    "after_frame", "after_render", "render_progress",
}


def configured_write_knobs(settings):
    result = {}
    for entry in settings.get("write_knobs", []):
        name = entry["name"].strip()
        if not name or name in result or name.startswith("_") or name in MANAGED_KNOBS:
            raise ValueError(f"Invalid, duplicate, or managed Write knob name: {name!r}.")
        value = write_knob_value(entry, name)
        if name == "file_type" and (not isinstance(value, str) or value not in OUTPUT_EXTENSIONS):
            raise ValueError(f"{name}: {value!r} is not a supported publish extension.")
        if name == "frame_padding" and (type(value) is not int or not 1 <= value <= 12):
            raise ValueError("frame_padding: enter an integer between 1 and 12.")
        result[name] = value
    return result


def write_knob_value(entry, name):
    value_type = entry.get("type")
    if value_type is None:
        value_type = entry.get("value_type", "text")
        value = entry.get("expected_value", "")
        parse_json = value_type != "text"
    else:
        value = entry.get(value_type)
        parse_json = value_type == "json_value"

    if parse_json:
        try:
            value = json.loads(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name}: enter a valid {value_type} value.") from exc

    if value_type == "boolean" and type(value) is not bool:
        raise ValueError(f"{name}: enter true or false.")
    if value_type == "integer" and type(value) is not int:
        raise ValueError(f"{name}: enter an integer.")
    if value_type == "number" and (type(value) not in (int, float) or not isfinite(value)):
        raise ValueError(f"{name}: enter a finite number.")
    if value_type == "color_gui":
        if (
            not isinstance(value, (tuple, list)) or len(value) != 3
            or not all(type(channel) is int and 0 <= channel <= 255 for channel in value)
        ):
            raise ValueError(f"{name}: enter three RGB values from 0 to 255.")
        return [channel / 255 for channel in value]
    if value_type == "color":
        if (
            not isinstance(value, (tuple, list)) or len(value) not in (3, 4)
            or not all(type(channel) in (int, float) and 0 <= channel <= 1 for channel in value)
        ):
            raise ValueError(f"{name}: enter three or four color values from 0 to 1.")
        return list(value)
    if value is None:
        raise ValueError(f"{name}: enter a value instead of null.")
    return value


def unknown_write_knobs(node, values):
    supported = {knob.name for knob in node.knobs()} | {"tile_color"}
    return sorted(set(values) - supported)
