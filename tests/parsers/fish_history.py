#!/usr/bin/env python3
"""Tests for Fish History file parser."""

import io
import unittest

from dfvfs.helpers import fake_file_system_builder

from plaso.lib import errors
from plaso.parsers import fish_history

from tests.parsers import test_lib


class FishHistoryTest(test_lib.ParserTestCase):
    """Tests for Fish History file parser."""

    def testParseFile(self):
        """Test parsing of a Fish History file."""
        parser = fish_history.FishHistoryParser()
        storage_writer = self._ParseFile(["fish_history"], parser)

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

        for event_data in storage_writer.GetAttributeContainers("event_data"):
            self.assertFalse(getattr(event_data, "_corrupted"))

        expected_event_values = {
            "command": "ll",
            "data_type": "fish:history:entry",
            "written_time": "2021-04-29T22:53:00+00:00",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testParseFileEdgeCases(self):
        """Tests malformed YAML, missing fields, and .inf timestamps."""
        parser = fish_history.FishHistoryParser()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        file_system_builder = fake_file_system_builder.FakeFileSystemBuilder()
        file_system_builder.AddFile("/fish_history", b"")
        parser_mediator.SetFileEntry(
            file_system_builder.file_system.GetFileEntryByPath("/fish_history")
        )

        class _SizedBytesIO(io.BytesIO):
            """BytesIO stub exposing dfVFS get_size()."""

            # pylint: disable=invalid-name
            def get_size(self):
                """Returns buffer length."""
                return len(self.getvalue())

        # Non-list YAML / invalid YAML / empty file -> WrongParser.
        for bad_data in (
            b"",
            b":::invalid:\n  - [\n",
            b"key: value\n",
            b"- not_a_dict\n",
        ):
            with self.assertRaises(errors.WrongParser):
                parser.ParseFileObject(parser_mediator, _SizedBytesIO(bad_data))

        # Valid first entry followed by non-dict, missing when/cmd, and .inf when.
        history_data = (
            b"- cmd: ls\n"
            b"  when: 1619736780\n"
            b"- not_a_dict\n"
            b"- cmd: missing_when\n"
            b"- when: .inf\n"
        )
        parser.ParseFileObject(parser_mediator, _SizedBytesIO(history_data))
        self.assertEqual(storage_writer.GetNumberOfAttributeContainers("event_data"), 3)
        self.assertEqual(
            storage_writer.GetNumberOfAttributeContainers("extraction_warning"), 4
        )

    def testParseFileWithUnsupportedContent(self):
        """Tests parsing fish history files with unsupported content."""

        class _TestFishHistoryParser(fish_history.FishHistoryParser):
            """Fish history parser with a small maximum file size."""

            _MAXIMUM_FISH_HISTORY_FILE_SIZE = 16

        header_data = b"- cmd: ls\n  when: 1619736780\n"
        test_cases = [
            (
                _TestFishHistoryParser(),
                header_data,
                "Fish history file size: 29 exceeds maximum",
            ),
            (
                fish_history.FishHistoryParser(),
                header_data + b"- cmd: &name ls\n- cmd: *name\n",
                "YAML aliases are not supported.",
            ),
        ]
        for parser, data, expected_message in test_cases:
            file_system_builder = fake_file_system_builder.FakeFileSystemBuilder()
            file_system_builder.AddFile("/fish_history", data)
            file_entry = file_system_builder.file_system.GetFileEntryByPath(
                "/fish_history"
            )
            storage_writer = self._CreateStorageWriter()
            parser_mediator = self._CreateParserMediator(
                storage_writer, file_entry=file_entry
            )
            parser.ParseFileObject(parser_mediator, file_entry.GetFileObject())

            number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
                "event_data"
            )
            self.assertEqual(number_of_event_data, 0)

            number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
                "extraction_warning"
            )
            self.assertEqual(number_of_warnings, 1)

            warning = storage_writer.GetAttributeContainerByIndex(
                "extraction_warning", 0
            )
            self.assertIn(expected_message, warning.message)

        # Data that cannot be decoded as UTF-8.
        file_system_builder = fake_file_system_builder.FakeFileSystemBuilder()
        file_system_builder.AddFile("/fish_history", b"- cmd: \xff\n")
        file_entry = file_system_builder.file_system.GetFileEntryByPath("/fish_history")
        parser_mediator = self._CreateParserMediator(
            self._CreateStorageWriter(), file_entry=file_entry
        )
        parser = fish_history.FishHistoryParser()
        with self.assertRaisesRegex(errors.WrongParser, "utf-8"):
            parser.ParseFileObject(parser_mediator, file_entry.GetFileObject())


if __name__ == "__main__":
    unittest.main()
