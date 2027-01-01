#!/usr/bin/env python3
"""Tests for locate database file parser."""

import unittest

from plaso.lib import errors
from plaso.parsers import locate

from tests.parsers import test_lib


class LocateUnitTest(test_lib.ParserTestCase):
    """Tests for Locate Database file parser."""

    def _ParseData(self, data, abort=False):
        """Parses locate database data.

        Args:
          data (bytes): locate database data.
          abort (Optional[bool]): True if parsing should be aborted.

        Returns:
          FakeStorageWriter: storage writer.
        """
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)
        if abort:
            parser_mediator.SignalAbort()

        parser = locate.LocateDatabaseParser()
        file_object = self._CreateFileObject("mlocate.db", data)
        parser.ParseFileObject(parser_mediator, file_object)

        return storage_writer

    def testParseFile(self):
        """Test parsing of a Locate Database file."""
        parser = locate.LocateDatabaseParser()
        storage_writer = self._ParseFile(["mlocate.db"], parser)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 6)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        # Testing a path containing entries.
        expected_event_values = {
            "data_type": "linux:locate_database:entry",
            "entries": ["1", "2", "3", "À"],
            "path": "/home/user/temp",
            "written_time": "2021-07-09T04:36:19.606373200+00:00",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

        # Testing a path that is a subdirectory of the path tested above.
        expected_event_values = {
            "data_type": "linux:locate_database:entry",
            "entries": ["1a.txt", "1b.txt"],
            "path": "/home/user/temp/1",
            "written_time": "2021-07-09T04:11:07.438810500+00:00",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 1)
        self.CheckEventData(event_data, expected_event_values)

        # Testing a path without entries,
        expected_event_values = {
            "data_type": "linux:locate_database:entry",
            "entries": None,
            "path": "/home/user/temp/À",
            "written_time": "2021-07-09T04:36:19.606373200+00:00",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 5)
        self.CheckEventData(event_data, expected_event_values)

    def testParseFileObjectWithCorruptedData(self):
        """Tests the ParseFileObject function with corrupted data and abort."""
        with self.assertRaisesRegex(errors.WrongParser, "database header"):
            self._ParseData(b"\x00mlocate")

        # Database header with an empty configuration block and root path "/".
        header_data = b"\x00mlocate\x00\x00\x00\x00\x00\x00\x00\x00/\x00"
        # Directory header without the end-of-string of the path.
        corrupted_header_data = (b"\x00" * 16) + b"path"
        # Directory header followed by an entry without end-of-string, which is large
        # enough to contain another directory header.
        directory_header_data = (b"\x00" * 16) + b"/tmp\x00"
        corrupted_entry_data = b"\x00" + (b"name" * 5)

        storage_writer = self._ParseData(header_data + corrupted_header_data)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 0)

        warning = storage_writer.GetAttributeContainerByIndex("extraction_warning", 0)
        self.assertTrue(
            warning.message.startswith(
                "unable to parse locate directory header at offset: 0x00000012"
            )
        )

        storage_writer = self._ParseData(
            header_data + directory_header_data + corrupted_entry_data
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 1)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 1)

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.assertEqual(event_data.path, "/tmp")
        self.assertIsNone(event_data.entries)
        self.assertTrue(getattr(event_data, "_corrupted"))

        storage_writer = self._ParseData(
            header_data + directory_header_data + b"\x02", abort=True
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 0)


if __name__ == "__main__":
    unittest.main()
