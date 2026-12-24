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
    """Enumeration stand-in: every member is its own name, and unknown requests are kept."""
    def __init__(self, names):
        self.unknown = []
        for name in names:
            setattr(self, name, name)

    def __getattr__(self, name):
        if not name.startswith("_"):
            self.unknown.append(name)
        raise AttributeError(name)


# The names the runtime may ask for. docs/API_COMPATIBILITY.md says how they were checked
# against the Revit API; a name that is not listed here makes a test fail.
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
    "ASSEMBLY_CODE", "KEYNOTE_PARAM",
)


BUILT_IN_CATEGORIES = (
    "OST_PipeCurves", "OST_PipeFitting", "OST_PipeAccessory", "OST_Conduit", "OST_ConduitFitting",
    "OST_CableTray", "OST_CableTrayFitting", "OST_DuctCurves", "OST_DuctFitting",
    "OST_MechanicalEquipment", "OST_StructuralFoundation", "OST_StructuralFraming", "OST_Floors",
    "OST_Walls", "OST_GenericModel",
)


class ModelWriteAttempt(BaseException):
    """Not an Exception, so that no ``except Exception`` in the runtime can hide it."""


def _refuse_write(*args, **kwargs):
    raise ModelWriteAttempt("The extension tried to change the model")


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

    Set = _refuse_write
    SetValueString = _refuse_write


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


class UnreadableElement(Element):
    """An element whose properties raise, as an element deleted meanwhile would."""
    @property
    def UniqueId(self):
        raise RuntimeError("element is not readable")

    @UniqueId.setter
    def UniqueId(self, value):
        pass


class Point(object):
    def __init__(self, x, y, z):
        self.X, self.Y, self.Z = x, y, z


class LocationPoint(object):
    def __init__(self, x, y, z):
        self.Point = Point(x, y, z)


class LocationCurve(object):
    pass


class Shift(object):
    """Link transform that only moves along X."""
    def __init__(self, x):
        self._x = x

    def OfPoint(self, point):
        return Point(point.X + self._x, point.Y, point.Z)


class RevitLinkInstance(Element):
    def __init__(self, element_id, name, document=None, transform=None):
        Element.__init__(self, element_id, name)
        self._document = document
        self._transform = transform

    def GetLinkDocument(self):
        return self._document

    def GetTotalTransform(self):
        return self._transform


class Document(object):
    """``categories`` maps a BuiltInCategory name to its elements, or to an exception to raise."""
    def __init__(self, title, elements=(), categories=None, links=()):
        self.Title = title
        self.PathName = ""
        self.IsWorkshared = False
        self.ProjectInformation = None
        self.categories = categories or {}
        self.links = list(links)
        self._elements = dict((element.Id.Value, element) for element in elements)

    Delete = _refuse_write
    Regenerate = _refuse_write
    Save = _refuse_write

    def GetElement(self, element_id):
        value = getattr(element_id, "Value", None)
        if value is None:
            value = element_id.IntegerValue
        return self._elements.get(value)


class FilteredElementCollector(object):
    def __init__(self, doc):
        self._doc = doc
        self._found = []

    def OfClass(self, wanted):
        if wanted is not RevitLinkInstance:
            raise ValueError("The stand-in only collects link instances by class")
        self._found = self._doc.links
        return self

    def OfCategory(self, category):
        self._found = self._doc.categories.get(category, [])
        return self

    def WhereElementIsNotElementType(self):
        return self

    def ToElements(self):
        if isinstance(self._found, Exception):
            raise self._found
        return self._found


def _db_module():
    db = types.ModuleType("pyrevit.DB")
    db.BuiltInParameter = _Names(BUILT_IN_PARAMETERS)
    db.StorageType = _Names(("String", "Integer", "Double", "ElementId"))
    db.BuiltInCategory = _Names(BUILT_IN_CATEGORIES)
    db.LocationPoint = LocationPoint
    db.LocationCurve = LocationCurve
    db.RevitLinkInstance = RevitLinkInstance
    db.FilteredElementCollector = FilteredElementCollector
    db.Transaction = db.SubTransaction = db.TransactionGroup = _refuse_write
    return db


class Output(object):
    def __init__(self):
        self.lines = []
        self.tables = []

    def close_others(self):
        pass

    def print_md(self, line):
        self.lines.append(line)

    def print_table(self, rows, columns=None):
        self.tables.append((columns, rows))


class ButtonSession(object):
    """Run one button script with prepared dialog answers; an answer of None is a cancel."""
    def __init__(self, doc=None, files=(), folder=None):
        self.output = Output()
        self.alerts = []
        self.exited = False
        self._files = list(files)
        self._folder = folder
        self._doc = doc

    def _forms(self):
        forms = types.ModuleType("pyrevit.forms")
        forms.pick_file = lambda file_ext="*", title=None: self._files.pop(0)
        forms.pick_folder = lambda title=None: self._folder
        forms.alert = lambda message, title=None, warn_icon=True: self.alerts.append(message)
        return forms

    def _script(self):
        script = types.ModuleType("pyrevit.script")
        script.get_output = lambda: self.output
        script.exit = sys.exit
        return script

    def _revit(self):
        revit = types.ModuleType("pyrevit.revit")
        revit.doc = self._doc
        revit.Transaction = revit.TransactionGroup = _refuse_write
        return revit

    def run(self, path):
        module = install()
        module.forms, module.script, module.revit = self._forms(), self._script(), self._revit()
        with open(path, "rb") as stream:
            code = compile(stream.read(), path, "exec")
        try:
            exec(code, {"__name__": "__main__", "__file__": path})
        except SystemExit:
            self.exited = True
        finally:
            del module.forms, module.script, module.revit
        return self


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
