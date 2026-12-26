from __future__ import print_function

import argparse
import hashlib
import json
import os
import sys
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "RevitEstimating.extension", "lib")
if LIB not in sys.path:
    sys.path.insert(0, LIB)

from revit_estimating import __version__, SCHEMA_VERSION
from revit_estimating.comparison_export import write_revision_comparison
from revit_estimating.diff import compare_snapshots
from revit_estimating.hashing import sha256_file
from revit_estimating.doctor import run_doctor
from revit_estimating.package import create_estimating_package
from revit_estimating.snapshot import load_raw_snapshot
from revit_estimating.validation import validate_snapshot_folder, validate_comparison_folder, validation_passed, require_valid_snapshot_input


def print_json(payload):
    print(json.dumps(payload, indent=2, sort_keys=True))


def _report_validation(findings, label, json_output):
    passed = validation_passed(findings)
    if json_output:
        print_json({"passed": passed, "findings": findings})
    elif passed:
        print("PASS: %s is internally consistent" % label)
    else:
        print("FAIL: %s has %s finding(s)" % (label, len(findings)))
        for item in findings:
            print("- %s: %s" % (item.get("code"), item.get("message")))
    return 0 if passed else 1


def doctor_command(args):
    return _report_validation(run_doctor(args.repository), "repository/extension configuration", args.json_output)


def validate_command(args):
    return _report_validation(validate_snapshot_folder(args.folder), "snapshot package", args.json_output)


def validate_comparison_command(args):
    findings = validate_comparison_folder(args.folder, verify_inputs=not args.skip_input_files)
    return _report_validation(findings, "revision comparison package", args.json_output)


def compare_command(args):
    try:
        require_valid_snapshot_input(args.baseline, label="Baseline", allow_standalone=args.allow_standalone)
        require_valid_snapshot_input(args.current, label="Current", allow_standalone=args.allow_standalone)
        baseline = load_raw_snapshot(args.baseline)
        current = load_raw_snapshot(args.current)
        result = compare_snapshots(baseline, current)
        output_root = os.path.abspath(args.output or os.getcwd())
        if not os.path.isdir(output_root):
            os.makedirs(output_root)
        folder = write_revision_comparison(output_root, result, baseline_path=os.path.abspath(args.baseline), current_path=os.path.abspath(args.current))
    except Exception as exc:
        if args.json_output:
            print_json({"passed": False, "error": str(exc)})
        else:
            print("FAIL: %s" % exc)
        return 1
    summary = result.get("summary") or {}
    warnings = result.get("warnings") or []
    if args.json_output:
        print_json({"passed": True, "output_folder": folder, "summary": summary, "warnings": warnings})
    else:
        print("PASS: revision comparison created at %s" % folder)
        for warning in warnings:
            print("WARNING %s: %s" % (warning.get("code"), warning.get("message")))
        print("Added=%s Removed=%s Modified=%s PossibleRecreated=%s Unchanged=%s" % (
            summary.get("ADDED", 0), summary.get("REMOVED", 0), summary.get("MODIFIED", 0),
            summary.get("POSSIBLE_RECREATED", 0), summary.get("UNCHANGED", 0)))
    return 0


def _benchmark_element(index, key_prefix="u", length=10.0):
    uid = "%s-%s" % (key_prefix, index)
    return {
        "element_key": "HOST:%s" % uid,
        "source_scope_key": "HOST",
        "source_document": "Synthetic.rvt",
        "unique_id": uid,
        "category": "Pipes",
        "family": "Pipe",
        "type": "PVC 300",
        "system": "Storm",
        "material": "PVC",
        "level": "Level 1",
        "mark": "",
        "size": {"diameter_mm": 300.0},
        "location": {"x_m": float(index), "y_m": 0.0, "z_m": 0.0},
        "quantities": {"length_m": float(length)},
        "primary_quantity_type": "LENGTH",
        "primary_quantity_value": float(length),
        "primary_quantity_unit": "M",
        "quantity_aggregation_excluded": False,
        "parameters": {},
    }


