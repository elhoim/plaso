#!/usr/bin/env python3
"""Tests for the Microsoft Internet Explorer WebCache database."""

import unittest

import pyesedb

from plaso.parsers import mediator as parsers_mediator
from plaso.parsers.esedb_plugins import msie_webcache

from tests.parsers.esedb_plugins import test_lib


class _FakeTable:
    """Fake ESEDB table for testing."""

    def __init__(self, name, records):
        """Initializes a fake ESEDB table."""
        self.name = name
        self.records = records


class _FakeDatabase:
    """Fake ESEDatabase for testing."""

    def __init__(self, tables=None):
        """Initializes a fake ESE database."""
        self._tables = tables or {}

    def GetTableByName(self, table_name):
        """Retrieves a table by name."""
        return self._tables.get(table_name)


class _TestMsieWebCacheESEDBPlugin(msie_webcache.MsieWebCacheESEDBPlugin):
    """MSIE WebCache ESEDB plugin with injectable record values for testing."""

    def __init__(self, record_results):
        """Initializes a test MSIE WebCache ESEDB plugin."""
        super().__init__()
        self._record_results = iter(record_results)

    # pylint: disable=unused-argument
    def _GetRecordValues(
        self, parser_mediator, table_name, record_index, record, value_mappings=None
    ):
        """Returns the next configured record value or raises an exception."""
        result = next(self._record_results)
        if isinstance(result, Exception):
            raise result
        return result


class TestESEDBRecord:
    """ESE database record for testing.

    Attributes:
      number_of_values (int): number of values.
    """

    def __init__(self, values):
        """Initializes an ESE database record.

        Args:
          values (list[tuple[str, int, object]]): name, column type and data per value.
        """
        super().__init__()
        self._values = values
        self.number_of_values = len(values)

    # pylint: disable=invalid-name,missing-function-docstring,unused-argument

    def get_column_name(self, value_entry):
        return self._values[value_entry][0]

    def get_column_type(self, value_entry):
        return self._values[value_entry][1]

    def get_value_data(self, value_entry):
        return self._values[value_entry][2]

    def get_value_data_as_integer(self, value_entry):
        return self._values[value_entry][2]

    def get_value_data_as_string(self, value_entry):
        return self._values[value_entry][2]

    def is_long_value(self, value_entry):
        return False

    def is_multi_value(self, value_entry):
        return False


class TestESEDBTable:
    """ESE database table for testing.

    Attributes:
      name (str): name of the table.
      records (list[TestESEDBRecord]): records.
    """

    def __init__(self, name, records):
        """Initializes an ESE database table.

        Args:
          name (str): name of the table.
          records (list[TestESEDBRecord]): records.
        """
        super().__init__()
        self.name = name
        self.records = records


