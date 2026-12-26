# -*- coding: utf-8 -*-
"""Quantity aggregation helpers."""
from __future__ import absolute_import, division, print_function

from .fingerprint import size_label
from .utils import to_text, is_number, rounded

# Revit works out layer volumes and the element volume separately. Below this share a difference is rounding.
MATERIAL_VOLUME_TOLERANCE = 0.001


def _excluded_from_quantity_aggregation(element):
    return bool(element.get("quantity_aggregation_excluded"))


def _work_labels(element):
    """Phases and design option as Revit names them.

    They are part of every total, so demolition, existing work and alternative
    options never add up with new work. Raw names are used on purpose: deciding
    "existing" or "new" from a phase name would be a guess.
    """
    return (
        to_text(element.get("phase_created")),
        to_text(element.get("phase_demolished")),
        to_text(element.get("design_option")),
    )


def material_volume_excess(element):
    """How far the volumes of the materials exceed the volume of the element, in m3; 0.0 when they do not."""
    if element.get("primary_quantity_type") != "VOLUME" or not is_number(element.get("primary_quantity_value")):
        return 0.0
    total = float(element["primary_quantity_value"])
    layers = (element.get("quantities") or {}).get("by_material") or []
    excess = sum([float(item["volume_m3"]) for item in layers if is_number(item.get("volume_m3"))]) - total
    return excess if excess > abs(total) * MATERIAL_VOLUME_TOLERANCE else 0.0


def _quantity_parts(element):
    """The primary quantity as [(material, quantity)]: one part, or one per material for a volume with layers.

    An area or a length belongs to the whole build-up and is never divided. What no material accounts for stays
    in the totals without a material name.
    """
    total = float(element["primary_quantity_value"])
    whole = [(to_text(element.get("material")), total)]
    if element.get("primary_quantity_type") != "VOLUME" or material_volume_excess(element):
        return whole
    layers = (element.get("quantities") or {}).get("by_material") or []
    parts = [(to_text(item.get("material")), float(item["volume_m3"])) for item in layers
             if is_number(item.get("volume_m3")) and float(item["volume_m3"]) > 0]
    rest = total - sum([value for _, value in parts])
    if not parts or (len(parts) == 1 and rest <= total * MATERIAL_VOLUME_TOLERANCE):
        return whole
    return parts + ([("", rest)] if rest > total * MATERIAL_VOLUME_TOLERANCE else [])


def aggregation_key(element, material):
    return (
        to_text(element.get("source_document")),
        to_text(element.get("category")),
        to_text(element.get("family")),
        to_text(element.get("type")),
        to_text(element.get("system")),
        material,
        size_label(element),
    ) + _work_labels(element) + (to_text(element.get("primary_quantity_unit")),)


def aggregate_primary_quantities(elements):
    groups = {}
    for element in elements:
        if _excluded_from_quantity_aggregation(element):
            continue
        value = element.get("primary_quantity_value")
        unit = element.get("primary_quantity_unit")
        if not unit or not is_number(value) or float(value) <= 0:
            continue
        for material, part in _quantity_parts(element):
            row = groups.setdefault(aggregation_key(element, material), {"quantity": 0.0, "element_count": 0})
            row["quantity"] += part
            row["element_count"] += 1
    result = []
    for key in sorted(groups.keys()):
        value = groups[key]
        result.append({
            "source_document": key[0], "category": key[1], "family": key[2],
            "type": key[3], "system": key[4], "material": key[5],
            "size": key[6], "phase_created": key[7], "phase_demolished": key[8],
            "design_option": key[9], "unit": key[10],
            "quantity": rounded(value["quantity"]),
            "element_count": value["element_count"],
        })
    return result


def _revision_aggregation_key(element, material):
    scope = to_text(element.get("source_scope_key")).strip() or to_text(element.get("source_document"))
    return (
        scope,
        to_text(element.get("category")),
        to_text(element.get("family")),
        to_text(element.get("type")),
        to_text(element.get("system")),
        material,
        size_label(element),
    ) + _work_labels(element) + (to_text(element.get("primary_quantity_unit")),)


def _revision_aggregate(elements):
    groups = {}
    for element in elements:
        if _excluded_from_quantity_aggregation(element):
            continue
        value = element.get("primary_quantity_value")
        unit = element.get("primary_quantity_unit")
        if not unit or not is_number(value) or float(value) <= 0:
            continue
        for material, part in _quantity_parts(element):
            row = groups.setdefault(_revision_aggregation_key(element, material), {
                "quantity": 0.0,
                "element_count": 0,
                "source_document": to_text(element.get("source_document")),
            })
            row["quantity"] += part
            row["element_count"] += 1
    return groups


def quantity_delta(baseline_elements, current_elements):
    """Aggregate revision deltas by stable source scope, not by RVT filename/path."""
    old = _revision_aggregate(baseline_elements)
    new = _revision_aggregate(current_elements)
    rows = []
    for key in sorted(set(old.keys()) | set(new.keys())):
        old_row = old.get(key, {})
        new_row = new.get(key, {})
        before = old_row.get("quantity", 0.0)
        after = new_row.get("quantity", 0.0)
        baseline_source = old_row.get("source_document", "")
        current_source = new_row.get("source_document", "")
        rows.append({
            "source_scope_key": key[0],
            "source_document": current_source or baseline_source,
            "baseline_source_document": baseline_source,
            "current_source_document": current_source,
            "category": key[1], "family": key[2],
            "type": key[3], "system": key[4], "material": key[5],
            "size": key[6], "phase_created": key[7], "phase_demolished": key[8],
            "design_option": key[9], "unit": key[10],
            "baseline_quantity": rounded(before), "current_quantity": rounded(after),
            "delta": rounded(after - before),
        })
    return rows