def benchmark_command(args):
    count = max(1, int(args.elements))
    replacements = max(0, min(int(args.replacements), count))
    stable = count - replacements
    baseline_elements = []
    current_elements = []
    for index in range(stable):
        baseline_elements.append(_benchmark_element(index, "stable", 10.0))
        current_elements.append(_benchmark_element(index, "stable", 10.0))
    for index in range(replacements):
        baseline_elements.append(_benchmark_element(stable + index, "old", 10.0))
        current_elements.append(_benchmark_element(stable + index, "new", 10.0))

    baseline = {"schema_version": "0.1", "metadata": {"model": {"project_name": "Synthetic"}}, "elements": baseline_elements, "audit_issues": []}
    current = {"schema_version": "0.1", "metadata": {"model": {"project_name": "Synthetic"}}, "elements": current_elements, "audit_issues": []}

    started = time.time()
    result = compare_snapshots(baseline, current)
    elapsed = max(time.time() - started, 0.000001)
    payload = {
        "passed": True,
        "elements_per_snapshot": count,
        "replacements": replacements,
        "elapsed_seconds": round(elapsed, 4),
        "elements_per_second": round((count * 2.0) / elapsed, 2),
        "summary": result.get("summary") or {},
        "warnings": result.get("warnings") or [],
    }
    max_seconds = args.max_seconds
    if max_seconds is not None and elapsed > float(max_seconds):
        payload["passed"] = False
        payload["error"] = "Benchmark exceeded max seconds: %.4f > %.4f" % (elapsed, float(max_seconds))

    if args.json_output:
        print_json(payload)
    else:
        print("PASS" if payload["passed"] else "FAIL")
        print("Elements/snapshot=%s replacements=%s elapsed=%.4fs throughput=%.2f elements/s" % (
            count, replacements, elapsed, payload["elements_per_second"]))
        for warning in payload["warnings"]:
            print("WARNING %s: %s" % (warning.get("code"), warning.get("message")))
    return 0 if payload["passed"] else 1


def _extension_files(extension_root):
    files = []
    for dirpath, dirnames, filenames in os.walk(extension_root):
        dirnames[:] = sorted([name for name in dirnames if name != "__pycache__"])
        for filename in sorted(filenames):
            if filename.endswith((".pyc", ".pyo")) or filename == ".DS_Store":
                continue
            path = os.path.join(dirpath, filename)
            relative = os.path.relpath(path, extension_root)
            files.append((relative, path))
    return sorted(files, key=lambda item: item[0].replace(os.sep, "/"))


def build_extension_command(args):
    findings = run_doctor(ROOT)
    if findings:
        return _report_validation(findings, "repository/extension configuration", args.json_output)

    extension_root = os.path.join(ROOT, "RevitEstimating.extension")
    output_path = os.path.abspath(args.output or os.path.join(ROOT, "dist", "RevitEstimating.extension.zip"))
    extension_abs = os.path.normcase(os.path.abspath(extension_root))
    output_abs = os.path.normcase(output_path)
    if output_abs == extension_abs or output_abs.startswith(extension_abs + os.sep):
        message = "Extension ZIP output must be outside RevitEstimating.extension."
        if args.json_output:
            print_json({"passed": False, "error": message})
        else:
            print("FAIL: %s" % message)
        return 1

    output_dir = os.path.dirname(output_path)
    if output_dir and not os.path.isdir(output_dir):
        os.makedirs(output_dir)

    files = _extension_files(extension_root)
    required = set([
        "extension.json",
        os.path.join("lib", "revit_estimating", "__init__.py"),
        os.path.join("config", "categories.json"),
    ])
    available = set(relative for relative, _ in files)
    missing = sorted(required - available)
    if missing:
        message = "Extension build is missing required files: %s" % ", ".join(missing)
        if args.json_output:
            print_json({"passed": False, "error": message})
        else:
            print("FAIL: %s" % message)
        return 1

    deployment_manifest = {
        "schema_version": SCHEMA_VERSION,
        "tool": "Revit Estimating Tools",
        "tool_version": __version__,
        "files": {},
    }
    for relative, source in files:
        deployment_manifest["files"][relative.replace(os.sep, "/")] = sha256_file(source)
    deployment_manifest_text = json.dumps(
        deployment_manifest, ensure_ascii=False, sort_keys=True, indent=2
    ) + "\n"

    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for relative, source in files:
            arcname = ("RevitEstimating.extension/" + relative.replace(os.sep, "/"))
            with open(source, "rb") as stream:
                data = stream.read()
            info = zipfile.ZipInfo(arcname, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, data)

        manifest_info = zipfile.ZipInfo("RevitEstimating.extension/deployment_manifest.json", (1980, 1, 1, 0, 0, 0))
        manifest_info.compress_type = zipfile.ZIP_DEFLATED
        manifest_info.external_attr = 0o644 << 16
        archive.writestr(manifest_info, deployment_manifest_text.encode("utf-8"))

    payload = {
        "passed": True,
        "package": output_path,
        "sha256": sha256_file(output_path),
        "file_count": len(files) + 1,
    }
    if args.json_output:
        print_json(payload)
    else:
        print("PASS: extension package created at %s" % output_path)
        print("SHA-256: %s" % payload["sha256"])
        print("Files: %s" % payload["file_count"])
    return 0


