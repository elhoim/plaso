#!/usr/bin/env python3
"""Tests for the Yara analyzer."""

import unittest

from plaso.containers import analyzer_result
from plaso.analyzers import yara_analyzer

from tests import test_lib as shared_test_lib


class YaraAnalyzerTest(shared_test_lib.BaseTestCase):
    """Test the Yara analyzer."""

    # pylint: disable=protected-access

    def _ReadTestRuleFile(self):
        """Reads the test Yara rules file.

        Returns:
          str: contents of the test Yara rules file.

        Raises:
          SkipTest: if the path inside the test data directory does not exist and
              the test should be skipped.
        """
        yara_rules_path = self._GetTestFilePath(["rules.yara"])
        self._SkipIfPathNotExists(yara_rules_path)

        with open(yara_rules_path, "r", encoding="utf-8") as file_object:
            return file_object.read()

    def testFileRuleParse(self):
        """Tests that the Yara analyzer can read rules."""
        test_yara_rules = self._ReadTestRuleFile()

        analyzer = yara_analyzer.YaraAnalyzer()
        analyzer.SetRules(test_yara_rules)

        self.assertIsNotNone(analyzer._rules)

    def testCompileRules(self):
        """Tests the CompileRules function."""
        # Test a rule that uses an external variable.
        rules = yara_analyzer.YaraAnalyzer.CompileRules(
            'rule Test { condition: filename == "test_pe.exe" }'
        )
        self.assertIsNotNone(rules)

        # Test a rule that has the same name as an external variable.
        rules = yara_analyzer.YaraAnalyzer.CompileRules(
            "rule filename { condition: true }"
        )
        self.assertIsNotNone(rules)

        with self.assertRaises(yara_analyzer.YaraError):
            yara_analyzer.YaraAnalyzer.CompileRules(
                'rule Test { condition: bogus == "test_pe.exe" }'
            )

    def testMatchFile(self):
        """Tests that the Yara analyzer correctly matches a file."""
        test_yara_rules = self._ReadTestRuleFile()

        test_file_path = self._GetTestFilePath(["test_pe.exe"])
        self._SkipIfPathNotExists(test_file_path)

        analyzer = yara_analyzer.YaraAnalyzer()
        analyzer.SetRules(test_yara_rules)

        with open(test_file_path, "rb") as file_object:
            test_data = file_object.read()

        analyzer.Analyze(test_data)

        results = analyzer.GetResults()
        self.assertIsInstance(results, list)

        first_result = results[0]
        self.assertIsInstance(first_result, analyzer_result.AnalyzerResult)
        self.assertEqual(first_result.attribute_name, "yara_match")
        self.assertEqual(first_result.analyzer_name, "yara")
        self.assertEqual(first_result.attribute_value, ["PEfileBasic", "PEfile"])

    def testMatchFilename(self):
        """Tests that the Yara analyzer correctly matches a filename."""
        analyzer = yara_analyzer.YaraAnalyzer()
        analyzer.SetRules(
            'rule Name { condition: filename == "test.exe" } '
            'rule Content { strings: $mz = "MZ" condition: $mz at 0 }'
        )

        analyzer.SetFilename("test.exe")
        analyzer.Analyze(b"MZ")
        results = analyzer.GetResults()
        self.assertEqual(results[0].attribute_value, ["Name", "Content"])

        # Test that the filename is reset.
        analyzer.Reset()
        analyzer.Analyze(b"MZ")
        results = analyzer.GetResults()
        self.assertEqual(results[0].attribute_value, ["Content"])

        # Test a filename that cannot be encoded as UTF-8.
        analyzer.Reset()
        analyzer.SetFilename("test\udc80.exe")
        analyzer.Analyze(b"MZ")
        results = analyzer.GetResults()
        self.assertEqual(results[0].attribute_value, ["Content"])


if __name__ == "__main__":
    unittest.main()
