#!/usr/bin/env python3
"""Tests for Keychain password database parser."""

import codecs
import io
import struct
import types
import unittest

from plaso.lib import errors
from plaso.parsers import macos_keychain

from tests.parsers import test_lib


class MacKeychainParserTest(test_lib.ParserTestCase):
    """Tests for keychain file parser."""

    # pylint: disable=protected-access

    def testParse(self):
        """Tests the Parse function."""
        parser = macos_keychain.KeychainParser()
        storage_writer = self._ParseFile(["login.keychain"], parser)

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

        # Test keychain application event data.
        expected_ssgp = (
            "b8e44863af1cb0785b89681d22e2721997ccfb8adb8853e726aff94c8830b05a"
        )

        expected_event_values = {
            "account_name": "moxilo",
            "data_type": "macos:keychain:application",
            "creation_time": "2014-01-26T14:51:48+00:00",
            "entry_name": "Secret Application",
            "modification_time": "2014-01-26T14:52:29+00:00",
            "ssgp_hash": expected_ssgp,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

        # Test keychain internet event data.
        expected_ssgp = (
            "83ccacf55a8cb656d340ec405e9d8b308fac54bb79c5c9b0219bd0d700c3c521"
        )

        expected_event_values = {
            "account_name": "MrMoreno",
            "data_type": "macos:keychain:internet",
            "creation_time": "2014-01-26T14:54:33+00:00",
            "entry_name": "plaso.kiddaland.net",
            "modification_time": "2014-01-26T14:54:33+00:00",
            "protocol": "http",
            "ssgp_hash": expected_ssgp,
            "type_protocol": "dflt",
            "where": "plaso.kiddaland.net",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 2)
        self.CheckEventData(event_data, expected_event_values)

    def testReadAttributeValueErrors(self):
        """Tests _ReadAttributeValue* edge cases and error handling."""
        parser = macos_keychain.KeychainParser()

        # _ReadAttributeValueDateTime with zero offset returns None.
        self.assertIsNone(parser._ReadAttributeValueDateTime(b"", 0, 0, 0))

        # Truncated binary data raises ParseError.
        with self.assertRaises(errors.ParseError):
            parser._ReadAttributeValueBinaryData(struct.pack(">I", 10), 0, 0, 1)

        # Truncated date time raises ParseError.
        with self.assertRaises(errors.ParseError):
            parser._ReadAttributeValueDateTime(b"2014", 0, 0, 1)

        # Truncated integer raises ParseError.
        with self.assertRaises(errors.ParseError):
            parser._ReadAttributeValueInteger(b"\x00\x01", 0, 0, 1)

        # Truncated string raises ParseError.
        with self.assertRaises(errors.ParseError):
            parser._ReadAttributeValueString(struct.pack(">I", 10), 0, 0, 1)

    def testReadFileHeaderAndRecordErrors(self):
        """Tests _ReadFileHeader, _ReadRecord, and schema record error handling."""
        parser = macos_keychain.KeychainParser()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        # Unsupported version in file header.
        bad_version_header = b"kych" + struct.pack(">HHIII", 2, 0, 20, 20, 0)
        with self.assertRaises((errors.ParseError, ValueError)):
            parser._ReadFileHeader(io.BytesIO(bad_version_header))

        # ParseFileObject raises WrongParser on invalid header.
        with self.assertRaises(errors.WrongParser):
            parser.ParseFileObject(parser_mediator, io.BytesIO(b"invalid"))

        # _ReadRecord with missing table.
        with self.assertRaises(errors.ParseError):
            parser._ReadRecord({}, io.BytesIO(b""), 0, 99)

        # _ReadRecord with unsupported column attribute_data_type sets value to None.
        table = macos_keychain.KeychainDatabaseTable()
        column = macos_keychain.KeychainDatabaseColumn()
        column.attribute_data_type = 99
        column.attribute_identifier = 1
        column.attribute_name = "unknown"
        table.columns = [column]
        record_header = struct.pack(">6I", 28, 1, 0, 0, 0, 0)
        attr_offsets = struct.pack(">I", 0)
        parser._ReadRecord({1: table}, io.BytesIO(record_header + attr_offsets), 0, 1)
        self.assertIsNone(table.records[0]["unknown"])

        # _ReadRecordAttributeValueOffset with truncated data.
        with self.assertRaises(errors.ParseError):
            parser._ReadRecordAttributeValueOffset(io.BytesIO(b"\x00"), 0, 2)

        # _ReadRecordSchemaAttributes: missing relation table, missing schema table.
        schema_attr_header = struct.pack(">6I", 48 + 20, 1, 0, 0, 0, 0)
        # 6 offsets: 48+1=49, 53, 57, 0, 0, 61
        schema_attr_offsets = struct.pack(">6I", 49, 53, 57, 0, 0, 61)
        schema_attr_values = struct.pack(">4I", 10, 0x61626364, 1, 0)
        schema_attr_bytes = (
            schema_attr_header + schema_attr_offsets + schema_attr_values
        )

        with self.assertRaises(errors.ParseError):
            parser._ReadRecordSchemaAttributes({}, io.BytesIO(schema_attr_bytes), 0)

        rel_table = macos_keychain.KeychainDatabaseTable()
        with self.assertRaises(errors.ParseError):
            parser._ReadRecordSchemaAttributes(
                {10: rel_table}, io.BytesIO(schema_attr_bytes), 0
            )

        # _ReadRecordSchemaIndexes: bad offsets, missing relation, missing schema table.
        idx_header = struct.pack(">6I", 64, 1, 0, 0, 0, 0)
        bad_idx_offsets = struct.pack(">5I", 1, 2, 3, 4, 5)
        with self.assertRaises(errors.ParseError):
            parser._ReadRecordSchemaIndexes(
                {}, io.BytesIO(idx_header + bad_idx_offsets), 0
            )

        good_idx_offsets = struct.pack(">5I", 0x2D, 0x31, 0x35, 0x39, 0x3D)
        idx_values = struct.pack(">5I", 10, 1, 2, 3, 4)
        idx_bytes = idx_header + good_idx_offsets + idx_values

        with self.assertRaises(errors.ParseError):
            parser._ReadRecordSchemaIndexes({}, io.BytesIO(idx_bytes), 0)

        with self.assertRaises(errors.ParseError):
            parser._ReadRecordSchemaIndexes({10: rel_table}, io.BytesIO(idx_bytes), 0)

        # _ReadRecordSchemaInformation: bad offsets, missing schema info table.
        info_header = struct.pack(">6I", 48, 1, 0, 0, 0, 0)
        bad_info_offsets = struct.pack(">2I", 1, 2)
        with self.assertRaises(errors.ParseError):
            parser._ReadRecordSchemaInformation(
                {}, io.BytesIO(info_header + bad_info_offsets), 0
            )

        good_info_offsets = struct.pack(">2I", 0x21, 0x25)
        info_values = struct.pack(">II", 10, 4) + b"test"
        with self.assertRaises(errors.ParseError):
            parser._ReadRecordSchemaInformation(
                {}, io.BytesIO(info_header + good_info_offsets + info_values), 0
            )

    def testParseValueHelpersAndRecords(self):
        """Tests date/binary/tag/password record parsing edge cases."""
        parser = macos_keychain.KeychainParser()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        # _ParseDateTimeValue: empty, non-Z suffix, non-digits, invalid calendar date.
        self.assertEqual(
            parser._ParseDateTimeValue(parser_mediator, {"d": None}, "d"),
            (None, False),
        )
        self.assertEqual(
            parser._ParseDateTimeValue(parser_mediator, {"d": "20140126145148X"}, "d"),
            (None, True),
        )
        self.assertEqual(
            parser._ParseDateTimeValue(parser_mediator, {"d": "2014XX26145148Z"}, "d"),
            (None, True),
        )
        self.assertEqual(
            parser._ParseDateTimeValue(parser_mediator, {"d": "20141399145148Z"}, "d"),
            (None, True),
        )

        # _ParseBinaryDataAsString with invalid UTF-8.
        value, corrupted = parser._ParseBinaryDataAsString(
            parser_mediator, {"b": b"\xff\xfe"}, "b"
        )
        self.assertTrue(corrupted)
        self.assertEqual(value, "\\xff\\xfe")

        # _ParseIntegerTagString with valid UTF-8 and invalid UTF-8.
        tag, corrupted = parser._ParseIntegerTagString(
            parser_mediator, {"t": 0x61626364}, "t"
        )
        self.assertFalse(corrupted)
        self.assertEqual(tag, "abcd")

        tag, corrupted = parser._ParseIntegerTagString(
            parser_mediator, {"t": 0xFFFFFFFF}, "t"
        )
        self.assertTrue(corrupted)
        self.assertEqual(tag, "\\xff\\xff\\xff\\xff")

        # _ParseApplicationPasswordRecord missing/invalid _key_.
        with self.assertRaises(errors.ParseError):
            parser._ParseApplicationPasswordRecord(parser_mediator, {"_key_": b"bad"})

        def _ReturnInvalidUTF8(unused_value, unused_encoding=None):
            """Returns invalid UTF-8 bytes to exercise decode error handling."""
            return b"\xff"

        # _ParseApplicationPasswordRecord with non-UTF-8 ssgp_hash.
        app_record = {
            "_key_": b"ssgp1234",
            "acct": b"user",
            "crtr": None,
            "cdat": None,
            "PrintName": b"App",
            "mdat": None,
            "desc": None,
        }
        original_codecs_encode = codecs.encode
        codecs.encode = _ReturnInvalidUTF8
        try:
            parser._ParseApplicationPasswordRecord(parser_mediator, app_record)
        finally:
            codecs.encode = original_codecs_encode

        # _ParseInternetPasswordRecord missing/invalid _key_.
        with self.assertRaises(errors.ParseError):
            parser._ParseInternetPasswordRecord(parser_mediator, {"_key_": b"bad"})

        # _ParseInternetPasswordRecord with invalid UTF-8 ptcl and ssgp_hash.
        inet_record = {
            "_key_": b"ssgp1234",
            "ptcl": 0xFFFFFFFF,
            "acct": b"user",
            "crtr": None,
            "cdat": None,
            "PrintName": b"Site",
            "mdat": None,
            "desc": None,
            "atyp": b"dflt",
            "srvr": b"example.com",
        }
        codecs.encode = _ReturnInvalidUTF8
        try:
            parser._ParseInternetPasswordRecord(parser_mediator, inet_record)
        finally:
            codecs.encode = original_codecs_encode

        self.assertEqual(storage_writer.GetNumberOfAttributeContainers("event_data"), 2)
        self.assertEqual(
            storage_writer.GetNumberOfAttributeContainers("extraction_warning"), 8
        )

        # Non-bytes binary data, non-int tag, non-str date, and non-int ptcl.
        self.assertEqual(
            parser._ParseDateTimeValue(parser_mediator, {"d": 12345}, "d"),
            (None, True),
        )
        self.assertEqual(
            parser._ParseBinaryDataAsString(parser_mediator, {"b": 12345}, "b"),
            (None, True),
        )
        self.assertEqual(
            parser._ParseIntegerTagString(parser_mediator, {"t": "bad"}, "t"),
            (None, True),
        )
        bad_ptcl_record = {
            "_key_": b"ssgp1234",
            "ptcl": "not_an_int",
            "acct": b"user",
            "crtr": None,
            "cdat": None,
            "PrintName": b"Site",
            "mdat": None,
            "desc": None,
            "atyp": b"dflt",
            "srvr": b"example.com",
        }
        parser._ParseInternetPasswordRecord(parser_mediator, bad_ptcl_record)
        self.assertEqual(storage_writer.GetNumberOfAttributeContainers("event_data"), 3)
        self.assertEqual(
            storage_writer.GetNumberOfAttributeContainers("extraction_warning"), 12
        )

    def testGetFormatSpecification(self):
        """Tests the GetFormatSpecification function."""
        format_specification = macos_keychain.KeychainParser.GetFormatSpecification()
        self.assertIsNotNone(format_specification)

    def testReadAttributeValueAtStartOfData(self):
        """Tests the _ReadAttributeValue* functions with the first valid offset."""
        parser = macos_keychain.KeychainParser()

        # The offset is 1-based and relative to the start of the record.
        blob_data = struct.pack(">I", 2) + b"ab"
        value = parser._ReadAttributeValueBinaryData(blob_data, 0, 8, 9)
        self.assertEqual(value, b"ab")

        value = parser._ReadAttributeValueDateTime(b"20200102030405Z\x00", 0, 8, 9)
        self.assertEqual(value, "20200102030405Z")

        value = parser._ReadAttributeValueInteger(b"\x00\x00\x01\x02", 0, 8, 9)
        self.assertEqual(value, 0x0102)

        value = parser._ReadAttributeValueString(blob_data, 0, 8, 9)
        self.assertEqual(value, "ab")

    def testReadAttributeValueOffsetOutOfBounds(self):
        """Tests the _ReadAttributeValue* functions with offsets out of bounds."""
        parser = macos_keychain.KeychainParser()

        read_functions_and_descriptions = [
            (parser._ReadAttributeValueBinaryData, "Binary data"),
            (parser._ReadAttributeValueDateTime, "Date time"),
            (parser._ReadAttributeValueInteger, "Integer"),
            (parser._ReadAttributeValueString, "String"),
        ]
        for read_function, description in read_functions_and_descriptions:
            expected_message = f"{description:s} attribute value offset out of bounds"

            # The offsets directly before and after the attribute values data.
            for attribute_value_offset in (8, 13):
                with self.assertRaisesRegex(errors.ParseError, expected_message):
                    read_function(b"abcd", 0, 8, attribute_value_offset)

    def testReadRecordsWithInvalidDataSize(self):
        """Tests reading records with a record data size that is too small."""
        parser = macos_keychain.KeychainParser()
        record_data = struct.pack(">6I", 10, 1, 0, 0, 0, 0)

        table = macos_keychain.KeychainDatabaseTable()
        with self.assertRaisesRegex(errors.ParseError, "Invalid record data size: -14"):
            parser._ReadRecord({1: table}, io.BytesIO(record_data), 0, 1)
        self.assertEqual(table.records, [])

        attribute_offsets = struct.pack(">6I", 0, 0, 0, 0, 0, 0)
        with self.assertRaisesRegex(
            errors.ParseError, "Invalid schema attributes data size: -38"
        ):
            parser._ReadRecordSchemaAttributes(
                {}, io.BytesIO(record_data + attribute_offsets), 0
            )

    def testReadRecordSchemaAttributesWithoutName(self):
        """Tests _ReadRecordSchemaAttributes without an attribute name value."""
        parser = macos_keychain.KeychainParser()
        schema_attributes_type = parser._RECORD_TYPE_CSSM_DL_DB_SCHEMA_ATTRIBUTES

        # Record header and offsets of the relation identifier, attribute identifier
        # and attribute data type values.
        header_data = struct.pack(">6I", 60, 1, 0, 0, 0, 0)
        offsets_data = struct.pack(">6I", 49, 53, 0, 0, 0, 57)

        # The attribute identifier is used as the name, here "abcd".
        values_data = struct.pack(">3I", 10, 0x61626364, 1)
        tables = {
            10: macos_keychain.KeychainDatabaseTable(),
            schema_attributes_type: macos_keychain.KeychainDatabaseTable(),
        }
        parser._ReadRecordSchemaAttributes(
            tables, io.BytesIO(header_data + offsets_data + values_data), 0
        )
        self.assertEqual(tables[10].columns[0].attribute_name, "abcd")

        values_data = struct.pack(">3I", 10, 0xFFFFFFFF, 1)
        with self.assertRaisesRegex(errors.ParseError, "attribute name as ASCII"):
            parser._ReadRecordSchemaAttributes(
                tables, io.BytesIO(header_data + offsets_data + values_data), 0
            )
        self.assertEqual(len(tables[10].columns), 1)

    def testReadRecordSchemaInformationWithUnsupportedName(self):
        """Tests _ReadRecordSchemaInformation with a name that is not ASCII."""
        parser = macos_keychain.KeychainParser()

        header_data = struct.pack(">6I", 48, 1, 0, 0, 0, 0)
        offsets_data = struct.pack(">2I", 0x21, 0x25)
        values_data = struct.pack(">2I", 10, 4) + b"\xff\xfe\xff\xfe"

        tables = {}
        with self.assertRaisesRegex(errors.ParseError, "relation name as ASCII"):
            parser._ReadRecordSchemaInformation(
                tables, io.BytesIO(header_data + offsets_data + values_data), 0
            )
        self.assertEqual(tables, {})

    def testParseFileObjectWithInvalidTablesArray(self):
        """Tests ParseFileObject with a tables array that cannot be read."""
        parser = macos_keychain.KeychainParser()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        # File header with a tables array offset beyond the end of the file.
        header_data = b"kych" + struct.pack(">HHIII", 1, 0, 16, 1024, 0)
        parser.ParseFileObject(parser_mediator, io.BytesIO(header_data))

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 1)

        warning = storage_writer.GetAttributeContainerByIndex("extraction_warning", 0)
        self.assertTrue(
            warning.message.startswith("Unable to parse keychain tables array")
        )

    def testParseFileObjectWithUnsupportedRecords(self):
        """Tests ParseFileObject with unsupported password records and abort."""

        class _TestKeychainParser(macos_keychain.KeychainParser):
            """Keychain parser that returns password tables without keys."""

            def _ReadFileHeader(self, file_object):
                """Reads a file header."""
                return types.SimpleNamespace(tables_array_offset=0)

            def _ReadTablesArray(self, file_object, tables_array_offset):
                """Reads the tables array."""
                tables = {}
                for record_type in (
                    self._RECORD_TYPE_APPLICATION_PASSWORD,
                    self._RECORD_TYPE_INTERNET_PASSWORD,
                ):
                    table = macos_keychain.KeychainDatabaseTable()
                    table.records = [{}]
                    tables[record_type] = table

                return tables

        parser = _TestKeychainParser()

        for abort, expected_number_of_warnings in ((False, 2), (True, 0)):
            storage_writer = self._CreateStorageWriter()
            parser_mediator = self._CreateParserMediator(storage_writer)
            if abort:
                parser_mediator.SignalAbort()

            parser.ParseFileObject(parser_mediator, io.BytesIO(b""))

            warning_messages = [
                warning.message
                for warning in storage_writer.GetAttributeContainers(
                    "extraction_warning"
                )
            ]
            self.assertEqual(len(warning_messages), expected_number_of_warnings)
            if not abort:
                self.assertIn("application password record", warning_messages[0])
                self.assertIn("Internet password record", warning_messages[1])

    def testParseInternetPasswordRecordWithoutProtocol(self):
        """Tests _ParseInternetPasswordRecord without a protocol value."""
        parser = macos_keychain.KeychainParser()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        record = {"_key_": b"ssgp1234", "srvr": b"example.com"}
        parser._ParseInternetPasswordRecord(parser_mediator, record)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.assertIsNone(event_data.protocol)
        self.assertEqual(event_data.where, "example.com")


if __name__ == "__main__":
    unittest.main()
