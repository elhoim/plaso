#!/usr/bin/env python3
"""Tests for the Android AirGuard AirTag Tracker plugin."""

import unittest

from plaso.parsers.sqlite_plugins import android_airtag

from tests.parsers.sqlite_plugins import test_lib


class AirTagPluginTest(test_lib.SQLitePluginTestCase):
    """Tests for the Android AirGuard AirTag Tracker database plugin."""

    # pylint: disable=protected-access

    def testProcess(self):
        """Test the Process function on an Android attd_db file."""
        plugin = android_airtag.AirTagPlugin()
        storage_writer = self._ParseDatabaseFileWithPlugin(
            ["android", "attd_db"], plugin
        )
        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 868)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "android:airtag:event",
            "device_address": "F2:21:EF:BF:DE:58",
            "device_name": None,
            "first_discovery_time": "2022-08-16T18:26:18.159+00:00",
            "last_seen_time": "2022-08-16T18:26:18.159+00:00",
            "latitude": -97.7381371,
            "longitude": 30.2654229,
            "rssi": -97,
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testGetDateTimeRowValueWithUnsupportedValues(self):
        """Tests the _GetDateTimeRowValue function with unsupported values."""
        plugin = android_airtag.AirTagPlugin()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        row = test_lib.TestSQLiteRow({"date": None})
        result = plugin._GetDateTimeRowValue(parser_mediator, 1, row, "date")
        self.assertEqual(result, (None, False))

        row = test_lib.TestSQLiteRow({"date": "yesterday"})
        result = plugin._GetDateTimeRowValue(parser_mediator, 1, row, "date")
        self.assertEqual(result, (None, True))

        warning = storage_writer.GetAttributeContainerByIndex("extraction_warning", 0)
        self.assertTrue(
            warning.message.startswith(
                "Unable to parse date date and time string: yesterday with error:"
            )
        )


if __name__ == "__main__":
    unittest.main()
