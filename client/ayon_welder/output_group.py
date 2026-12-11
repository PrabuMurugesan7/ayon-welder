"""Locate Write nodes in AYON output groups and legacy workfiles."""

from .workfiles import CONTAINER_PARAM


def managed_outputs(comp):
    for node_type in ("Group", "Write"):
        for node in comp.nodes(node_type):
            data = node[CONTAINER_PARAM].raw
            if isinstance(data, dict) and data.get("creator_identifier"):
                yield node, data


def output_write(comp, node):
    if node.type == "Write":
        return node
    writes = comp.nodes("Write", group=node.name)
    if len(writes) != 1:
        raise ValueError(f"{node.name} must contain exactly one Write node.")
    return writes[0]


GROUP_BUTTON_SCRIPT = """\
import welder
group = welder.this_node()
comp = welder.comp()
writes = comp.nodes("Write", group=group.name)
if len(writes) != 1:
    raise ValueError(f"{group.name} must contain exactly one Write node.")
write = writes[0]
"""
