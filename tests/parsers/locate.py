#!/usr/bin/env python3
"""Tests for locate database file parser."""

import io
import unittest

from plaso.lib import errors
from plaso.parsers import locate

from tests.parsers import test_lib


class TestUnreadableFileObject(io.BytesIO):
    """File-like object with an unreadable range for testing."""

    # Note: that the following functions do not follow the style guide
    # because they are part of the file-like object interface.
    # pylint: disable=invalid-name

    def __init__(self, data, unreadable_offset):
        """Initializes a file-like object with an unreadable range for testing.

        Args:
          data (bytes): data.
          unreadable_offset (int): offset of the byte that cannot be read.
        """
        super().__init__(data)
        self._unreadable_offset = unreadable_offset

    def read(self, size=-1):
        """Reads data.

        Args:
          size (Optional[int]): number of bytes to read, where -1 represents all
              remaining data.

        Returns:
          bytes: data.

        Raises:
          OSError: if the data includes the byte that cannot be read.
        """
        offset = self.tell()
        data = super().read(size)
        if offset <= self._unreadable_offset < offset + len(data):
            raise OSError("unreadable data")
        return data


class LocateUnitTest(test_lib.ParserTestCase):
    """Tests for Locate Database file parser."""

    # pylint: disable=protected-access

    def testParseDirectoryEntry(self):
        """Tests the _ParseDirectoryEntry function."""
        parser = locate.LocateDatabaseParser()

        file_object = io.BytesIO(b"\xff\x00name1\x00\x01name2\x00\x02\xff")

        entries, data_size = parser._ParseDirectoryEntry(file_object, 1)
        self.assertEqual(entries, ["name1", "name2"])
        self.assertEqual(data_size, 15)

        # Test with directory entries that are larger than the initial read size.
        names = [f"name{index:06d}" for index in range(1000)]
        data = b"".join([f"\x00{name:s}\x00".encode("utf-8") for name in names])
        file_object = io.BytesIO(data + b"\x02")

        entries, data_size = parser._ParseDirectoryEntry(file_object, 0)
        self.assertEqual(entries, names)
        self.assertEqual(data_size, len(data) + 1)

        # Test with a name that is larger than the initial read size.
        name = "a" * 10000
        file_object = io.BytesIO(f"\x00{name:s}\x00\x02".encode("utf-8"))

        entries, data_size = parser._ParseDirectoryEntry(file_object, 0)
        self.assertEqual(entries, [name])
        self.assertEqual(data_size, 10003)

        # Test with an end of directory marker directly after the initial read size.
        name = "a" * (parser._INITIAL_READ_SIZE - 2)
        file_object = io.BytesIO(f"\x00{name:s}\x00\x02".encode("utf-8"))

        entries, data_size = parser._ParseDirectoryEntry(file_object, 0)
        self.assertEqual(entries, [name])
        self.assertEqual(data_size, parser._INITIAL_READ_SIZE + 1)

        # Test with missing data.
        file_object = io.BytesIO(b"\x00name1\x00\x01na")

        with self.assertRaisesRegex(errors.ParseError, "0x0000000a .* missing data"):
            parser._ParseDirectoryEntry(file_object, 0)

        # Test with a name that is not valid UTF-8.
        file_object = io.BytesIO(b"\x00name1\x00\x01\xff\x00\x02")

        with self.assertRaisesRegex(errors.ParseError, "Unable to map cstring data"):
            parser._ParseDirectoryEntry(file_object, 0)

        # Test with data that cannot be read.
        file_object = TestUnreadableFileObject(b"\x00name1\x00\x02", 3)

        with self.assertRaisesRegex(errors.ParseError, "unreadable data"):
            parser._ParseDirectoryEntry(file_object, 0)

    def testParseDirectoryHeader(self):
        """Tests the _ParseDirectoryHeader function."""
        parser = locate.LocateDatabaseParser()

        fixed_size_data = b"\x00" * 7 + b"\x01\x00\x00\x00\x02\x00\x00\x00\x00"
        file_object = io.BytesIO(fixed_size_data + b"/home\x00\x02")

        directory_header, data_size = parser._ParseDirectoryHeader(file_object, 0)
        self.assertEqual(directory_header.seconds, 1)
        self.assertEqual(directory_header.nanoseconds, 2)
        self.assertEqual(directory_header.path, "/home")
        self.assertEqual(data_size, 22)

        # Test with a path that is larger than the initial read size.
        path = "/" + "a" * 5000
        file_object = io.BytesIO(fixed_size_data + path.encode("utf-8") + b"\x00\x02")

        directory_header, data_size = parser._ParseDirectoryHeader(file_object, 0)
        self.assertEqual(directory_header.path, path)
        self.assertEqual(data_size, 5018)

        # Test with missing data.
        file_object = io.BytesIO(fixed_size_data + b"/home")

        with self.assertRaises(errors.ParseError):
            parser._ParseDirectoryHeader(file_object, 0)

        # Test with data after the directory header that cannot be read.
        file_object = TestUnreadableFileObject(
            fixed_size_data + b"/home\x00" + b"\x00" * 100, 100
        )

        directory_header, data_size = parser._ParseDirectoryHeader(file_object, 0)
        self.assertEqual(directory_header.path, "/home")
        self.assertEqual(data_size, 22)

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


if __name__ == "__main__":
    unittest.main()
