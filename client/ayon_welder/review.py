"""Review eligibility for Welder products."""


def is_reviewable_render(instance):
    return (
        instance.data.get("productType") == "render"
        and instance.data.get("creator_attributes", {}).get("reviewable", True)
    )
