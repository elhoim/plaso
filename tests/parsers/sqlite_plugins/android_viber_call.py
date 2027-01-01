#!/usr/bin/env python3
"""Tests for the Android Viber call history plugin."""

import unittest

from plaso.parsers.sqlite_plugins import android_viber_call

from tests.parsers.sqlite_plugins import test_lib


class AndroidViberCallSQLitePluginTest(test_lib.SQLitePluginTestCase):
    """Tests for the Android Viber Call History database plugin."""

    # pylint: disable=protected-access

    def testProcess(self):
        """Test the Process function on an Android viber_data file."""
        plugin = android_viber_call.AndroidViberCallPlugin()
        storage_writer = self._ParseDatabaseFileWithPlugin(
            ["android", "viber_data"], plugin
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 4)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "call_type": 2,
            "data_type": "android:viber:call",
            "duration": 105,
            "end_time": "2022-11-25T20:44:53.267+00:00",
            "phone_number": "+19198887386",
            "start_time": "2022-11-25T20:43:08.267+00:00",
            "viber_call_type": 4,
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 3)
        self.CheckEventData(event_data, expected_event_values)

    def testGetEndTimeValueWithUnsupportedValues(self):
        """Tests the _GetEndTimeValue function with unsupported values."""
        plugin = android_viber_call.AndroidViberCallPlugin()

        for date, duration in ((None, 1), (True, 1), (0, 1), (1000, None)):
            row = test_lib.TestSQLiteRow({"date": date, "duration": duration})

            self.assertIsNone(plugin._GetEndTimeValue(1, row))

        row = test_lib.TestSQLiteRow({"date": 1000, "duration": 2})
        date_time = plugin._GetEndTimeValue(1, row)
        self.assertEqual(date_time.timestamp, 3000)


if __name__ == "__main__":
    unittest.main()
