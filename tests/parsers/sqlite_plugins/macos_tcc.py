#!/usr/bin/env python3
"""Tests for the MacOS TCC plugin."""

import unittest

from plaso.parsers.sqlite_plugins import macos_tcc

from tests.parsers.sqlite_plugins import test_lib


class MacOSTCCPluginTest(test_lib.SQLitePluginTestCase):
    """Tests for the MacOS TCC plugin."""

    # pylint: disable=protected-access

    def testProcess(self):
        """Tests the Process function on a MacOS TCC file."""
        plugin = macos_tcc.MacOSTCCPlugin()
        storage_writer = self._ParseDatabaseFileWithPlugin(
            ["macos", "TCC-test.db"], plugin
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 21)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "allowed": 1,
            "client": "com.apple.weather",
            "data_type": "macos:tcc_entry",
            "modification_time": "2020-05-29T12:09:51+00:00",
            "prompt_count": 1,
            "service": "kTCCServiceUbiquity",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testGetDateTimeRowValueWithUnsupportedValues(self):
        """Tests the _GetDateTimeRowValue function with unsupported values."""
        plugin = macos_tcc.MacOSTCCPlugin()

        self._AssertDateTimeRowValue(
            plugin._GetDateTimeRowValue,
            (None, "", True, 1.5),
            "1989-01-05T10:40:00+00:00",
        )


if __name__ == "__main__":
    unittest.main()
