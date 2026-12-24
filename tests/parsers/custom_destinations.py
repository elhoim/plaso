#!/usr/bin/env python3
"""Tests for the .customDestinations-ms file parser."""

import os
import unittest

from dfvfs.lib import definitions as dfvfs_definitions
from dfvfs.path import factory as path_spec_factory

from plaso.parsers import custom_destinations

from tests import test_lib as shared_test_lib
from tests.parsers import test_lib


class CustomDestinationsParserTest(test_lib.ParserTestCase):
    """Tests for the .customDestinations-ms file parser."""

    # pylint: disable=protected-access

    def _ParseData(self, data):
        """Parses .customDestinations-ms file data.

        Args:
          data (bytes): .customDestinations-ms file data.

        Returns:
          FakeStorageWriter: storage writer.
        """
        parser = custom_destinations.CustomDestinationsParser()

        with shared_test_lib.TempDirectory() as temp_directory:
            test_file_path = os.path.join(
                temp_directory, "368d807282ccde9d.customDestinations-ms"
            )
            with open(test_file_path, "wb") as file_object:
                file_object.write(data)

            path_spec = path_spec_factory.Factory.NewPathSpec(
                dfvfs_definitions.TYPE_INDICATOR_OS, location=test_file_path
            )
            return self._ParseFileByPathSpec(path_spec, parser)

    def _ReadTestFile(self):
        """Reads the test file with a complex jump list.

        Returns:
          bytes: .customDestinations-ms file data.
        """
        test_file_path = self._GetTestFilePath(
            ["customDestinations-ms", "368d807282ccde9d.customDestinations-ms"]
        )
        self._SkipIfPathNotExists(test_file_path)

        with open(test_file_path, "rb") as file_object:
            return file_object.read()

    def testParse(self):
        """Tests the Parse function."""
        parser = custom_destinations.CustomDestinationsParser()
        # typos:disable
        storage_writer = self._ParseFile(
            ["customDestinations-ms", "5afe4de1b92fc382.customDestinations-ms"], parser
        )
        # typos:enable
        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 45)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        # Test shortcut event data.
        expected_event_values = {
            "access_time": "2009-07-13T23:55:56.2481035+00:00",
            "command_line_arguments": (
                "{DE3895CB-077B-4C38-B6E3-F3DE1E0D84FC} %systemroot%\\\\"
                "system32\\\\control.exe /name Microsoft.Display"
            ),
            "creation_time": "2009-07-13T23:55:56.2481035+00:00",
            "data_type": "windows:lnk:link",
            "description": "@%systemroot%\\\\system32\\\\oobefldr.dll,-1262",
            "drive_serial_number": 0x885029E6,
            "drive_type": 3,
            "env_var_location": "%SystemRoot%\\\\system32\\\\GettingStarted.exe",
            "file_attribute_flags": 0x00000020,
            "file_size": 11776,
            "icon_location": "%systemroot%\\\\system32\\\\display.dll",
            "link_target": (
                "<My Computer> C:\\\\Windows\\\\System32\\\\GettingStarted.exe"
            ),
            "local_path": "C:\\\\Windows\\\\System32\\\\GettingStarted.exe",
            "modification_time": "2009-07-14T01:39:11.3880000+00:00",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 43)
        self.CheckEventData(event_data, expected_event_values)

        # Test distributed link tracking event data.
        expected_event_values = {
            "creation_time": "2009-07-14T05:08:04.1036207+00:00",
            "data_type": "windows:distributed_link_tracking:creation",
            "mac_address": "00:1d:09:fa:5a:1c",
            # typos:ignore
            "origin": "5afe4de1b92fc382.customDestinations-ms",
            "uuid": "4f6fe1af-7034-11de-b675-001d09fa5a1c",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 4)
        self.CheckEventData(event_data, expected_event_values)

        # Test shell item event data.
        expected_event_values = {
            "access_time": "2015-08-24T10:46:16+00:00",
            "creation_time": "2009-07-14T03:20:12+00:00",
            "data_type": "windows:shell_item:file_entry",
            "file_reference": "2305-1",
            "long_name": "System32",
            "modification_time": "2015-08-24T10:46:16+00:00",
            "name": "System32",
            # typos:ignore
            "origin": "5afe4de1b92fc382.customDestinations-ms",
            "shell_item_path": "<My Computer> C:\\\\Windows\\\\System32",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 41)
        self.CheckEventData(event_data, expected_event_values)

    def testParseWithEmpty(self):
        """Tests the Parse function with an empty jump list."""
        parser = custom_destinations.CustomDestinationsParser()
        storage_writer = self._ParseFile(
            ["customDestinations-ms", "c98dce577f884ef8.customDestinations-ms"], parser
        )
        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

    def testParseWithComplex(self):
        """Tests the Parse function with a complex jump list."""
        parser = custom_destinations.CustomDestinationsParser()
        storage_writer = self._ParseFile(
            ["customDestinations-ms", "368d807282ccde9d.customDestinations-ms"], parser
        )
        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 9)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "access_time": "2024-01-16T06:12:42+00:00",
            "creation_time": "2023-07-12T18:11:20+00:00",
            "data_type": "windows:shell_item:file_entry",
            "file_reference": "407354-78",
            "long_name": "test",
            "modification_time": "2023-07-14T04:04:02+00:00",
            "name": "test",
            "origin": "368d807282ccde9d.customDestinations-ms",
            "shell_item_path": "<My Computer> C:\\\\test",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

        expected_event_values = {
            "access_time": "2024-01-16T06:12:41.2400523+00:00",
            "command_line_arguments": "My Arguments",
            "creation_time": "2023-07-12T18:11:18.2749654+00:00",
            "data_type": "windows:lnk:link",
            "description": None,
            "drive_serial_number": 0x2CA3D1AE,
            "drive_type": 3,
            "env_var_location": None,
            "file_attribute_flags": 0x00000010,
            "file_size": 4096,
            "icon_location": "My Icon",
            "link_target": "<My Computer> C:\\\\test",
            "local_path": "C:\\\\test",
            "modification_time": "2023-07-14T04:04:00.3349887+00:00",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 1)
        self.CheckEventData(event_data, expected_event_values)

        expected_event_values = {
            "creation_time": "2023-07-12T18:06:36.6282931+00:00",
            "data_type": "windows:distributed_link_tracking:creation",
            "mac_address": "52:54:00:ee:b6:05",
            "origin": "368d807282ccde9d.customDestinations-ms",
            "uuid": "d78dbcb3-20de-11ee-a2f8-525400eeb605",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 2)
        self.CheckEventData(event_data, expected_event_values)

    def testParseWithRecoverableEntries(self):
        """Tests the Parse function with recoverable LNK file entries."""
        file_data = self._ReadTestFile()

        # A jump list without categories followed by the categories of a previous
        # jump list.
        data = b"".join([file_data[:4], bytes(8), file_data[12:]])
        storage_writer = self._ParseData(data)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 9)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        for event_data in storage_writer.GetAttributeContainers("event_data"):
            self.CheckEventData(event_data, {"_recovered": True})

        expected_event_values = {
            "command_line_arguments": "My Arguments",
            "creation_time": "2023-07-12T18:11:18.2749654+00:00",
            "data_type": "windows:lnk:link",
            "link_target": "<My Computer> C:\\\\test",
            "local_path": "C:\\\\test",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 1)
        self.CheckEventData(event_data, expected_event_values)

        # Test with allocated entries followed by recoverable entries.
        storage_writer = self._ParseData(file_data + file_data[12:])

        recovered = [
            event_data._recovered
            for event_data in storage_writer.GetAttributeContainers("event_data")
        ]
        self.assertEqual(recovered, [False] * 9 + [True] * 9)

    def testParseWithRecoverableEntryAcrossBuffers(self):
        """Tests the Parse function with a LNK file entry across recovery buffers."""
        file_data = self._ReadTestFile()
        lnk_file_signature = (
            custom_destinations.CustomDestinationsParser._LNK_FILE_SIGNATURE
        )
        buffer_size = custom_destinations.CustomDestinationsParser._RECOVERY_BUFFER_SIZE
        lnk_file_data = file_data[file_data.rindex(lnk_file_signature) :]

        for number_of_bytes in (0, 1, 10, 19, 20):
            data = b"".join(
                [
                    file_data[:4],
                    bytes(8),
                    bytes(buffer_size - number_of_bytes),
                    lnk_file_data,
                ]
            )
            storage_writer = self._ParseData(data)

            number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
                "event_data"
            )
            self.assertEqual(number_of_event_data, 3)

    def testParseWithUnrecoverableEntries(self):
        """Tests the Parse function with unrecoverable LNK file entries."""
        file_header = self._ReadTestFile()[:4] + bytes(8)
        file_footer = b"\xab\xfb\xbf\xba"
        lnk_guid = custom_destinations.CustomDestinationsParser._LNK_GUID

        # Test with a class identifier that is not followed by a LNK file.
        data = b"".join([file_header, lnk_guid, bytes(128), file_footer])
        storage_writer = self._ParseData(data)

        for container_type in ("event_data", "extraction_warning", "recovery_warning"):
            number_of_containers = storage_writer.GetNumberOfAttributeContainers(
                container_type
            )
            self.assertEqual(number_of_containers, 0)

        # Test with a LNK file of which only part of the header remains.
        data = b"".join(
            [file_header, lnk_guid, b"\x4c\x00\x00\x00", lnk_guid, file_footer]
        )
        storage_writer = self._ParseData(data)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 1)

    def testParseWithCorruptRecoverableEntry(self):
        """Tests the Parse function with a corrupt recoverable LNK file entry."""
        file_data = self._ReadTestFile()
        lnk_file_signature = (
            custom_destinations.CustomDestinationsParser._LNK_FILE_SIGNATURE
        )
        lnk_file_data = file_data[file_data.rindex(lnk_file_signature) :]

        # Overwrite the size of the first shell item, which is stored after the LNK
        # file header (76) and the size of the link target identifier list (2).
        lnk_file_data = b"".join([lnk_file_data[:78], b"\xff\xff", lnk_file_data[80:]])

        # The corrupt entry should not affect the other recoverable entries.
        storage_writer = self._ParseData(file_data + lnk_file_data + file_data[12:])

        recovered = [
            event_data._recovered
            for event_data in storage_writer.GetAttributeContainers("event_data")
        ]
        self.assertEqual(recovered, [False] * 9 + [True] * 9)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 1)


if __name__ == "__main__":
    unittest.main()
