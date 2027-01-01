#!/usr/bin/env python3
"""Tests for the Safari cookie parser."""

import io
import struct
import unittest

from plaso.lib import errors
from plaso.parsers import safari_cookies

from tests.parsers import test_lib


class _TestFileObject(io.BytesIO):
    """File-like object with a dfVFS get_size function."""

    def __init__(self, data, size=None):
        """Initializes a file-like object.

        Args:
          data (bytes): data.
          size (Optional[int]): size to report, where None represents the size of
              the data.
        """
        super().__init__(data)
        self._size = len(data) if size is None else size

    def get_size(self):  # pylint: disable=invalid-name
        """Retrieves the size of the file-like object.

        Returns:
          int: size of the file-like object.
        """
        return self._size


class SafariCookieParserTest(test_lib.ParserTestCase):
    """Tests for the Safari cookie parser."""

    # pylint: disable=protected-access

    def testParseFile(self):
        """Tests the Parse function on a Safari binary cookies file."""
        parser = safari_cookies.BinaryCookieParser()
        storage_writer = self._ParseFile(["Cookies.binarycookies"], parser)

        # There should be:
        # * 207 events in total
        # * 182 events from the safari cookie parser
        # * 25 event from the cookie plugins

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 106)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "cookie_name": "fpc",
            "cookie_value": (
                "d=0dTg3Ou32s3MrAJ2iHjFph100Tw3E1HTfDOTly0GfJ2g4W.mXpy54F9fjBFfXMw"
                "4YyWAG2cT2FVSqOvGGi_Y1OPrngmNvpKPPyz5gIUP6x_EQeM7bR3jsrg_F1UXVOgu"
                "6JgkFwqO5uHrv4HiL05qb.85Bl.V__HZI5wpAGOGPz1XHhY5mOMH.g.pkVDLli36W"
                "2iuYwA-&v=2"
            ),
            "data_type": "safari:cookie:entry",
            "expiration_time": "2014-07-08T05:24:29.000000+00:00",
            "creation_time": "2013-07-08T17:24:30.000000+00:00",
            "path": "/",
            "url": ".www.yahoo.com",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 26)
        self.CheckEventData(event_data, expected_event_values)

        # Check that the cookie plugin event data has the URL of the cookie.
        expected_event_values = {
            "cookie_name": "__utma",
            "data_type": "cookie:google:analytics:utma",
            "url": ".visir.is",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 28)
        self.CheckEventData(event_data, expected_event_values)

    def testParseFileObjectErrors(self):
        """Tests ParseFileObject on invalid page counts, page sizes, and bad page."""
        parser = safari_cookies.BinaryCookieParser()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        class _SizedBytesIO(io.BytesIO):
            """BytesIO stub exposing dfVFS get_size()."""

            # pylint: disable=invalid-name
            def get_size(self):
                """Returns buffer length."""
                return len(self.getvalue())

        # Declared number_of_pages larger than remaining file raises WrongParser.
        with self.assertRaises(errors.WrongParser):
            parser.ParseFileObject(
                parser_mediator, _SizedBytesIO(b"cook" + struct.pack(">I", 100))
            )

        # Page size exceeding remaining file size emits extraction warning.
        oversized_page = b"cook" + struct.pack(">II", 1, 9999) + b"\x00\x00"
        parser.ParseFileObject(parser_mediator, _SizedBytesIO(oversized_page))

        # Corrupt page body raises ParseError internally -> emits warning.
        bad_page = b"cook" + struct.pack(">II", 1, 8) + b"\xff" * 8
        parser.ParseFileObject(parser_mediator, _SizedBytesIO(bad_page))

        self.assertEqual(
            storage_writer.GetNumberOfAttributeContainers("extraction_warning"), 2
        )

        # One malformed record in a page does not drop subsequent valid records.
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        # Valid record (size 48+strings).
        url = b"example.com\x00"
        name = b"sid\x00"
        path = b"/\x00"
        value = b"123\x00"
        strings = url + name + path + value
        valid_record_size = 48 + len(strings)
        valid_record = (
            struct.pack(
                "<IIIIIIIIdd",
                valid_record_size,
                0,
                0,
                0,
                48,
                48 + len(url),
                48 + len(url) + len(name),
                48 + len(url) + len(name) + len(path),
                400000000.0,
                390000000.0,
            )
            + strings
        )
        # Page header: signature(4) + num_records(4) + 2 offsets(8) + footer(4) = 20.
        # Record 0 at offset 9999 (out of bounds -> ParseError), record 1 at offset 20.
        page_data = struct.pack("<IIIII", 0x00000100, 2, 9999, 20, 0) + valid_record
        cookie_file = b"cook" + struct.pack(">II", 1, len(page_data)) + page_data
        parser.ParseFileObject(parser_mediator, _SizedBytesIO(cookie_file))

        self.assertEqual(storage_writer.GetNumberOfAttributeContainers("event_data"), 1)
        self.assertEqual(
            storage_writer.GetNumberOfAttributeContainers("extraction_warning"), 1
        )

    def testParseFileObjectWithTruncatedData(self):
        """Tests the ParseFileObject function with truncated data."""
        parser = safari_cookies.BinaryCookieParser()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        for data, expected_message in (
            (b"cook", "Unable to read file header"),
            (b"cook" + struct.pack(">I", 2), "Unable to map page sizes data"),
        ):
            file_object = _TestFileObject(data, size=100)
            with self.assertRaisesRegex(errors.WrongParser, expected_message):
                parser.ParseFileObject(parser_mediator, file_object)

        # A page of 50 bytes of which 10 bytes are available.
        data = b"cook" + struct.pack(">II", 1, 50) + bytes(10)
        parser.ParseFileObject(parser_mediator, _TestFileObject(data, size=100))

        warning = storage_writer.GetAttributeContainerByIndex("extraction_warning", 0)
        self.assertEqual(warning.message, "unable to read page: 0")

    def testParseWithAbort(self):
        """Tests parsing with abort."""
        parser = safari_cookies.BinaryCookieParser()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)
        parser_mediator.SignalAbort()

        # A page that is too small, which is reported when it is parsed.
        data = b"cook" + struct.pack(">II", 1, 4) + bytes(4)
        parser.ParseFileObject(parser_mediator, _TestFileObject(data))

        page_data = struct.pack("<III", 0x00000100, 1, 12) + bytes(4)
        parser._ParsePage(parser_mediator, 0, page_data)

        self.assertEqual(storage_writer.GetNumberOfAttributeContainers("event_data"), 0)
        self.assertEqual(
            storage_writer.GetNumberOfAttributeContainers("extraction_warning"), 0
        )

    def testReadStringWithoutTerminator(self):
        """Tests reading a string without an end-of-string character."""
        parser = safari_cookies.BinaryCookieParser()

        with self.assertRaisesRegex(errors.ParseError, "Unable to map string data"):
            parser._ParseCString(b"abc", 0)


if __name__ == "__main__":
    unittest.main()
