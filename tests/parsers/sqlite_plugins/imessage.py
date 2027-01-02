#!/usr/bin/env python3
"""Tests for the iMessage plugin."""

import unittest

from plaso.parsers import sqlite
from plaso.parsers.sqlite_plugins import imessage

from tests.parsers.sqlite_plugins import test_lib


class IMessageTest(test_lib.SQLitePluginTestCase):
    """Tests for the iMessage database plugin."""

    # pylint: disable=protected-access

    def testProcess(self):
        """Test the Process function on a iMessage chat.db file."""
        plugin = imessage.IMessagePlugin()
        storage_writer = self._ParseDatabaseFileWithPlugin(
            ["sqlite", "imessage_chat.db"], plugin
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 10)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "creation_time": "2015-11-30T10:48:40.000000+00:00",
            "data_type": "imessage:event:chat",
            "imessage_id": "xxxxxx2015@icloud.com",
            "message_type": 0,
            "read_receipt": 1,
            "service": "iMessage",
            "text": "Did you try to send me a message?",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 7)
        self.CheckEventData(event_data, expected_event_values)

    def testGetDateTimeRowValueWithUnsupportedValues(self):
        """Tests the _GetDateTimeRowValue function with unsupported values."""
        plugin = imessage.IMessagePlugin()

        self._AssertDateTimeRowValue(
            plugin._GetDateTimeRowValue,
            (None, "", True),
            "2020-01-06T10:40:00.000000+00:00",
        )

    def testGetClientVersion(self):
        """Tests the _GetClientVersion function."""
        plugin = imessage.IMessagePlugin()

        for value, expected_client_version in (
            (None, None),
            ("14006", 14006),
            ("bogus", None),
        ):
            rows = []
            if value:
                rows = [
                    test_lib.TestSQLiteRow({"key": "_ClientVersion", "value": value})
                ]

            database = test_lib.TestSQLiteDatabase(rows=rows)
            client_version = plugin._GetClientVersion(sqlite.SQLiteCache(), database)

            self.assertEqual(client_version, expected_client_version)

    def testGetDateTimeRowValueInNanoseconds(self):
        """Tests the _GetDateTimeRowValue function with nanoseconds."""
        plugin = imessage.IMessagePlugin()
        row = test_lib.TestSQLiteRow({"date": 600000000000000000})

        date_time = plugin._GetDateTimeRowValue(1, row, "date")

        self.assertEqual(
            date_time.CopyToDateTimeStringISO8601(),
            "2020-01-06T10:40:00.000000+00:00",
        )


if __name__ == "__main__":
    unittest.main()
