# -*- coding: utf-8 -*-
"""Safe Revit parameter access. Imported only inside Revit/pyRevit."""
from __future__ import absolute_import, print_function

from pyrevit import DB

from .utils import to_text

# ElementId.InvalidElementId. Ids below it name Revit's own built-in objects
# (categories, parameters, patterns), so they are set values, not missing ones.
INVALID_ELEMENT_ID = -1

# SpecTypeId members per kind of measure. Revit stores every one of them in feet, square feet or cubic feet.
MEASURE_SPECS = {
    "LENGTH": ("Length", "PipeSize", "DuctSize", "ConduitSize", "CableTraySize", "PipeDimension", "SectionDimension"),
    "AREA": ("Area",),
    "VOLUME": ("Volume", "PipingVolume"),
}


def element_id_value(element_id):
    if element_id is None:
        return None
    try:
        return int(element_id.Value)
    except Exception:
        try:
            return int(element_id.IntegerValue)
        except Exception:
            return None


def built_in_parameter(name):
    return getattr(DB.BuiltInParameter, name, None)


def is_revit_parameter(param):
    """True for Revit's own parameters. Those that a user, a template or a family made have positive ids."""
    try:
        param_id = element_id_value(param.Id)
    except Exception:
        return False
    return param_id is not None and param_id < INVALID_ELEMENT_ID


def _spec_name(spec):
    """The identifier without its version, as ForgeTypeId.NameEquals compares it."""
    return to_text(getattr(spec, "TypeId", None)).split("-")[0]


def measures(param, kind):
    """True when Revit says that the parameter holds a length, area or volume, so that its unit is known."""
    try:
        definition = param.Definition
        # GetDataType exists since Revit 2022, GetSpecTypeId in 2021.
        read = getattr(definition, "GetDataType", None) or definition.GetSpecTypeId
        found = _spec_name(read())
    except Exception:
        return False
    return bool(found) and found in [_spec_name(getattr(DB.SpecTypeId, name, None)) for name in MEASURE_SPECS[kind]]


def _parameters_by_name(element, name):
    """Every parameter with this display name, Revit's own first.

    LookupParameter would return any one of them: a user or family parameter can have the name of a built-in one.
    """
    try:
        found = list(element.GetParameters(name))
    except Exception:
        return []
    return sorted(found, key=lambda param: (not is_revit_parameter(param), element_id_value(getattr(param, "Id", None)) or 0))


def _parameters_with_value(element, built_in_names=None, lookup_names=None):
    """Yield every listed parameter that reports a value, in fallback order."""
    if element is None:
        return
    for name in built_in_names or []:
        bip = built_in_parameter(name)
        if bip is None:
            continue
        try:
            param = element.get_Parameter(bip)
            usable = param is not None and param.HasValue
        except Exception:
            continue
        if usable:
            yield param
    for name in lookup_names or []:
        for param in _parameters_by_name(element, name):
            try:
                usable = param.HasValue
            except Exception:
                continue
            if usable:
                yield param


def parameter_double(param):
    if param is None:
        return None
    try:
        if param.StorageType == DB.StorageType.Double:
            return float(param.AsDouble())
    except Exception:
        pass
    return None


def _element_name(doc, element_id):
    try:
        element = doc.GetElement(element_id)
        if element is None:
            return None
        try:
            return to_text(element.Name)
        except Exception:
            return to_text(DB.Element.Name.GetValue(element))
    except Exception:
        return None


def parameter_text(param, doc=None):
    """Return the value as text; an unset element id is None, an unresolved one its number."""
    if param is None:
        return None
    try:
        storage = param.StorageType
        if storage == DB.StorageType.String:
            return param.AsString()
        if storage == DB.StorageType.Integer:
            return to_text(param.AsInteger())
        if storage == DB.StorageType.ElementId:
            element_id = param.AsElementId()
            if element_id_value(element_id) == INVALID_ELEMENT_ID:
                return None
            resolved = _element_name(doc, element_id) if doc is not None else None
            return resolved or to_text(element_id_value(element_id))
        if storage == DB.StorageType.Double:
            try:
                display = param.AsValueString()
                if display:
                    return display
            except Exception:
                pass
            return to_text(param.AsDouble())
    except Exception:
        pass
    return None


def first_double(elements, kind, built_in_names=None, lookup_names=None, revit_only=False):
    """Return the first number in Revit's internal unit for this kind of measure.

    A parameter found by its display name counts only when Revit says that it holds such a measure: a plain
    number has no unit. With ``revit_only`` it also has to be Revit's own, because a value that somebody typed
    into a parameter called "Area" is not a measured area.
    """
    for element in elements:
        for param in _parameters_with_value(element, built_in_names):
            value = parameter_double(param)
            if value is not None:
                return value
        for param in _parameters_with_value(element, None, lookup_names):
            if (revit_only and not is_revit_parameter(param)) or not measures(param, kind):
                continue
            value = parameter_double(param)
            if value is not None:
                return value
    return None


def first_text(elements, doc, built_in_names=None, lookup_names=None):
    """Return the first text that is not blank; HasValue alone does not end the search."""
    for element in elements:
        for param in _parameters_with_value(element, built_in_names, lookup_names):
            value = parameter_text(param, doc)
            if to_text(value).strip():
                return value
    return None
