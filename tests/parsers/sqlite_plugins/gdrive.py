#!/usr/bin/env python3
"""Tests for the Google Drive database plugin."""

import unittest

from plaso.parsers import sqlite
from plaso.parsers.sqlite_plugins import gdrive

from tests.parsers.sqlite_plugins import test_lib


class GoogleDrivePluginTest(test_lib.SQLitePluginTestCase):
    """Tests for the Google Drive database plugin."""

    # pylint: disable=protected-access

    def testProcess(self):
        """Tests the Process function on a Google Drive database file."""
        plugin = gdrive.GoogleDrivePlugin()
        storage_writer = self._ParseDatabaseFileWithPlugin(
            ["sqlite", "snapshot.db"], plugin
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 20)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        # Test a snapshot local entry.
        expected_event_values = {
            "data_type": "gdrive:snapshot:local_entry",
            "modification_time": "2014-01-28T00:11:25+00:00",
            "path": (
                "%local_sync_root%/Top Secret/Enn meiri "
                "leyndarmál/Sýnileiki - Örverpi.gdoc"
            ),
            "size": 184,
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 15)
        self.CheckEventData(event_data, expected_event_values)

        # Test a snapshot cloud entry.
        expected_event_values = {
            "data_type": "gdrive:snapshot:cloud_entry",
            "creation_time": "2014-01-28T00:12:26+00:00",
            "document_type": 6,
            "modification_time": "2014-01-28T00:12:27+00:00",
            "path": "/Almenningur/Saklausa hliðin",
            "size": 0,
            "url": (
                "https://docs.google.com/document/d/1ypXwXhQWliiMSQN9S5M0K6Wh39XF4U"
                "z4GmY-njMf-Z0/edit?usp=docslist_api"
            ),
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 8)
        self.CheckEventData(event_data, expected_event_values)

    def testGetPathCycleGuard(self):
        """Tests that GetLocalPath and GetCloudPath terminate on cycles."""
        plugin = gdrive.GoogleDrivePlugin()
        cache = gdrive.sqlite.SQLiteCache()
        cache.SetResults("local_path", {1: (2, "a"), 2: (1, "b")})
        cache.SetResults("cloud_path", {"id1": ("a", "id2"), "id2": ("b", "id1")})

        local_path = plugin.GetLocalPath(1, cache, None)
        self.assertEqual(local_path, "%local_sync_root%/b/a")

        cloud_path = plugin.GetCloudPath("id1", cache, None)
        self.assertEqual(cloud_path, "/b/a/")

    def testGetDateTimeRowValueWithUnsupportedValues(self):
        """Tests the _GetDateTimeRowValue function with unsupported values."""
        plugin = gdrive.GoogleDrivePlugin()

        self._AssertDateTimeRowValue(
            plugin._GetDateTimeRowValue,
            (None, "", True, 1.5),
            "1989-01-05T10:40:00+00:00",
        )

    def testGetPathsWithUnsupportedValues(self):
        """Tests the GetLocalPath and GetCloudPath functions."""
        plugin = gdrive.GoogleDrivePlugin()
        cache = sqlite.SQLiteCache()
        database = test_lib.TestSQLiteDatabase(
            rows=[
                test_lib.TestSQLiteRow(
                    {
                        "child_inode_number": 2,
                        "parent_inode_number": None,
                        "filename": 5,
                        "resource_id": "file:2",
                        "parent": None,
                    }
                )
            ]
        )

        self.assertEqual(plugin.GetLocalPath(1, cache, database), "%local_sync_root%/")
        self.assertEqual(plugin.GetLocalPath(2, cache, database), "%local_sync_root%/")
        self.assertEqual(plugin.GetCloudPath("file:2", cache, database), "/")

    def testParseCloudEntryRowWithoutFilename(self):
        """Tests the ParseCloudEntryRow function without a filename."""
        plugin = gdrive.GoogleDrivePlugin()
        values = dict.fromkeys(
            [
                "created",
                "doc_type",
                "modified",
                "parent_resource_id",
                "resource_id",
                "shared",
                "size",
                "url",
            ]
        )
        values["filename"] = None
        values["parent_resource_id"] = "folder:root"

        storage_writer = self._ParseRow(
            plugin.ParseCloudEntryRow,
            values,
            cache=sqlite.SQLiteCache(),
            database=test_lib.TestSQLiteDatabase(),
        )

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.assertEqual(event_data.path, "/")


if __name__ == "__main__":
    unittest.main()
