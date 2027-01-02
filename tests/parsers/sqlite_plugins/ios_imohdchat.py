#!/usr/bin/env python3
"""Tests for the IMO HD Chat message database plugin."""

import unittest

from plaso.parsers.sqlite_plugins import ios_imohdchat

from tests.parsers.sqlite_plugins import test_lib


class IMOHDChatMessagePluginTest(test_lib.SQLitePluginTestCase):
    """Tests for the IMO HD Chat message database plugin."""

    # pylint: disable=protected-access

    def testProcess(self):
        """Tests the Process function."""
        plugin = ios_imohdchat.IMOHDChatMessagePlugin()
        storage_writer = self._ParseDatabaseFileWithPlugin(
            ["ios", "IMODb2.sqlite"], plugin
        )
        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 16)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "alias": "This Is DFIR Two",
            "data_type": "ios:imohdchat:message",
            "recorded_time": "2023-04-26T18:11:40.927000000+00:00",
            "status": 0,
            "text": "Are you on imo?",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testGetDateTimeRowValueWithUnsupportedValues(self):
        """Tests the _GetDateTimeRowValue function with unsupported values."""
        plugin = ios_imohdchat.IMOHDChatMessagePlugin()

        self._AssertDateTimeRowValue(
            plugin._GetDateTimeRowValue,
            (None, "", True, 1.5),
            "1970-01-01T00:00:00.600000000+00:00",
        )


if __name__ == "__main__":
    unittest.main()