def _live_validation_checks():
    return [
        {"id": "PYREVIT_LOADS", "status": "PENDING", "notes": ""},
        {"id": "IRONPYTHON_COMMANDS_LAUNCH", "status": "PENDING", "notes": ""},
        {"id": "MODEL_REMAINS_CLEAN", "status": "PENDING", "notes": ""},
        {"id": "HOST_EXTRACTION", "status": "PENDING", "notes": ""},
        {"id": "LINK_DISCOVERY_AND_TRANSFORMS", "status": "PENDING", "notes": ""},
        {"id": "UNLOADED_LINK_VISIBILITY", "status": "PENDING", "notes": ""},
        {"id": "MEP_PARAMETER_RESOLUTION", "status": "PENDING", "notes": ""},
        {"id": "WALL_FLOOR_AREA_RECONCILIATION", "status": "PENDING", "notes": ""},
        {"id": "FOUNDATION_VOLUME_RECONCILIATION", "status": "PENDING", "notes": ""},
        {"id": "STRUCTURAL_FRAMING_LENGTH_RECONCILIATION", "status": "PENDING", "notes": ""},
        {"id": "SNAPSHOT_PACKAGE_VALIDATES", "status": "PENDING", "notes": ""},
        {"id": "REVISION_COMPARISON_CONTROL_CASE", "status": "PENDING", "notes": ""},
        {"id": "LARGE_MODEL_PERFORMANCE_RECORDED", "status": "PENDING", "notes": ""},
    ]


def _live_validation_payload(extension, commit="", workflow_run="", artifact_id="", zip_sha256=""):
    extension = os.path.abspath(extension)
    deployment_manifest = os.path.join(extension, "deployment_manifest.json")
    extension_manifest = os.path.join(extension, "extension.json")
    categories = os.path.join(extension, "config", "categories.json")
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": "Revit Estimating Tools",
        "tool_version": __version__,
        "status": "LIVE_VALIDATION_INCOMPLETE",
        "deployment": {
            "extension_path": extension,
            "source_commit": commit or "",
            "workflow_run": workflow_run or "",
            "artifact_id": artifact_id or "",
            "deployment_zip_sha256": zip_sha256 or "",
            "extension_manifest_sha256": sha256_file(extension_manifest),
            "deployment_manifest_sha256": sha256_file(deployment_manifest) if os.path.isfile(deployment_manifest) else "",
            "categories_config_sha256": sha256_file(categories),
        },
        "environment": {
            "revit_build": "",
            "pyrevit_version": "",
            "pyrevit_engine": "",
            "windows_version": "",
        },
        "model": {
            "name": "",
            "type": "",
            "element_count": None,
            "linked_model_count": None,
            "notes": "",
        },
        "checks": _live_validation_checks(),
        "observations": [],
        "final": {
            "live_revit_validated": False,
            "production_ready": False,
            "reviewer": "",
            "reviewed_at": "",
        },
    }


def live_validation_template_command(args):
    extension = os.path.abspath(args.extension)
    findings = run_doctor(extension)
    if findings:
        return _report_validation(findings, "standalone extension before live validation", args.json_output)

    payload = _live_validation_payload(
        extension,
        commit=args.commit,
        workflow_run=args.workflow_run,
        artifact_id=args.artifact_id,
        zip_sha256=args.zip_sha256,
    )

    output_path = os.path.abspath(args.output or os.path.join(os.getcwd(), "live_validation_report.json"))
    output_dir = os.path.dirname(output_path)
    if output_dir and not os.path.isdir(output_dir):
        os.makedirs(output_dir)
    with open(output_path, "w") as stream:
        json.dump(payload, stream, indent=2, sort_keys=True)
        stream.write("\n")

    if args.json_output:
        print_json({"passed": True, "report": output_path, "payload": payload})
    else:
        print("PASS: live validation template created at %s" % output_path)
    return 0


