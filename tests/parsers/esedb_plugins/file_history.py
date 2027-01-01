#!/usr/bin/env python3
"""Tests for the File History ESE database file."""

import unittest

from plaso.parsers import esedb
from plaso.parsers.esedb_plugins import file_history

from tests.parsers.esedb_plugins import test_lib


class _TestRecord:
    """ESE database record for testing."""

    # pylint: disable=invalid-name

    def __init__(self, values):
        """Initializes a record.

        Args:
          values (list[object]): values of the record, where a value that is an
              exception is raised when it is retrieved.
        """
        self.values = values

    def get_number_of_values(self):
        """Retrieves the number of values.

        Returns:
          int: number of values.
        """
        return len(self.values)


class _TestTable:
    """ESE database table for testing."""

    def __init__(self, name, records):
        """Initializes a table.

        Args:
          name (str): name of the table.
          records (list[_TestRecord]): records of the table.
        """
        self.name = name
        self.records = records


class _TestFileHistoryESEDBPlugin(file_history.FileHistoryESEDBPlugin):
    """File History ESE database plugin that reads values of test records."""

    def _GetRecordValue(self, record, value_entry):
        """Retrieves a specific value from the record.

        Args:
          record (_TestRecord): record.
          value_entry (int): index of the value.

        Returns:
          object: value.

        Raises:
          Exception: if the value is an exception.
        """
        value = record.values[value_entry]
        if isinstance(value, Exception):
            raise value
        return value


class FileHistoryESEDBPluginTest(test_lib.ESEDBPluginTestCase):
    """Tests for the File History ESE database plugin."""

    # pylint: disable=protected-access

    def testProcess(self):
        """Tests the Process function."""
        plugin = file_history.FileHistoryESEDBPlugin()
        storage_writer = self._ParseESEDBFileWithPlugin(["Catalog1.edb"], plugin)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 1373)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "creation_time": "2013-09-02T20:02:25.6957745+00:00",
            "data_type": "windows:file_history:namespace",
            "file_attribute": 16,
            "identifier": 356,
            "modification_time": "2013-10-12T17:34:36.6885806+00:00",
            "original_filename": "?UP\\Favorites\\Links\\Lenovo",
            "parent_identifier": 230,
            "usn_number": 9251162904,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 355)
        self.CheckEventData(event_data, expected_event_values)

    def testGetDictFromStringsTable(self):
        """Tests the _GetDictFromStringsTable function."""
        plugin = _TestFileHistoryESEDBPlugin()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        self.assertEqual(plugin._GetDictFromStringsTable(parser_mediator, None), {})

        table = _TestTable(
            "string",
            [
                _TestRecord([1]),
                _TestRecord([2, "second"]),
                _TestRecord([3, ValueError("unsupported value")]),
                _TestRecord([None, "fourth"]),
                _TestRecord([5, "fifth"]),
            ],
        )
        strings = plugin._GetDictFromStringsTable(parser_mediator, table)
        self.assertEqual(strings, {2: "second", 5: "fifth"})

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 1)

        warning = storage_writer.GetAttributeContainerByIndex("extraction_warning", 0)
        self.assertEqual(
            warning.message,
            "Unable to read string table record with error: unsupported value",
        )

        parser_mediator.SignalAbort()
        self.assertEqual(plugin._GetDictFromStringsTable(parser_mediator, table), {})

    def testParseNameSpaceErrorsAndAbort(self):
        """Tests the ParseNameSpace function with missing values and abort."""
        plugin = _TestFileHistoryESEDBPlugin()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        table = _TestTable("namespace", [_TestRecord([1, "first"])])

        with self.assertRaisesRegex(ValueError, "Missing database value"):
            plugin.ParseNameSpace(parser_mediator, table=table)

        with self.assertRaisesRegex(ValueError, "Missing table value"):
            plugin.ParseNameSpace(parser_mediator, database=object())

        cache = esedb.ESEDBCache()
        cache.SetResults("strings", {})
        parser_mediator.SignalAbort()
        plugin.ParseNameSpace(
            parser_mediator, cache=cache, database=object(), table=table
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 0)


if __name__ == "__main__":
    unittest.main()
