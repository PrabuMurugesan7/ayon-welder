"""Resolve the executable version for a Welder Deadline job."""

import os
import re


def deadline_welder_version(plugin_info):
    version = str((plugin_info or {}).get("Version") or "").strip()
    if version:
        return version

    app_name = os.environ.get("AYON_APP_NAME", "")
    match = re.fullmatch(r"welder/([0-9]+(?:[.-][0-9]+)+)", app_name)
    if match:
        return match[1].replace("-", ".")

    raise ValueError(
        'Launch a versioned Welder application in AYON or set "Version" '
        'in the Deadline profile Additional Plugin Info.'
    )
