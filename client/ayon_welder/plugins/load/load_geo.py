"""Load published geometry as a Welder ReadGeo node."""

from ayon_welder import container_loader


class LoadWelderGeo(container_loader.FileContainerLoader):
    label = "Load Geo"
    icon = "cube"
    node_type = "ReadGeo"
    product_base_types = {"model", "pointcache", "animation", "fbx", "usd"}
    product_types = product_base_types
    extensions = {
        "abc", "obj", "fbx", "usd", "usda", "usdc", "usdz", "glb", "gltf",
    }
