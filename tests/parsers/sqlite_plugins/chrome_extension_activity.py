#!/usr/bin/env python3
"""Tests for the Google Chrome extension activity database plugin."""

import unittest

from plaso.parsers.sqlite_plugins import chrome_extension_activity

from tests.parsers.sqlite_plugins import test_lib


class ChromeExtensionActivityPluginTest(test_lib.SQLitePluginTestCase):
    """Tests for the Google Chrome extension activity database plugin."""

    # pylint: disable=protected-access

    def testProcess(self):
        """Tests the Process function on a Chrome extension activity database."""
        plugin = chrome_extension_activity.ChromeExtensionActivityPlugin()
        storage_writer = self._ParseDatabaseFileWithPlugin(
            ["chrome", "Extension Activity"], plugin
        )
        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 56)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "action_type": 0,
            "activity_id": 1,
            "api_name": "alarms.create",
            "data_type": "chrome:extension_activity:activity_log",
            "extension_id": "knipolnnllmklapflnccelgolnpehhpl",
            "recorded_time": "2014-11-25T21:12:03.189013+00:00",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testGetDateTimeRowValueWithUnsupportedValues(self):
        """Tests the _GetDateTimeRowValue function with unsupported values."""
        plugin = chrome_extension_activity.ChromeExtensionActivityPlugin()

        self._AssertDateTimeRowValue(
            plugin._GetDateTimeRowValue,
            (None, "", True, 1.5),
            "1601-01-01T00:10:00.000000+00:00",
        )


if __name__ == "__main__":
    unittest.main()
