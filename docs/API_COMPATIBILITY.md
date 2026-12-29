# API Compatibility Notes

This document records compatibility assumptions that should be re-checked when changing Revit or pyRevit targets.

## Current pilot target

- pyRevit: 7.x (pilot reference: 7.2.0, tag `v7.2.0.26357+1709`). The assumptions below were read in that source on 2026-12-24. Reading source does not prove that the tab loads: that is a live-validation item.
- Revit API declared minimum: Revit 2021+. Compatibility-critical BuiltInParameter identifiers were cross-checked against the Revit 2021.1 enumeration as well as the 2026 reference; actual Revit 2021 runtime behavior remains a live-validation item.
- V0.1 UI scripts: default pyRevit IronPython engine, which is IronPython 2.7.12 in pyRevit 7.2.0 (`pyRevitfile`, `[engines.DEFAULT]`)

## pyRevit extension-local library path

The deployable `RevitEstimating.extension` contains its runtime under `lib/revit_estimating`. pyRevit treats a component-local `lib/` directory as a module path inherited by child commands. In 7.2.0 both loaders do this: `pyrevitlib/pyrevit/extensions/genericcomps.py` (`_update_from_directory`, `add_module_path`, `add_component`) and `dev/pyRevitLoader/pyRevitExtensionParser/ParsedExtension.cs` (`CollectLibraryPaths`). So V0.1 button scripts deliberately do not inject repository-relative paths into `sys.path`. Offline tools add that same extension-local `lib` explicitly because they execute outside pyRevit.

The offline doctor and extension contract tests reject legacy repository-level runtime/config duplicates and button-level path injection. Re-check this assumption if pyRevit's extension loader changes.

## Why the UI scripts stay on the default Python engine

The commands use `pyrevit.forms.pick_file` and `pyrevit.forms.pick_folder`. In pyRevit 7.2.0 both helpers are part of the API shared by the two engines (`pyrevitlib/pyrevit/forms/_common.py`, implemented in `forms/native.py`), so they are no longer limited to IronPython. In 6.5.5 the CPython layer rejected them.

The scripts still stay on IronPython: it remains the pyRevit default, and nothing in this extension has been tested on the pyRevit CPython engine. Do not add a `#! python3` shebang to the four V0.1 button scripts before that is tested.

The extension contract tests intentionally reject a Python 3 shebang on these commands. CI also runs a static IronPython-compatibility proxy across runtime Python sources to reject obvious Python-3-only syntax and selected standard-library/runtime APIs. This is a regression guard, not a substitute for executing the extension under pyRevit IronPython.

## Revit 2021.1 / 2026 BuiltInParameter checks

The adapter parameter set is maintained against current Revit references. Compatibility-critical MEP identifiers including `RBS_PIPE_MATERIAL_PARAM`, `RBS_CTC_SERVICE_TYPE`, `RBS_CABLETRAYCONDUIT_SYSTEM_TYPE`, `RBS_CABLETRAYCONDUITRUN_LENGTH_PARAM`, and `RBS_DUCT_SIZE_FORMATTED_PARAM` were also confirmed in the Revit 2021.1 BuiltInParameter enumeration.

### Names checked against the API packages for 2021 to 2027

On 2026-12-24 every parameter name listed in `tests/revit_stand_in.py` and every category in `config/categories.json` was searched in the reference assemblies `Nice3point.Revit.Api.RevitAPI` 2021.1.100, 2022.1.80, 2023.1.90, 2024.3.60, 2025.0.2, 2025.4.60, 2026.0.4, 2026.4.10 and 2027.4.0. All names exist in all of them, with one exception: the Assembly Code is `UNIFORMAT_CODE` up to 2025.4.60 and `ASSEMBLY_CODE` from 2026.0.4 on. The adapter asks for both.

This check was done once by hand. The tests only make sure that the adapter asks for no name outside that list. A name that exists says nothing about the value Revit returns.

The following parameters are used by the adapter:

### Project metadata

- `PROJECT_NAME`
- `PROJECT_NUMBER`

### Phases

- `PHASE_CREATED`
- `PHASE_DEMOLISHED`

### Identity/context and level fallbacks

- `LEVEL_PARAM`
- `FAMILY_LEVEL_PARAM`
- `INSTANCE_REFERENCE_LEVEL_PARAM`
- `INSTANCE_SCHEDULE_ONLY_LEVEL_PARAM`
- `SCHEDULE_LEVEL_PARAM`
- `SCHEDULE_BASE_LEVEL_PARAM`
- `RBS_START_LEVEL_PARAM`