class MsieWebCacheESEDBPluginTest(test_lib.ESEDBPluginTestCase):
    """Tests for the MSIE WebCache ESE database plugin."""

    # pylint: disable=protected-access

    def testConvertHeadersValues(self):
        """Tests the _ConvertHeadersValues function."""
        plugin = msie_webcache.MsieWebCacheESEDBPlugin()

        binary_value = (
            b"HTTP/1.1 200 OK\r\nContent-Type: image/png\r\n"
            b"X-Content-Type-Options: nosniff\r\nContent-Length: 2759\r\n"
            b"X-XSS-Protection: 1; mode=block\r\n"
            b"Alternate-Protocol: 80:quic\r\n\r\n"
        )

        expected_headers_value = (
            "[HTTP/1.1 200 OK; Content-Type: image/png; "
            "X-Content-Type-Options: nosniff; Content-Length: 2759; "
            "X-XSS-Protection: 1; mode=block; "
            "Alternate-Protocol: 80:quic]"
        )

        headers_value = plugin._ConvertHeadersValues(binary_value)
        self.assertEqual(headers_value, expected_headers_value)

    def _CreateCookieRecord(self, name, value):
        """Creates a CookieEntryEx_# table record for testing.

        Args:
          name (bytes): cookie name.
          value (bytes): cookie value or None if not set.

        Returns:
          TestESEDBRecord: record.
        """
        return TestESEDBRecord(
            [
                ("EntryId", pyesedb.column_types.CURRENCY, 1),
                ("Flags", pyesedb.column_types.INTEGER_32BIT_UNSIGNED, 0x00080400),
                ("Expires", pyesedb.column_types.CURRENCY, 0x01D7F2BF25E0E114),
                ("LastModified", pyesedb.column_types.CURRENCY, 0x01D5B45309E9A114),
                ("RDomain", pyesedb.column_types.LARGE_TEXT, "com.example.www"),
                ("Name", pyesedb.column_types.LARGE_BINARY_DATA, name),
                ("Value", pyesedb.column_types.LARGE_BINARY_DATA, value),
            ]
        )

    def testParseCookieExTable(self):
        """Tests the _ParseCookieExTable function."""
        plugin = msie_webcache.MsieWebCacheESEDBPlugin()

        parser_mediator = parsers_mediator.ParserMediator()
        storage_writer = self._CreateStorageWriter()
        parser_mediator.SetStorageWriter(storage_writer)

        table = TestESEDBTable(
            "CookieEntryEx_1",
            [
                self._CreateCookieRecord(
                    b"__utma\x00",
                    b"137167072.1215918423.1383170166.1383170166.1383170166.1\x00",
                ),
                self._CreateCookieRecord(b"__utma\x00", None),
                self._CreateCookieRecord(b"MUID\x00", b"2DC1BE1993996B79\x00"),
            ],
        )
        plugin._ParseCookieExTable(parser_mediator, table)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 4)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "cookie_name": "__utma",
            "cookie_value": "137167072.1215918423.1383170166.1383170166.1383170166.1",
            "data_type": "msie:webcache:cookie",
            "request_domain": "com.example.www",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

        expected_event_values = {
            "cookie_name": "__utma",
            "data_type": "cookie:google:analytics:utma",
            "domain_hash": "137167072",
            "sessions": 1,
            "url": "com.example.www",
            "visited_times": [
                "2013-10-30T21:56:06+00:00",
                "2013-10-30T21:56:06+00:00",
                "2013-10-30T21:56:06+00:00",
            ],
            "visitor_identifier": "1215918423",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 1)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessOnDatabaseWithPartitionsTable(self):
        """Tests the Process function on database with a Partitions table."""
        plugin = msie_webcache.MsieWebCacheESEDBPlugin()
        storage_writer = self._ParseESEDBFileWithPlugin(["WebCacheV01.dat"], plugin)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 341)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "access_time": "2014-05-12T07:30:25.4861987+00:00",
            "container_identifier": 1,
            "data_type": "msie:webcache:containers",
            "directory": (
                "C:\\Users\\test\\AppData\\Local\\Microsoft\\Windows\\"
                "INetCache\\IE\\"
            ),
            "name": "Content",
            "set_identifier": 0,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessOnDatabaseWithPartitionsExTable(self):
        """Tests the Process function on database with a PartitionsEx table."""
        plugin = msie_webcache.MsieWebCacheESEDBPlugin()
        storage_writer = self._ParseESEDBFileWithPlugin(
            ["PartitionsEx-WebCacheV01.dat"], plugin
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 1143)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 3)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "access_count": 5,
            "cache_identifier": 0,
            "cached_file_size": 726,
            "cached_filename": "b83d57c0[1].svg",
            "container_identifier": 14,
            "data_type": "msie:webcache:container",
            "entry_identifier": 63,
            "modification_time": "2019-03-20T17:22:14.0000000+00:00",
            "response_headers": (
                "[HTTP/1.1 200; content-length: 726; content-type: image/svg+xml; "
                "x-cache: TCP_HIT; x-msedge-ref: Ref A: 3CD5FCBC8EAD4E0A80FA41A62"
                "FBC8CCC Ref B: PRAEDGE0910 Ref C: 2019-12-16T20:55:28Z; date: "
                "Mon, 16 Dec 2019 20:55:28 GMT]"
            ),
            "synchronization_count": 0,
            "url": "https://www.bing.com/rs/3R/kD/ic/878ca0cd/b83d57c0.svg",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 211)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessOnDatabaseWithCookiesExTable(self):
        """Tests the Process function on database with a CookiesEx table."""
        plugin = msie_webcache.MsieWebCacheESEDBPlugin()
        storage_writer = self._ParseESEDBFileWithPlugin(
            ["WebCacheV01_cookies.dat"], plugin
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 230)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "cookie_hash": "5b4342ed6e2b0ae16f7e2c4c",
            "cookie_name": "abid",
            "cookie_value": "fcc450d1-8674-1bd3-4074-a240cff5c5b1",
            "cookie_value_raw": (
                "66636334353064312d383637342d316264332d343037342d6132343063666"
                "6356335623100"
            ),
            "data_type": "msie:webcache:cookie",
            "entry_identifier": 13,
            "flags": 0x80082401,
            "request_domain": "com.associates-amazon",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 69)
        self.CheckEventData(event_data, expected_event_values)

    def testHelperAndErrorPaths(self):
        """Tests helper methods, abort handling, and error branches."""
        plugin = msie_webcache.MsieWebCacheESEDBPlugin()

        self.assertIsNone(plugin._ConvertHeadersValues(None))

        infinite_dt = plugin._GetDateTimeValue(
            {"ExpiryTime": 0x7FFFFFFFFFFFFFFF}, "ExpiryTime"
        )
        self.assertEqual(infinite_dt.CopyToDateTimeString(), "Infinite")

        self.assertIsNone(plugin._CookieHexToAscii(b"\xff\xfe"))
        self.assertIsNone(plugin._CookieHexToAscii(None))
        self.assertIsNone(plugin.GetRawCookieValue({}, "CookieHash"))

        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)
        fake_db = _FakeDatabase()
        empty_table = _FakeTable("Empty", [object()])

        # Missing database or table raises ValueError.
        for method in (
            plugin.ParseContainersTable,
            plugin.ParseLeakFilesTable,
            plugin.ParsePartitionsTable,
        ):
            with self.assertRaises(ValueError):
                method(parser_mediator, database=None, table=empty_table)
            with self.assertRaises(ValueError):
                method(parser_mediator, database=fake_db, table=None)

        # Test abort breaks out of loops in all table parsers.
        parser_mediator.SignalAbort()
        plugin._ParseContainerTable(parser_mediator, empty_table, "Content")
        plugin._ParseCookieExTable(parser_mediator, empty_table)
        plugin.ParseContainersTable(
            parser_mediator, database=fake_db, table=empty_table
        )
        plugin.ParseLeakFilesTable(parser_mediator, database=fake_db, table=empty_table)
        plugin.ParsePartitionsTable(
            parser_mediator, database=fake_db, table=empty_table
        )
        self.assertEqual(storage_writer.GetNumberOfAttributeContainers("event_data"), 0)

    def testParseContainerAndCookieTableEdgeCases(self):
        """Tests _ParseContainerTable, _ParseCookieExTable, and ParseContainersTable."""
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        # _ParseContainerTable: UnicodeDecodeError, control-char URL, non-str headers.
        container_table = _FakeTable("Container_1", [object(), object()])
        record_results = [
            UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad"),
            (
                {
                    "Url": "\x01binary",
                    "RequestHeaders": b"raw",
                    "ResponseHeaders": 123,
                },
                False,
            ),
        ]
        plugin = _TestMsieWebCacheESEDBPlugin(record_results)
        plugin._ParseContainerTable(parser_mediator, container_table, "MSHist012014")

        self.assertEqual(
            storage_writer.GetNumberOfAttributeContainers("extraction_warning"), 1
        )
        self.assertEqual(storage_writer.GetNumberOfAttributeContainers("event_data"), 1)
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.assertIsNone(event_data.url)
        self.assertIsNone(event_data.request_headers)
        self.assertIsNone(event_data.response_headers)

        # _ParseCookieExTable: UnicodeDecodeError produces warning.
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)
        cookie_table = _FakeTable("CookieEntryEx_1", [object()])
        plugin = _TestMsieWebCacheESEDBPlugin(
            [UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad")]
        )
        plugin._ParseCookieExTable(parser_mediator, cookie_table)
        self.assertEqual(
            storage_writer.GetNumberOfAttributeContainers("extraction_warning"), 1
        )

        # ParseContainersTable: record without ContainerId/Name skips lookups.
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)
        containers_table = _FakeTable("Containers", [object()])
        plugin = _TestMsieWebCacheESEDBPlugin([({"ContainerId": None}, False)])
        plugin.ParseContainersTable(
            parser_mediator, database=_FakeDatabase(), table=containers_table
        )
        self.assertEqual(storage_writer.GetNumberOfAttributeContainers("event_data"), 1)


if __name__ == "__main__":
    unittest.main()
