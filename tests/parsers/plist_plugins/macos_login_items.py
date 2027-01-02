#!/usr/bin/env python3
"""Tests for the Mac OS login items plist plugin."""

import struct
import unittest

from plaso.lib import errors
from plaso.parsers.plist_plugins import macos_login_items

from tests.parsers.plist_plugins import test_lib


class MacOSLoginItemsPlistPluginTest(test_lib.PlistPluginTestCase):
    """Tests for the Mac OS login items plist parser plugin."""

    def _BuildAliasData(
        self,
        application_information=b"\x00\x00\x00\x00",
        format_version=3,
        record_size=None,
        tagged_values=b"",
    ):
        """Builds synthetic alias data.

        Args:
          application_information (Optional[bytes]): application information.
          format_version (Optional[int]): format version.
          record_size (Optional[int]): record size, where None represents the size
              of the data.
          tagged_values (Optional[bytes]): tagged values.

        Returns:
          bytes: alias data.
        """
        # A version 3 record of 50 bytes of which all values are 0.
        record_data = (b"\x00" * 50) + tagged_values
        if record_size is None:
            record_size = 8 + len(record_data)

        header_data = struct.pack(">HH", record_size, format_version)
        return application_information + header_data + record_data

    def testProcess(self):
        """Tests the Process function."""
        plist_name = "com.apple.loginitems.plist"

        plugin = macos_login_items.MacOSLoginItemsPlistPlugin()
        storage_writer = self._ParsePlistFileWithPlugin(
            plugin, ["plist", plist_name], plist_name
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
            "data_type": "macos:login_items:entry",
            "name": "iTunesHelper",
            "hidden": True,
            "target_creation_time": "2018-03-26T04:33:05+00:00",
            "target_path": "/Applications/iTunes.app/Contents/MacOS/iTunesHelper.app",
            "volume_creation_time": "2016-10-08T17:34:06+00:00",
            "volume_flags": 0x920,
            "volume_mount_point": "/",
            "volume_name": "Macintosh HD",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testParsePlistEdgeCases(self):
        """Tests _ParsePlist on malformed SessionItems, CustomListItems, and Alias."""
        # pylint: disable=protected-access
        plugin = macos_login_items.MacOSLoginItemsPlistPlugin()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        # Non-dict SessionItems and non-list CustomListItems return cleanly.
        plugin._ParsePlist(parser_mediator, top_level={"SessionItems": "bad"})
        plugin._ParsePlist(
            parser_mediator, top_level={"SessionItems": {"CustomListItems": "bad"}}
        )
        self.assertEqual(storage_writer.GetNumberOfAttributeContainers("event_data"), 0)

        # Non-dict item skipped; non-dict properties, non-bytes Alias, and bad
        # Alias bytes produce warnings and corrupted events without aborting.
        top_level = {
            "SessionItems": {
                "CustomListItems": [
                    "not-a-dict",
                    {
                        "Name": "BadAliasType",
                        "CustomItemProperties": "bad",
                        "Alias": "not-bytes",
                    },
                    {
                        "Name": "TruncatedAlias",
                        "Alias": b"\x00\x01",
                    },
                ]
            }
        }
        plugin._ParsePlist(parser_mediator, top_level=top_level)
        self.assertEqual(storage_writer.GetNumberOfAttributeContainers("event_data"), 2)
        self.assertEqual(
            storage_writer.GetNumberOfAttributeContainers("extraction_warning"), 2
        )

    def testParseAliasDataWithUnsupportedHeader(self):
        """Tests the _ParseAliasData function with unsupported header values."""
        # pylint: disable=protected-access
        plugin = macos_login_items.MacOSLoginItemsPlistPlugin()

        test_cases = [
            (
                self._BuildAliasData(application_information=b"abcd"),
                "Unsupported alias application information",
            ),
            (self._BuildAliasData(record_size=8), "Unsupported alias record size"),
            (
                self._BuildAliasData(format_version=2),
                "Unsupported alias format version: 2",
            ),
        ]
        for alias_data, error_message in test_cases:
            event_data = macos_login_items.MacOSLoginItemEventData()
            with self.assertRaisesRegex(errors.ParseError, error_message):
                plugin._ParseAliasData(alias_data, event_data)

    def testParseAliasDataWithRelativeTargetPath(self):
        """Tests the _ParseAliasData function without a volume mount point."""
        # pylint: disable=protected-access
        plugin = macos_login_items.MacOSLoginItemsPlistPlugin()
        event_data = macos_login_items.MacOSLoginItemEventData()

        # A POSIX path tagged value (0x0012) followed by the end tag (0xffff).
        tagged_values = struct.pack(">HH", 0x0012, 4) + b"path"
        tagged_values += struct.pack(">HH", 0xFFFF, 0)
        plugin._ParseAliasData(
            self._BuildAliasData(tagged_values=tagged_values), event_data
        )

        self.assertEqual(event_data.target_path, "path")
        self.assertIsNone(event_data.volume_mount_point)


if __name__ == "__main__":
    unittest.main()