def validate_live_report_command(args):
    try:
        with open(args.report, "r") as stream:
            data = json.load(stream)
    except Exception as exc:
        if args.json_output:
            print_json({"passed": False, "error": str(exc)})
        else:
            print("FAIL: %s" % exc)
        return 1

    findings = []
    if data.get("tool") != "Revit Estimating Tools":
        findings.append("Unexpected tool identity.")
    if data.get("tool_version") != __version__:
        findings.append("Report tool_version does not match runtime version.")
    checks = data.get("checks")
    if not isinstance(checks, list) or not checks:
        findings.append("checks must be a non-empty list.")
    else:
        valid = set(("PENDING", "PASS", "FAIL", "NOT_APPLICABLE"))
        for item in checks:
            if not isinstance(item, dict) or item.get("status") not in valid:
                findings.append("Every check must use PENDING/PASS/FAIL/NOT_APPLICABLE.")
                break

    final = data.get("final") or {}
    all_passed = bool(checks) and all(item.get("status") in ("PASS", "NOT_APPLICABLE") for item in checks)
    if final.get("live_revit_validated") and not all_passed:
        findings.append("live_revit_validated cannot be true while checks remain pending/failed.")
    if final.get("production_ready") and not final.get("live_revit_validated"):
        findings.append("production_ready cannot be true before live_revit_validated.")
    if final.get("live_revit_validated"):
        env = data.get("environment") or {}
        required_env = ("revit_build", "pyrevit_version", "pyrevit_engine", "windows_version")
        missing = [name for name in required_env if not str(env.get(name) or "").strip()]
        if missing:
            findings.append("Validated report is missing environment fields: %s" % ", ".join(missing))

        deployment = data.get("deployment") or {}
        required_deployment = (
            "source_commit", "workflow_run", "artifact_id", "deployment_zip_sha256",
            "extension_manifest_sha256", "deployment_manifest_sha256", "categories_config_sha256",
        )
        missing = [name for name in required_deployment if not str(deployment.get(name) or "").strip()]
        if missing:
            findings.append("Validated report is missing deployment evidence: %s" % ", ".join(missing))

        model = data.get("model") or {}
        required_model = ("name", "type")
        missing = [name for name in required_model if not str(model.get(name) or "").strip()]
        if missing:
            findings.append("Validated report is missing model evidence: %s" % ", ".join(missing))

        if not str(final.get("reviewer") or "").strip() or not str(final.get("reviewed_at") or "").strip():
            findings.append("Validated report must record reviewer and reviewed_at.")

        if not args.extension and not args.skip_installed_extension:
            findings.append("Completed live validation must be checked against the installed extension with --extension.")

    if args.extension:
        extension = os.path.abspath(args.extension)
        doctor_findings = run_doctor(extension)
        if doctor_findings:
            findings.append("Installed extension failed standalone doctor: %s" % ", ".join(sorted(set(item.get("code") for item in doctor_findings))))

        deployment = data.get("deployment") or {}
        evidence_paths = {
            "extension_manifest_sha256": os.path.join(extension, "extension.json"),
            "deployment_manifest_sha256": os.path.join(extension, "deployment_manifest.json"),
            "categories_config_sha256": os.path.join(extension, "config", "categories.json"),
        }
        for field, path in evidence_paths.items():
            expected = str(deployment.get(field) or "").strip().lower()
            if not os.path.isfile(path):
                findings.append("Installed extension is missing evidence file for %s." % field)
                continue
            actual = sha256_file(path).lower()
            if not expected or actual != expected:
                findings.append("Installed extension hash mismatch for %s." % field)

    passed = not findings
    if args.json_output:
        print_json({"passed": passed, "findings": findings})
    elif passed:
        print("PASS: live validation report is internally consistent")
    else:
        print("FAIL: live validation report has %s finding(s)" % len(findings))
        for item in findings:
            print("- %s" % item)
    return 0 if passed else 1


