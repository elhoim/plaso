#!/usr/bin/env python3
"""Tests the for bodyfile parser."""

import unittest

from plaso.lib import errors
from plaso.parsers import bodyfile

from tests.parsers import test_lib


class BodyfileTest(test_lib.ParserTestCase):
    """Tests the for bodyfile parser."""

    def testParse(self):
        """Tests the Parse function."""
        parser = bodyfile.BodyfileParser()
        storage_writer = self._ParseFile(["bodyfile", "bodyfile"], parser)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 24)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        # Test this entry:
        # 0|/a_directory/another_file|16|r/rrw-------|151107|5000|22|1337961583|
        # 1337961584|1337961585|0

        expected_event_values = {
            "access_time": "2012-05-25T15:59:43",
            "change_time": "2012-05-25T15:59:45",
            "creation_time": None,
            "data_type": "fs:bodyfile:entry",
            "filename": "/a_directory/another_file",
            "group_identifier": 5000,
            "inode": 16,
            "modification_time": "2012-05-25T15:59:44",
            "owner_identifier": "151107",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 2)
        self.CheckEventData(event_data, expected_event_values)

    def testParseOnCorruptFile(self):
        """Tests the Parse function on a corrupt bodyfile."""
        parser = bodyfile.BodyfileParser()
        storage_writer = self._ParseFile(["bodyfile", "bodyfile.corrupt"], parser)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 3)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 1)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        # Event data extracted from line with unescaped \r character.
        expected_event_values = {
            "access_time": "2012-05-25T16:00:53",
            "change_time": "2012-05-25T16:01:03",
            "creation_time": None,
            "data_type": "fs:bodyfile:entry",
            "filename": "/passwords\r.txt",
            "inode": 15,
            "modification_time": "2012-05-25T16:00:53",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 1)
        self.CheckEventData(event_data, expected_event_values)

        # Event data extracted from line with unescaped \\ character.
        expected_event_values = {
            "access_time": "2021-01-12T12:26:01",
            "change_time": "2019-03-19T04:37:22",
            "creation_time": "2019-03-19T04:37:22",
            "data_type": "fs:bodyfile:entry",
            "filename": "/Windows\\System32",
            "inode": 75520,
            "modification_time": "2021-01-12T12:26:01",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 2)
        self.CheckEventData(event_data, expected_event_values)

    def testParseValidationAndErrors(self):
        """Tests validation and error handling in BodyfileParser."""
        parser = bodyfile.BodyfileParser()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        # pylint: disable=protected-access
        # _GetLastValueAsBase10Integer: first_line=True raises, False warns.
        with self.assertRaises(errors.WrongParser):
            parser._GetLastValueAsBase10Integer(
                parser_mediator, ["bad"], "size", 0, True
            )
        self.assertIsNone(
            parser._GetLastValueAsBase10Integer(
                parser_mediator, ["bad"], "size", 1, False
            )
        )

        # _GetLastValueAsFloatingPoint: first_line=True raises, False warns.
        with self.assertRaises(errors.WrongParser):
            parser._GetLastValueAsFloatingPoint(
                parser_mediator, ["bad"], "access time", 0, True
            )
        self.assertIsNone(
            parser._GetLastValueAsFloatingPoint(
                parser_mediator, ["bad"], "access time", 1, False
            )
        )

        # _ParseValues: fewer than 11 values on non-first line warns and returns.
        parser._ParseValues(parser_mediator, 0, 1, ["0", "/a"], False)

        # _ParseValues: invalid MD5 on first line raises, on later line warns.
        bad_md5 = [
            "not_md5",
            "/file",
            "10",
            "r/rrw-------",
            "0",
            "0",
            "10",
            "0",
            "0",
            "0",
            "0",
        ]
        with self.assertRaises(errors.WrongParser):
            parser._ParseValues(parser_mediator, 0, 0, list(bad_md5), True)
        parser._ParseValues(parser_mediator, 0, 1, list(bad_md5), False)

        # _ParseValues: invalid inode warns without crashing.
        bad_inode = [
            "0",
            "/file",
            "not_an_inode",
            "r/rrw-------",
            "0",
            "0",
            "10",
            "0",
            "0",
            "0",
            "0",
        ]
        parser._ParseValues(parser_mediator, 0, 1, bad_inode, False)

        # ParseFileObject: more than 10 leading comment lines -> WrongParser.
        many_comments = b"# comment\n" * 11
        with self.assertRaises(errors.WrongParser):
            parser.ParseFileObject(
                parser_mediator, self._CreateFileObject("bodyfile", many_comments)
            )

        # ParseFileObject: UnicodeDecodeError on subsequent line warns and breaks.
        valid_then_bad_utf8 = (
            b"0|/file|10|r/rrw-------|0|0|10|1337961583|1337961584|1337961585|0\n"
            b"\xff\xfe\n"
        )
        parser.ParseFileObject(
            parser_mediator,
            self._CreateFileObject("bodyfile", valid_then_bad_utf8),
        )

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 6)

        # Comment-only file with <= 10 comments must raise WrongParser.
        with self.assertRaises(errors.WrongParser):
            parser.ParseFileObject(
                parser_mediator,
                self._CreateFileObject("comments.txt", b"# comment 1\n# comment 2\n"),
            )

    def testParseFileObjectWithNonFiniteTimestamp(self):
        """Tests the ParseFileObject function with a non-finite timestamp."""
        parser = bodyfile.BodyfileParser()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        file_object = self._CreateFileObject(
            "bodyfile",
            (
                b"0|/first|1|r/rrw-------|0|0|10|100|200|300|400\n"
                b"0|/second|2|r/rrw-------|0|0|10|inf|200|300|400\n"
            ),
        )
        parser.ParseFileObject(parser_mediator, file_object)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 1)

        warning = storage_writer.GetAttributeContainerByIndex("extraction_warning", 0)
        self.assertEqual(warning.message, "invalid access time value in line: 1")

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 1)
        self.assertEqual(event_data.filename, "/second")
        self.assertIsNone(event_data.access_time)
        self.assertIsNotNone(event_data.modification_time)

    def testParseFileObjectWithUnreadableLineAfterComment(self):
        """Tests ParseFileObject with an unreadable line before the first entry."""

        class _TestLineReader:
            """Line reader that fails after the first line."""

            def __init__(self, unused_file_object, **unused_kwargs):
                """Initializes a line reader."""
                self._lines = ["# comment\n"]

            def get_offset(self):  # pylint: disable=invalid-name
                """Retrieves the offset."""
                return 10

            def readline(self):  # pylint: disable=invalid-name
                """Reads a line."""
                if not self._lines:
                    raise OSError("read failed")

                return self._lines.pop(0)

        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)
        file_object = self._CreateFileObject("bodyfile", b"# comment\n")

        parser = bodyfile.BodyfileParser()

        original_line_reader = bodyfile.text_file.TextFile
        bodyfile.text_file.TextFile = _TestLineReader
        try:
            with self.assertRaisesRegex(
                errors.WrongParser, "unable to read line: 1 with error: read failed"
            ):
                parser.ParseFileObject(parser_mediator, file_object)
        finally:
            bodyfile.text_file.TextFile = original_line_reader

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)


if __name__ == "__main__":
    unittest.main()
