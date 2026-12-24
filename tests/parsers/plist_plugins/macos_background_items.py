#!/usr/bin/env python3
"""Tests for the Mac OS background items plist plugin."""

import plistlib
import unittest

from plaso.parsers.plist_plugins import macos_background_items

from tests.parsers.plist_plugins import test_lib


class MacOSBackgroundItemsPlistPluginTest(test_lib.PlistPluginTestCase):
    """Tests for the Mac OS background items plist parser plugin."""

    def testProcessWithBackgroundItemsBtm(self):
        """Tests the Process function with a backgrounditems.btm file."""
        plist_name = "backgrounditems.btm"

        plugin = macos_background_items.MacOSBackgroundItemsPlistPlugin()
        storage_writer = self._ParsePlistFileWithPlugin(
            plugin, [plist_name], plist_name
        )
        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 1)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "macos:background_items:entry",
            "identifier": "a0324740-33f3-4a61-8922-49f9fd8e0194",
            "is_hidden": False,
            "item_type": 3,
            "login_item_type": 1,
            "name": "iTunesHelper",
            "target_creation_time": "2017-07-12T18:29:32.000000+00:00",
            "target_path": "/Applications/iTunes.app/Contents/MacOS/iTunesHelper.app",
            "user_election": 0,
            "volume_creation_time": "2017-10-20T07:52:27.000000+00:00",
            "volume_flags": 0x100000081,
            "volume_mount_point": "/",
            "volume_name": "Macintosh HD",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessWithContainerBookmark(self):
        """Tests the Process function with a container level bookmark."""
        plist_name = "backgrounditems.btm"
        test_file_path = self._GetTestFilePath([plist_name])
        self._SkipIfPathNotExists(test_file_path)

        with open(test_file_path, "rb") as file_object:
            top_level = plistlib.load(file_object)

        # Have the container (object 7) use the same bookmark (object 12) as the
        # internal item.
        objects = top_level["$objects"]
        objects[7]["bookmark"] = plistlib.UID(12)

        plugin = macos_background_items.MacOSBackgroundItemsPlistPlugin()
        storage_writer = self._ParsePlistWithPlugin(plugin, plist_name, top_level)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 1)

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.assertEqual(event_data.item_type, 3)

        # Have the container use a bookmark with a different volume name.
        bookmark_data = objects[14].replace(b"Macintosh HD", b"Macintosh SD")
        objects.append(bookmark_data)
        objects.append({**objects[12], "data": plistlib.UID(len(objects) - 1)})
        objects[7]["bookmark"] = plistlib.UID(len(objects) - 1)

        plugin = macos_background_items.MacOSBackgroundItemsPlistPlugin()
        storage_writer = self._ParsePlistWithPlugin(plugin, plist_name, top_level)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 2)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "macos:background_items:entry",
            "identifier": "a0324740-33f3-4a61-8922-49f9fd8e0194",
            "is_hidden": None,
            "item_type": None,
            "login_item_type": None,
            "name": "iTunesHelper",
            "user_election": 0,
            "volume_name": "Macintosh SD",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 1)
        self.assertEqual(event_data.volume_name, "Macintosh HD")

    # TODO: add tests for version 4, 7 or 8


if __name__ == "__main__":
    unittest.main()
