# -*- coding: utf-8 -*-
"""Run the tests that do not need Python 3 on the IronPython 2.7 engine.

    ipy.exe tests/run_ironpython.py
    ipy.exe tests/run_ironpython.py --record-package    (after a change of the package format)

Left out on purpose: the repository, installer, release and CLI contract tests.
They start other processes or parse sources with Python 3 syntax trees, and they
test tools that never run inside pyRevit.
"""
from __future__ import absolute_import, print_function

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

MODULES = (
    "tests.test_core",
    "tests.test_config",
    "tests.test_comparison_export",
    "tests.test_revit_parameters",
    "tests.test_quantity_separation",
    "tests.test_revit_extraction",
    "tests.test_revit_quantities",
)


def main():
    print("Engine: %s" % sys.version.replace("\n", " "))
    if sys.platform != "cli" or sys.version_info[:2] != (2, 7):  # sys.version of 2.7.12 does not say IronPython
        print("This check is only meaningful on IronPython 2.7.")
        return 2
    if "--record-package" in sys.argv:
        from tests.test_core import record_ironpython_package
        record_ironpython_package()
        return 0
    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(name) for name in MODULES)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() and result.testsRun else 1


if __name__ == "__main__":
    sys.exit(main())
