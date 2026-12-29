# -*- coding: utf-8 -*-
"""Revit document/link and category collectors."""
from __future__ import absolute_import, print_function

from pyrevit import DB

from .hashing import sha256_text
from .parameters import element_id_value, first_text
from .utils import to_text


def _document_path(doc):
    try:
        path = doc.PathName
        if path:
            return to_text(path)
    except Exception:
        pass
    return to_text(getattr(doc, "Title", "Unsaved Model"))


def document_identity(doc):
    return _document_path(doc)


def _link_name(link_instance):
    try:
        return to_text(link_instance.Name)
    except Exception:
        return "Revit Link"


def design_option_label(element, doc):
    """Option set and option as Revit names them, or None for the main model.

    The set is part of the label: "Option 1" is the name Revit gives the first option of every set.
    """
    option = getattr(element, "DesignOption", None)
    if option is None:
        return None
    try:
        name = to_text(option.Name)
    except Exception:
        try:
            name = to_text(DB.Element.Name.GetValue(option))
        except Exception:
            name = "option %s" % to_text(element_id_value(getattr(option, "Id", None)))
    try:
        primary = bool(option.IsPrimary)
    except Exception:
        primary = False
    if primary and "primary" not in name.lower():
        name = "%s (primary)" % name
    option_set = first_text([option], doc, ["OPTION_SET_ID"], [])
    return "%s : %s" % (option_set, name) if option_set else name


def _link_type(instance, doc):
    try:
        return doc.GetElement(instance.GetTypeId())
    except Exception:
        return None


def _is_nested(instance, doc):
    try:
        return bool(_link_type(instance, doc).IsNestedLink)
    except Exception:
        return False


def _is_overlay(instance, doc):
    try:
        return _link_type(instance, doc).AttachmentType == DB.AttachmentType.Overlay
    except Exception:
        return False


def _nested_link_issues(contexts):
    """Report every link inside a link whose elements are not part of the extraction.

    Whether the collector of the host lists such inner links as well is not documented. A link that it
    lists as nested has a context of its own; every other one is missing and must not look like no scope.
    """
    issues = []
    read = set(context["document_identity"] for context in contexts if context.get("is_nested_link"))
    for context in contexts:
        if not context["is_linked"]:
            continue
        doc = context["doc"]
        try:
            instances = list(DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance).ToElements())
        except Exception as exc:
            issues.append({
                "rule_id": "LINK_COLLECTION_FAILED", "severity": "HIGH", "source_document": context["source_document"],
                "message": "Revit link collection failed inside a linked model: %s" % to_text(exc),
                "values": {"link_instance_id": context["link_instance_id"]}
            })
            continue
        for instance in instances:
            try:
                inner_doc = instance.GetLinkDocument()
            except Exception:
                inner_doc = None
            if inner_doc is not None and document_identity(inner_doc) in read:
                continue
            overlay = _is_overlay(instance, doc)
            issues.append({
                "rule_id": "NESTED_LINK_NOT_EXTRACTED", "severity": "INFO" if overlay else "HIGH",
                "source_document": context["source_document"],
                "message": "%s inside a linked model is not part of the quantities: %s" % (
                    "An overlay link" if overlay else "A link", _link_name(instance)),
                "values": {"outer_link_instance_id": context["link_instance_id"],
                           "link_instance_id": element_id_value(instance.Id), "link_instance_name": _link_name(instance)}
            })
    return issues


def collect_document_contexts(host_doc):
    contexts = [{
        "doc": host_doc,
        "document_id": sha256_text(document_identity(host_doc))[:16],
        "document_identity": document_identity(host_doc),
        "source_document": to_text(host_doc.Title),
        "is_linked": False,
        "link_instance_name": None,
        "link_instance_id": None,
        "link_instance_unique_id": None,
        "transform": None,
    }]
    link_issues = []
    try:
        instances = DB.FilteredElementCollector(host_doc).OfClass(DB.RevitLinkInstance).ToElements()
    except Exception as exc:
        link_issues.append({
            "rule_id": "LINK_COLLECTION_FAILED", "severity": "HIGH", "source_document": to_text(host_doc.Title),
            "message": "Revit link collection failed: %s" % to_text(exc),
            "values": {}
        })
        return contexts, link_issues

    for instance in instances:
        link_doc = None
        try:
            link_doc = instance.GetLinkDocument()
        except Exception:
            link_doc = None
        if link_doc is None and _is_nested(instance, host_doc) and _is_overlay(instance, host_doc):
            continue  # Revit leaves it out on purpose; _nested_link_issues names it.
        if link_doc is None:
            link_issues.append({
                "rule_id": "LINK_UNLOADED", "severity": "HIGH", "source_document": to_text(host_doc.Title),
                "message": "Revit link is unloaded or unavailable: %s" % _link_name(instance),
                "values": {"link_instance_id": element_id_value(instance.Id), "link_instance_name": _link_name(instance)}
            })
            continue
        try:
            transform = instance.GetTotalTransform()
        except Exception:
            try:
                transform = instance.GetTransform()
            except Exception:
                transform = None
        if transform is None:
            link_issues.append({
                "rule_id": "LINK_TRANSFORM_UNAVAILABLE", "severity": "MEDIUM", "source_document": to_text(link_doc.Title),
                "message": "Linked-model transform could not be resolved: %s" % _link_name(instance),
                "values": {"link_instance_id": element_id_value(instance.Id), "link_instance_name": _link_name(instance)}
            })
        contexts.append({
            "doc": link_doc,
            "document_id": sha256_text(document_identity(link_doc))[:16],
            "document_identity": document_identity(link_doc),
            "source_document": to_text(link_doc.Title),
            "is_linked": True,
            "link_instance_name": _link_name(instance),
            "link_instance_id": element_id_value(instance.Id),
            "link_instance_unique_id": to_text(getattr(instance, "UniqueId", "")),
            "transform": transform,
            "design_option": design_option_label(instance, host_doc),
            "is_nested_link": _is_nested(instance, host_doc),
        })
    return contexts, link_issues + _nested_link_issues(contexts)


def collect_category_elements(context, spec):
    bic_name = spec.get("bic", "")
    bic = getattr(DB.BuiltInCategory, bic_name, None)
    if bic is None:
        raise ValueError("Unsupported BuiltInCategory in extraction config: %s" % to_text(bic_name))
    try:
        return list(
            DB.FilteredElementCollector(context["doc"])
            .OfCategory(bic)
            .WhereElementIsNotElementType()
            .ToElements()
        )
    except Exception as exc:
        raise RuntimeError(
            "Category collection failed for %s (%s): %s"
            % (to_text(spec.get("name")), to_text(bic_name), to_text(exc))
        )
