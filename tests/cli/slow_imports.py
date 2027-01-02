#!/usr/bin/env python3
"""Tests that the tools do not import slow modules at start-up."""

import subprocess
import sys
import unittest


class SlowImportsTest(unittest.TestCase):
    """Tests that the tools do not import slow modules at start-up."""

    # Python modules that are slow to import and that most runs do not use.
    _SLOW_MODULES = frozenset(["opensearchpy", "redis", "requests", "xlsxwriter"])

    def _CheckImports(self, tool_module, slow_modules):
        """Checks that importing a tool does not import slow modules.

        Args:
          tool_module (str): name of the Python module of the tool.
          slow_modules (set[str]): names of the slow Python modules.
        """
        # Use a separate process since other tests can import the slow modules.
        script = f"import sys; import {tool_module:s}; print(*sys.modules)"
        output = subprocess.check_output([sys.executable, "-c", script], text=True)

        imported_modules = sorted(slow_modules.intersection(output.split()))
        if imported_modules:
            module_names = ", ".join(imported_modules)
            self.fail(
                f"{tool_module:s} imports: {module_names:s} at start-up, import these "
                f"in the method that uses them instead."
            )

    def testImageExportTool(self):
        """Tests the imports of image_export."""
        # Note that image_export does not use the parsers.
        slow_modules = self._SLOW_MODULES.union(["plaso.parsers"])
        self._CheckImports("plaso.cli.image_export_tool", slow_modules)

    def testLog2TimelineTool(self):
        """Tests the imports of log2timeline."""
        self._CheckImports("plaso.cli.log2timeline_tool", self._SLOW_MODULES)

    def testPinfoTool(self):
        """Tests the imports of pinfo."""
        slow_modules = self._SLOW_MODULES.union(["plaso.parsers"])
        self._CheckImports("plaso.cli.pinfo_tool", slow_modules)

    def testPsortTool(self):
        """Tests the imports of psort."""
        slow_modules = self._SLOW_MODULES.union(["plaso.parsers"])
        self._CheckImports("plaso.cli.psort_tool", slow_modules)

    def testPstealTool(self):
        """Tests the imports of psteal."""
        self._CheckImports("plaso.cli.psteal_tool", self._SLOW_MODULES)


if __name__ == "__main__":
    unittest.main()
