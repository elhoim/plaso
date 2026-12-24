#!/usr/bin/env python3
"""Tests for the mbox file parser."""

import io
import unittest

from plaso.lib import errors
from plaso.parsers import mbox

from tests.parsers import test_lib


class TestMboxFileReader(mbox.MboxFileReader):
    """Mbox file reader for testing, that reads small chunks of data."""

    _CHUNK_SIZE = 7


class MboxFileReaderTest(test_lib.ParserTestCase):
    """Tests for the mbox file reader."""

    def testReadLine(self):
        """Tests the ReadLine function."""
        test_data = b"".join([b"first\n\r\n", b"A" * 10000, b"\r\nlast"])

        for reader_class in (mbox.MboxFileReader, TestMboxFileReader):
            file_reader = reader_class(io.BytesIO(test_data))

            self.assertEqual(file_reader.ReadLine(), b"first")
            self.assertEqual(file_reader.ReadLine(), b"")

            # Lines that exceed the maximum line size are truncated.
            self.assertEqual(file_reader.ReadLine(), b"A" * 8192)

            self.assertEqual(file_reader.ReadLine(), b"last")
            self.assertIsNone(file_reader.ReadLine())

    def testSkipToNextMessage(self):
        """Tests the SkipToNextMessage function."""
        message_data = b"From a@example.com Thu Dec 24 09:15:02 2026\nTo: b\n\n"

        for reader_class in (mbox.MboxFileReader, TestMboxFileReader):
            for end_of_line in (b"\n", b"\r\n"):
                # The body of the 2nd message is larger than the data that is kept.
                test_data = message_data + message_data + b"body\n" * 1000 + b"\n"
                test_data = (test_data + message_data).replace(b"\n", end_of_line)

                file_reader = reader_class(io.BytesIO(test_data))
                for _ in range(2):
                    file_reader.ReadLine()
                    self.assertTrue(file_reader.SkipToNextMessage())

                self.assertEqual(
                    file_reader.ReadLine(),
                    b"From a@example.com Thu Dec 24 09:15:02 2026",
                )
                self.assertEqual(file_reader.ReadLine(), b"To: b")
                self.assertFalse(file_reader.SkipToNextMessage())

    def testSkipToNextMessageWithSeparatorLineInBody(self):
        """Tests the SkipToNextMessage function on lines in the body of a message."""
        separator_line = b"From a@example.com Thu Dec 24 09:15:02 2026\n"

        # A separator line without a preceding empty line.
        file_reader = mbox.MboxFileReader(
            io.BytesIO(b"To: b\n\nbody\n" + separator_line + b"To: c\n\n")
        )
        self.assertFalse(file_reader.SkipToNextMessage())

        # A separator line that is not followed by a header.
        file_reader = mbox.MboxFileReader(
            io.BytesIO(b"To: b\n\nbody\n\n" + separator_line + b"some text\n")
        )
        self.assertFalse(file_reader.SkipToNextMessage())

        # A line without a date and time.
        file_reader = mbox.MboxFileReader(
            io.BytesIO(b"To: b\n\nbody\n\nFrom here on\nTo: c\n\n")
        )
        self.assertFalse(file_reader.SkipToNextMessage())


