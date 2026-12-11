"""Project settings for optional Welder publish checks."""


def skip_product_validation(instance, settings):
    types = {
        name.strip().casefold()
        for name in settings.get("skip_validation_product_types", [])
        if name.strip()
    }
    return any(
        instance.data.get(key, "").casefold() in types
        for key in ("productType", "productBaseType")
        if instance.data.get(key)
    )
