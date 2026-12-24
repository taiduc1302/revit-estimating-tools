# -*- coding: utf-8 -*-
"""Small stand-in for the parts of ``pyrevit`` that the extension uses.

This is NOT Revit. It only lets the real extraction code run in tests. Values,
units and ``HasValue`` behaviour are what a test sets by hand, so a passing test
says nothing about what Autodesk Revit really returns. See docs/TESTING.md.

The file stays Python 2.7 compatible so that IronPython 2.7 can load it.
"""
from __future__ import absolute_import, print_function

import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "RevitEstimating.extension", "lib")


class _Names(object):
    """Enumeration stand-in: every member is its own name."""
    def __init__(self, names):
        for name in names:
            setattr(self, name, name)


BUILT_IN_PARAMETERS = (
    "PROJECT_NAME", "PROJECT_NUMBER",
    "LEVEL_PARAM", "FAMILY_LEVEL_PARAM", "INSTANCE_REFERENCE_LEVEL_PARAM",
    "INSTANCE_SCHEDULE_ONLY_LEVEL_PARAM", "SCHEDULE_LEVEL_PARAM", "SCHEDULE_BASE_LEVEL_PARAM",
    "RBS_START_LEVEL_PARAM", "PHASE_CREATED", "PHASE_DEMOLISHED",
    "CURVE_ELEM_LENGTH", "INSTANCE_LENGTH_PARAM", "HOST_AREA_COMPUTED", "HOST_VOLUME_COMPUTED",
    "RBS_PIPE_DIAMETER_PARAM", "RBS_CONDUIT_DIAMETER_PARAM", "RBS_CURVE_DIAMETER_PARAM",
    "RBS_CURVE_WIDTH_PARAM", "RBS_CURVE_HEIGHT_PARAM", "RBS_CABLETRAY_WIDTH_PARAM",
    "RBS_CABLETRAY_HEIGHT_PARAM", "RBS_CALCULATED_SIZE", "RBS_DUCT_SIZE_FORMATTED_PARAM",
    "RBS_SYSTEM_NAME_PARAM", "RBS_PIPING_SYSTEM_TYPE_PARAM", "RBS_DUCT_SYSTEM_TYPE_PARAM",
    "RBS_CABLETRAYCONDUIT_SYSTEM_TYPE", "RBS_SYSTEM_CLASSIFICATION_PARAM", "RBS_CTC_SERVICE_TYPE",
    "RBS_CABLETRAYCONDUITRUN_LENGTH_PARAM", "RBS_PIPE_VOLUME_PARAM", "RBS_PIPE_MATERIAL_PARAM",
    "STRUCTURAL_MATERIAL_PARAM", "MATERIAL_ID_PARAM", "ALL_MODEL_MARK", "ALL_MODEL_DESCRIPTION",
    "ALL_MODEL_INSTANCE_COMMENTS", "ALL_MODEL_TYPE_COMMENTS", "ALL_MODEL_MODEL", "UNIFORMAT_CODE",
    "KEYNOTE_PARAM",
)


class ElementId(object):
    """``Value`` exists since Revit 2024; older versions only have ``IntegerValue``."""
    def __init__(self, value, legacy=False):
        if legacy:
            self.IntegerValue = value
        else:
            self.Value = value


class Parameter(object):
    def __init__(self, storage, value, has_value=True):
        self.StorageType = storage
        self.HasValue = has_value
        self._value = value

    def _read(self, storage):
        if self.StorageType != storage:
            raise ValueError("Parameter is stored as %s, not %s" % (self.StorageType, storage))
        return self._value

    def AsString(self):
        return self._read("String")

    def AsInteger(self):
        return self._read("Integer")

    def AsDouble(self):
        return self._read("Double")

    def AsElementId(self):
        return self._read("ElementId")

    def AsValueString(self):
        return None


def text(value):
    return Parameter("String", value)


def number(value):
    return Parameter("Double", value)


def reference(value, legacy=False):
    return Parameter("ElementId", ElementId(value, legacy))


class Named(object):
    def __init__(self, name):
        self.Name = name


class Element(object):
    """``built_in`` is keyed by BuiltInParameter name, ``displayed`` by display name."""
    def __init__(self, element_id, name="", built_in=None, displayed=None, type_id=-1, level_id=-1,
                 design_option=None):
        self.Id = ElementId(element_id)
        self.UniqueId = "uid-%s" % element_id
        self.Name = name
        self.LevelId = ElementId(level_id)
        self.DesignOption = Named(design_option) if design_option else None
        self.Location = None
        self._type_id = ElementId(type_id)
        self._built_in = built_in or {}
        self._displayed = displayed or {}

    def GetTypeId(self):
        return self._type_id

    def get_Parameter(self, built_in_parameter):
        return self._built_in.get(built_in_parameter)

    def LookupParameter(self, name):
        return self._displayed.get(name)

    def get_BoundingBox(self, view):
        return None


class Document(object):
    def __init__(self, title, elements=()):
        self.Title = title
        self.PathName = ""
        self.IsWorkshared = False
        self._elements = dict((element.Id.Value, element) for element in elements)

    def GetElement(self, element_id):
        value = getattr(element_id, "Value", None)
        if value is None:
            value = element_id.IntegerValue
        return self._elements.get(value)


class _Location(object):
    pass


def _db_module():
    db = types.ModuleType("pyrevit.DB")
    db.BuiltInParameter = _Names(BUILT_IN_PARAMETERS)
    db.StorageType = _Names(("String", "Integer", "Double", "ElementId"))
    db.LocationPoint = type("LocationPoint", (_Location,), {})
    db.LocationCurve = type("LocationCurve", (_Location,), {})
    return db


def install():
    """Make ``from pyrevit import DB`` and the extension library importable."""
    if LIB not in sys.path:
        sys.path.insert(0, LIB)
    module = sys.modules.get("pyrevit")
    if module is None:
        module = types.ModuleType("pyrevit")
        module.DB = _db_module()
        sys.modules["pyrevit"] = module
    return module


def context(doc):
    return {"doc": doc, "document_id": "doc", "document_identity": doc.Title,
            "source_document": doc.Title, "is_linked": False, "transform": None}
