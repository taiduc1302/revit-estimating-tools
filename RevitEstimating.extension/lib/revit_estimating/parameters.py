# -*- coding: utf-8 -*-
"""Safe Revit parameter access. Imported only inside Revit/pyRevit."""
from __future__ import absolute_import, print_function

from pyrevit import DB

from .utils import to_text

# ElementId.InvalidElementId. Ids below it name Revit's own built-in objects
# (categories, parameters, patterns), so they are set values, not missing ones.
INVALID_ELEMENT_ID = -1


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
        try:
            param = element.LookupParameter(name)
            usable = param is not None and param.HasValue
        except Exception:
            continue
        if usable:
            yield param


def get_parameter(element, built_in_names=None, lookup_names=None):
    for param in _parameters_with_value(element, built_in_names, lookup_names):
        return param
    return None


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


def first_double(elements, built_in_names=None, lookup_names=None):
    for element in elements:
        value = parameter_double(get_parameter(element, built_in_names, lookup_names))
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
