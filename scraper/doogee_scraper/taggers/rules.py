from __future__ import annotations

import re
from collections.abc import Iterable


KEYWORD_TAGS: tuple[tuple[str, str], ...] = (
    ("rugged", "rugged"),
    ("rugged phone", "rugged_phone"),
    ("android", "android"),
    ("android 14", "android_14"),
    ("android 15", "android_15"),
    ("android 16", "android_16"),
    ("5g", "5g"),
    ("4g", "4g"),
    ("lte", "lte"),
    ("waterproof", "waterproof"),
    ("shockproof", "shockproof"),
    ("dustproof", "dustproof"),
    ("ip68", "ip68"),
    ("ip69", "ip69k"),
    ("military", "military_grade"),
    ("mil-std", "mil_std"),
    ("battery", "battery"),
    ("large battery", "large_battery"),
    ("fast charge", "fast_charge"),
    ("120w", "120w_fast_charge"),
    ("66w", "66w_fast_charge"),
    ("projector", "projector_phone"),
    ("laser", "laser_measure"),
    ("night vision", "night_vision"),
    ("200mp", "200mp_camera"),
    ("camera", "camera_phone"),
    ("tablet", "tablet"),
    ("student", "student_use"),
    ("learning", "kids_learning"),
    ("work", "professional_use"),
    ("productivity", "productivity"),
    ("keyboard", "keyboard_support"),
    ("stylus", "stylus_support"),
    ("headphone", "headphones"),
    ("headphones", "headphones"),
    ("bone conduction", "bone_conduction_headphones"),
    ("swim", "swimming"),
    ("swimming", "swimming"),
    ("running", "running"),
    ("speaker", "speaker"),
    ("smartwatch", "smartwatch"),
    ("gps", "gps"),
    ("offline maps", "offline_maps"),
    ("camping", "camping"),
    ("hiking", "hiking"),
    ("outdoor", "outdoor"),
    ("construction", "construction"),
    ("budget", "budget"),
    ("cheap", "budget"),
    ("compare", "comparison"),
    ("comparison", "comparison"),
    ("how to choose", "how_to_choose"),
    ("top pick", "top_pick"),
    ("best", "recommendation"),
)


FAMILY_TAGS: tuple[tuple[str, str], ...] = (
    ("v max", "v_max_series"),
    ("s200", "s_series"),
    ("s300", "s_series"),
    ("blade", "blade_series"),
    ("fire", "fire_series"),
    ("tab", "tab_series"),
    ("u10", "u_series"),
    ("u11", "u_series"),
    ("u13", "u_series"),
    ("t40", "t_series"),
    ("anywise", "anywise_series"),
    ("bonebeat", "bonebeat_series"),
    ("boneair", "boneair_series"),
    ("field", "field_series"),
)


def tag_text(*values: str, base_tags: Iterable[str] = ()) -> list[str]:
    haystack = " ".join(values).lower()
    tags = {normalize_tag(tag) for tag in base_tags if tag}

    for keyword, tag in KEYWORD_TAGS:
        if keyword in haystack:
            tags.add(tag)

    for keyword, tag in FAMILY_TAGS:
        if keyword in haystack:
            tags.add(tag)

    for match in re.findall(r"(\d{4,5})\s*mah", haystack):
        tags.add(f"{match}mah")
        if int(match) >= 10000:
            tags.add("large_battery")
        if int(match) >= 20000:
            tags.add("mega_battery")

    for match in re.findall(r"(\d{1,3})\s*gb\s*(?:ram)?", haystack):
        amount = int(match)
        if amount >= 12:
            tags.add("large_ram")
        tags.add(f"{amount}gb_ram")

    for match in re.findall(r"(\d{3,4})\s*gb\s*(?:rom|storage)?", haystack):
        tags.add(f"{int(match)}gb_storage")

    return sorted(tags)


def tag_product_type(product_type: str, title: str = "") -> list[str]:
    value = f"{product_type} {title}".lower()
    tags: set[str] = {"product_page"}
    if "rugged" in value or "phone" in value:
        tags.add("smartphone")
    if "rugged" in value:
        tags.add("rugged_phone")
    if "tablet" in value or "tab" in value:
        tags.update({"tablet", "android_tablet"})
    if "watch" in value:
        tags.add("smartwatch")
    if "headphone" in value or "bone" in value:
        tags.add("headphones")
    if "speaker" in value:
        tags.add("speaker")
    if "charger" in value or "accessory" in value:
        tags.add("accessory")
    return sorted(tags)


def price_tags(price: float | None) -> list[str]:
    if price is None:
        return []
    thresholds = [100, 150, 200, 300, 400, 500, 600]
    tags = [f"under_{threshold}" for threshold in thresholds if price < threshold]
    if price >= 600:
        tags.append("over_600")
    if price < 300:
        tags.extend(["budget", "affordable"])
    elif price < 600:
        tags.append("mid_price")
    else:
        tags.append("premium")
    return tags


def normalize_tag(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