class MboxParserTest(test_lib.ParserTestCase):
    """Tests for the mbox file parser."""

    # pylint: disable=protected-access

    _SEPARATOR_LINE = b"From a@example.com Thu Dec 24 09:15:02 2026\n"

    def _ParseData(self, data):
        """Parses data.

        Args:
          data (bytes): data of an mbox file.

        Returns:
          FakeStorageWriter: storage writer.
        """
        parser = mbox.MboxParser()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        file_object = self._CreateFileObject("test.mbox", data)
        parser.ParseFileObject(parser_mediator, file_object)

        return storage_writer

    def testDecodeHeaderValue(self):
        """Tests the _DecodeHeaderValue function."""
        parser = mbox.MboxParser()

        self.assertIsNone(parser._DecodeHeaderValue(None))
        self.assertIsNone(parser._DecodeHeaderValue(b" "))
        self.assertEqual(parser._DecodeHeaderValue(b"text"), "text")
        self.assertEqual(parser._DecodeHeaderValue(b"=?utf-8?b?dGV4dA==?="), "text")

        # Values that cannot be decoded are preserved.
        for value in ("=?unknown?q?text?=", "=?utf-8?q?=FF?=", "=?utf-8?b?dGV4d?="):
            string = parser._DecodeHeaderValue(value.encode("ascii"))
            self.assertEqual(string, value)

        # The result must not contain surrogates.
        string = parser._DecodeHeaderValue(b"=?utf-7?q?+2AA-?=")
        self.assertEqual(string, "\\ud800")

    def testParseDateHeader(self):
        """Tests the _ParseDateHeader function."""
        parser = mbox.MboxParser()

        date_time = parser._ParseDateHeader("Thu, 24 Dec 2026 10:15:00 +0530")
        self.assertEqual(
            date_time.CopyToDateTimeStringISO8601(), "2026-12-24T10:15:00+05:30"
        )
        self.assertFalse(date_time.is_local_time)

        date_time = parser._ParseDateHeader("24 Dec 26 10:15 EST")
        self.assertEqual(
            date_time.CopyToDateTimeStringISO8601(), "2026-12-24T10:15:00-05:00"
        )

        date_time = parser._ParseDateHeader("Thu, 24 Dec 2026 10:15:00 -0000 (UTC)")
        self.assertEqual(
            date_time.CopyToDateTimeStringISO8601(), "2026-12-24T10:15:00+00:00"
        )
        self.assertFalse(date_time.is_local_time)

        # Check date and time strings with a missing or unsupported time zone.
        for string in ("Thu, 24 Dec 2026 10:15:00", "Thu, 24 Dec 2026 10:15:00 CEST"):
            date_time = parser._ParseDateHeader(string)
            self.assertEqual(
                date_time.CopyToDateTimeStringISO8601(), "2026-12-24T10:15:00"
            )
            self.assertTrue(date_time.is_local_time)

        for string in (
            "yesterday",
            "Thu, 32 Dec 2026 10:15:00 +0000",
            "Thu, 24 Dec 2026 10:15:00 +9900",
            "Thu, 24 Dec " + "9" * 100 + " 10:15:00 +0000",
        ):
            with self.assertRaises(errors.ParseError):
                parser._ParseDateHeader(string)

    def testParse(self):
        """Tests the Parse function."""
        parser = mbox.MboxParser()
        storage_writer = self._ParseFile(["messages.mbox"], parser)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 4)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "mbox:message",
            "message_identifier": "<20261224091500.1@example.com>",
            "recipients": "Bob Example <bob@example.org>",
            "sender": "Alice Example <alice@example.com>",
            "sent_time": "2026-12-24T10:15:00+01:00",
            "subject": "Meeting notes",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

        # A message with encoded words and header values of multiple lines.
        expected_event_values = {
            "message_identifier": "<20261224113040.2@example.com>",
            "recipients": (
                "Bob Example <bob@example.org>, Carol Example <carol@example.org>, "
                "dave@example.org"
            ),
            "sender": "André Example <andre@example.com>",
            "sent_time": "2026-12-24T06:30:40-05:00",
            "subject": "Résumé € 100",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 1)
        self.CheckEventData(event_data, expected_event_values)

        # A message without a Date header and with a subject that is not UTF-8.
        expected_event_values = {
            "message_identifier": "<no-date@example.com>",
            "sender": "erin@example.com",
            "sent_time": None,
            "subject": "\\xe9t\\xe9 2026",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 2)
        self.CheckEventData(event_data, expected_event_values)

        # A message with header names in lower case and an empty subject.
        expected_event_values = {
            "sender": "frank@example.com",
            "sent_time": "2026-12-25T09:00:00+00:00",
            "subject": None,
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 3)
        self.CheckEventData(event_data, expected_event_values)

    def testParseWithInvalidDate(self):
        """Tests the ParseFileObject function with an invalid date."""
        storage_writer = self._ParseData(
            self._SEPARATOR_LINE + b"Date: invalid\nSubject: test\n\n"
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 1)

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.assertIsNone(event_data.sent_time)
        self.assertEqual(event_data.subject, "test")

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 1)

    def testParseWithLargeHeaders(self):
        """Tests the ParseFileObject function with headers that exceed the limits."""
        storage_writer = self._ParseData(
            b"".join(
                [
                    self._SEPARATOR_LINE,
                    b"X-Large: " + b"A" * 3000000 + b"\n",
                    b"X-Header: value\n" * 100000,
                    b"Subject: test\n",
                    b" folded\n" * 100000,
                    b"Subject: duplicate\n",
                    b"\n\n",
                    self._SEPARATOR_LINE,
                    b"Subject: last\n\n",
                ]
            )
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 2)

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.assertEqual(len(event_data.subject), 8192)
        self.assertTrue(event_data.subject.startswith("test folded folded"))

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 1)
        self.assertEqual(event_data.subject, "last")

    def testParseWithWrongFormat(self):
        """Tests the ParseFileObject function with files in another format."""
        for data in (
            b"",
            b"From: a@example.com\nSubject: test\n\n",
            b"From here on this is text.\nNote: this is not a header\n",
            self._SEPARATOR_LINE,
            self._SEPARATOR_LINE + b"This is text.\n",
            b"\n" + self._SEPARATOR_LINE + b"Subject: test\n\n",
        ):
            with self.assertRaises(errors.WrongParser):
                self._ParseData(data)


if __name__ == "__main__":
    unittest.main()