### Generic quantity parameters

- `CURVE_ELEM_LENGTH`
- `INSTANCE_LENGTH_PARAM`
- `HOST_AREA_COMPUTED`
- `HOST_VOLUME_COMPUTED`

### Pipe / duct / conduit / cable tray

- `RBS_PIPE_DIAMETER_PARAM`
- `RBS_CONDUIT_DIAMETER_PARAM`
- `RBS_CURVE_DIAMETER_PARAM`
- `RBS_CURVE_WIDTH_PARAM`
- `RBS_CURVE_HEIGHT_PARAM`
- `RBS_CABLETRAY_WIDTH_PARAM`
- `RBS_CABLETRAY_HEIGHT_PARAM`
- `RBS_CALCULATED_SIZE`
- `RBS_DUCT_SIZE_FORMATTED_PARAM`
- `RBS_SYSTEM_NAME_PARAM`
- `RBS_PIPING_SYSTEM_TYPE_PARAM`
- `RBS_DUCT_SYSTEM_TYPE_PARAM`
- `RBS_CABLETRAYCONDUIT_SYSTEM_TYPE`
- `RBS_SYSTEM_CLASSIFICATION_PARAM`
- `RBS_CTC_SERVICE_TYPE`
- `RBS_PIPE_VOLUME_PARAM`
- `RBS_PIPE_MATERIAL_PARAM`

### Material and common estimating metadata

- `STRUCTURAL_MATERIAL_PARAM`
- `MATERIAL_ID_PARAM`
- `ALL_MODEL_MARK`
- `ALL_MODEL_DESCRIPTION`
- `ALL_MODEL_INSTANCE_COMMENTS`
- `ALL_MODEL_TYPE_COMMENTS`
- `ALL_MODEL_MODEL`
- `UNIFORMAT_CODE` (up to Revit 2025) and `ASSEMBLY_CODE` (the same parameter since Revit 2026)
- `KEYNOTE_PARAM`

## Important limitations

Presence in the API enumeration does not guarantee that a parameter exists or has a value on every element/category. The adapter therefore treats these as ordered fallbacks and then tries selected display-name lookups. Missing values remain missing and are handled by model-audit rules; they must not be invented.

Display-name fallbacks are currently English (`Material`, `Level`, `Reference Level`, `System Type`, and similar). Built-in parameters are preferred, but non-English Revit/model environments remain a live-validation requirement.

The adapter exposes one primary `material` value for grouping, and the volume of each material for elements measured by area or volume. See `docs/DATA_CONTRACT.md` for how layers enter the totals.

### What the API documentation says about quantities

Read on 2026-12-26 in the documentation files of `Nice3point.Revit.Api.RevitAPI` 2021.1.100 and 2026.4.10. Reading them does not prove what a model returns.

- `CableTrayConduitRunBase.Length` is "the length of the whole (cable tray or conduit) run". `RBS_CABLETRAYCONDUITRUN_LENGTH_PARAM` is therefore not used for one conduit or tray.
- `Element.LookupParameter` returns any one of several parameters with the same name, and user parameters can have the name of a built-in one. The adapter reads all of them with `GetParameters` and takes Revit's own first (negative `Parameter.Id`).
- `Definition.GetDataType` (2022 and later) or `Definition.GetSpecTypeId` (2021) says what a parameter measures.
- `Element.GetMaterialIds(false)` and `GetMaterialVolume` give the materials of the layers and geometry without paint.
- `DesignOption.IsPrimary` marks the primary option. The option set is read through `OPTION_SET_ID`; that this parameter has a value on the option is assumed.
- Whether the collector of the host also lists links inside links is not documented. The adapter works in both cases: it reads what is listed and reports the rest.
- Stacked walls are a category of their own (`OST_StackedWalls`), so `OST_Walls` should hold only their parts and count them once. This rests on forum reports and Autodesk's help on wall schedules, not on the API documentation.

## References used for the compatibility review

- Autodesk Revit API / RevitAPIDocs 2021.1 and 2026 BuiltInParameter enumerations
- pyRevit extension metadata and IronPython/CPython forms implementations

Re-check these assumptions when upgrading pyRevit or changing the supported Revit range.
