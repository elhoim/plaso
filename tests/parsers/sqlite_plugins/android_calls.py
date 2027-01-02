#!/usr/bin/env python3
"""Tests for the Android Call History database plugin."""

import unittest

from plaso.parsers.sqlite_plugins import android_calls

from tests.parsers.sqlite_plugins import test_lib


class AndroidCallSQLitePluginTest(test_lib.SQLitePluginTestCase):
    """Tests for the Android Call History database plugin."""

    # pylint: disable=protected-access

    def testProcess(self):
        """Test the Process function on an Android contacts2.db file."""
        plugin = android_calls.AndroidCallPlugin()
        storage_writer = self._ParseDatabaseFileWithPlugin(
            ["android", "contacts2.db"], plugin
        )
        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 3)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "call_type": 3,
            "data_type": "android:event:call",
            "duration": 0,
            "end_time": "2013-11-06T21:17:16.690+00:00",
            "number": "5404561685",
            "start_time": "2013-11-06T21:17:16.690+00:00",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testGetEndTimeValueWithUnsupportedValues(self):
        """Tests the _GetEndTimeValue function with unsupported values."""
        plugin = android_calls.AndroidCallPlugin()

        for date, duration in ((None, 1), (True, 1), (0, 1), (1000, None)):
            row = test_lib.TestSQLiteRow({"date": date, "duration": duration})

            self.assertIsNone(plugin._GetEndTimeValue(1, row))

        row = test_lib.TestSQLiteRow({"date": 1000, "duration": 2})
        date_time = plugin._GetEndTimeValue(1, row)
        self.assertEqual(date_time.timestamp, 3000)


if __name__ == "__main__":
    unittest.main()