def _deterministic_zip_write(archive, name, data):
    info = zipfile.ZipInfo(name.replace("\\", "/"), (1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    archive.writestr(info, data)


def build_live_validation_kit_command(args):
    extension = os.path.abspath(args.extension)
    findings = run_doctor(extension)
    if findings:
        return _report_validation(findings, "standalone extension before live validation", args.json_output)

    deployment_zip = os.path.abspath(args.deployment_zip)
    if not os.path.isfile(deployment_zip):
        message = "Deployment ZIP not found: %s" % deployment_zip
        if args.json_output:
            print_json({"passed": False, "error": message})
        else:
            print("FAIL: %s" % message)
        return 1

    deployment_sha = sha256_file(deployment_zip)
    report = _live_validation_payload(
        extension,
        commit=args.commit,
        workflow_run=args.workflow_run,
        artifact_id=args.artifact_id,
        zip_sha256=deployment_sha,
    )
    report["deployment"]["extension_path"] = ""
    with zipfile.ZipFile(deployment_zip, "r") as deployment_archive:
        required_evidence = {
            "extension_manifest_sha256": "RevitEstimating.extension/extension.json",
            "deployment_manifest_sha256": "RevitEstimating.extension/deployment_manifest.json",
            "categories_config_sha256": "RevitEstimating.extension/config/categories.json",
        }
        for field, member in required_evidence.items():
            try:
                data = deployment_archive.read(member)
            except KeyError:
                message = "Deployment ZIP is missing required live-validation evidence: %s" % member
                if args.json_output:
                    print_json({"passed": False, "error": message})
                else:
                    print("FAIL: %s" % message)
                return 1
            report["deployment"][field] = hashlib.sha256(data).hexdigest()
    report_text = json.dumps(report, indent=2, sort_keys=True) + "\n"

    release_checklist = os.path.join(ROOT, "docs", "RELEASE_CHECKLIST.md")
    testing_doc = os.path.join(ROOT, "docs", "TESTING.md")
    live_test_page = os.path.join(ROOT, "docs", "LIVE_TEST.md")
    readme_text = (
        "# Revit Estimating Tools — Live Validation Kit\n\n"
        "This kit is for the first controlled Autodesk Revit/pyRevit validation.\n\n"
        "Start with docs/LIVE_TEST.md: one page, a small model and the numbers to expect. The steps below are for the full record.\n\n"
        "1. Verify SHA256SUMS.txt.\n"
        "2. Extract RevitEstimating.extension.zip.\n"
        "3. Run standalone doctor against the extracted RevitEstimating.extension folder.\n"
        "4. Install the extension with install.ps1 (or your approved pyRevit extension deployment process).\n"
        "5. Fill live_validation_report.json while completing the live checks.\n"
        "6. Run validate-live-report live_validation_report.json --extension <installed RevitEstimating.extension> before changing LIVE_REVIT_VALIDATED or PRODUCTION_READY.\n\n"
        "Do not create a release tag while live validation is incomplete.\n"
    )

    with open(deployment_zip, "rb") as stream:
        deployment_bytes = stream.read()
    with open(release_checklist, "rb") as stream:
        checklist_bytes = stream.read()
    with open(testing_doc, "rb") as stream:
        testing_bytes = stream.read()
    with open(live_test_page, "rb") as stream:
        live_test_bytes = stream.read()

    checksums = [
        "%s  RevitEstimating.extension.zip" % deployment_sha,
    ]
    kit_files = {
        "README_LIVE_VALIDATION.md": readme_text.encode("utf-8"),
        "RevitEstimating.extension.zip": deployment_bytes,
        "live_validation_report.json": report_text.encode("utf-8"),
        "docs/RELEASE_CHECKLIST.md": checklist_bytes,
        "docs/TESTING.md": testing_bytes,
        "docs/LIVE_TEST.md": live_test_bytes,
    }
    for name in sorted(kit_files):
        if name == "RevitEstimating.extension.zip":
            continue
        digest = hashlib.sha256(kit_files[name]).hexdigest()
        checksums.append("%s  %s" % (digest, name))
    kit_files["SHA256SUMS.txt"] = ("\n".join(checksums) + "\n").encode("utf-8")

    output_path = os.path.abspath(args.output or os.path.join(ROOT, "dist", "RevitEstimating-live-validation-kit.zip"))
    output_dir = os.path.dirname(output_path)
    if output_dir and not os.path.isdir(output_dir):
        os.makedirs(output_dir)
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(kit_files):
            _deterministic_zip_write(archive, name, kit_files[name])

    payload = {
        "passed": True,
        "package": output_path,
        "sha256": sha256_file(output_path),
        "deployment_zip_sha256": deployment_sha,
        "file_count": len(kit_files),
    }
    if args.json_output:
        print_json(payload)
    else:
        print("PASS: live validation kit created at %s" % output_path)
        print("SHA-256: %s" % payload["sha256"])
        print("Deployment ZIP SHA-256: %s" % deployment_sha)
    return 0


def package_command(args):
    try:
        path = create_estimating_package(args.folder, output_path=args.output)
    except Exception as exc:
        if args.json_output:
            print_json({"passed": False, "error": str(exc)})
        else:
            print("FAIL: %s" % exc)
        return 1
    if args.json_output:
        print_json({"passed": True, "package": os.path.abspath(path)})
    else:
        print("PASS: estimating package created at %s" % os.path.abspath(path))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description="Offline tools for Revit estimating snapshots.")
    commands = parser.add_subparsers(dest="command")

    doctor = commands.add_parser("doctor", help="Check repository/extension structure without Revit.")
    doctor.add_argument("repository", nargs="?", default=ROOT, help="Repository root or standalone RevitEstimating.extension folder.")
    doctor.add_argument("--json", action="store_true", dest="json_output")
    doctor.set_defaults(handler=doctor_command)

    validate = commands.add_parser("validate", help="Validate an exported snapshot package.")
    validate.add_argument("folder")
    validate.add_argument("--json", action="store_true", dest="json_output")
    validate.set_defaults(handler=validate_command)

    validate_comparison = commands.add_parser("validate-comparison", help="Validate a revision comparison package.")
    validate_comparison.add_argument("folder")
    validate_comparison.add_argument("--skip-input-files", action="store_true", help="Verify generated comparison evidence but do not require original input snapshots to remain at their recorded paths.")
    validate_comparison.add_argument("--json", action="store_true", dest="json_output")
    validate_comparison.set_defaults(handler=validate_comparison_command)

    compare = commands.add_parser("compare", help="Compare two raw_snapshot.json files.")
    compare.add_argument("baseline")
    compare.add_argument("current")
    compare.add_argument("--output")
    compare.add_argument("--allow-standalone", action="store_true", help="Allow raw snapshot JSON files that are not part of an intact exported snapshot package. Intended for fixtures/development only.")
    compare.add_argument("--json", action="store_true", dest="json_output")
    compare.set_defaults(handler=compare_command)

    build_extension = commands.add_parser("build-extension", help="Build a deterministic self-contained RevitEstimating.extension ZIP.")
    build_extension.add_argument("--output", help="Output ZIP path. Defaults to dist/RevitEstimating.extension.zip.")
    build_extension.add_argument("--json", action="store_true", dest="json_output")
    build_extension.set_defaults(handler=build_extension_command)

    benchmark = commands.add_parser("benchmark", help="Run a synthetic offline revision-comparison benchmark.")
    benchmark.add_argument("--elements", type=int, default=20000, help="Elements per synthetic snapshot.")
    benchmark.add_argument("--replacements", type=int, default=600, help="Elements recreated with new identities.")
    benchmark.add_argument("--max-seconds", type=float, default=None, help="Return failure if runtime exceeds this limit.")
    benchmark.add_argument("--json", action="store_true", dest="json_output")
    benchmark.set_defaults(handler=benchmark_command)

    live_template = commands.add_parser("live-validation-template", help="Create a prefilled report for the first live Revit validation.")
    live_template.add_argument("--extension", default=os.path.join(ROOT, "RevitEstimating.extension"))
    live_template.add_argument("--output")
    live_template.add_argument("--commit")
    live_template.add_argument("--workflow-run")
    live_template.add_argument("--artifact-id")
    live_template.add_argument("--zip-sha256")
    live_template.add_argument("--json", action="store_true", dest="json_output")
    live_template.set_defaults(handler=live_validation_template_command)

    live_validate = commands.add_parser("validate-live-report", help="Validate live Revit validation report consistency.")
    live_validate.add_argument("report")
    live_validate.add_argument("--extension", help="Verify completed report evidence against this installed/extracted standalone extension.")
    live_validate.add_argument("--skip-installed-extension", action="store_true", help="Allow archival structure-only validation of a completed report without the installed extension. Do not use for release approval.")
    live_validate.add_argument("--json", action="store_true", dest="json_output")
    live_validate.set_defaults(handler=validate_live_report_command)

    live_kit = commands.add_parser("build-live-kit", help="Build a deterministic live Revit validation handoff kit.")
    live_kit.add_argument("--extension", default=os.path.join(ROOT, "RevitEstimating.extension"))
    live_kit.add_argument("--deployment-zip", required=True)
    live_kit.add_argument("--output")
    live_kit.add_argument("--commit")
    live_kit.add_argument("--workflow-run")
    live_kit.add_argument("--artifact-id")
    live_kit.add_argument("--json", action="store_true", dest="json_output")
    live_kit.set_defaults(handler=build_live_validation_kit_command)

    package = commands.add_parser("package", help="Create a ZIP from a valid snapshot package.")
    package.add_argument("folder")
    package.add_argument("--output")
    package.add_argument("--json", action="store_true", dest="json_output")
    package.set_defaults(handler=package_command)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = getattr(args, "handler", None)
    if handler is None:
        parser.print_help()
        return 2
    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
