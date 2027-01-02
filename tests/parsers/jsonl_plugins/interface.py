#!/usr/bin/env python3
"""Tests for the JSON-L parser plugin interface."""

import unittest

from plaso.lib import errors
from plaso.parsers.jsonl_plugins import interface

from tests.parsers.jsonl_plugins import test_lib


class TestJSONLPlugin(interface.JSONLPlugin):
    """JSON-L parser plugin for testing.

    Attributes:
      records (list[dict[str, object]]): parsed records.
    """

    NAME = "test_jsonl"
    DATA_FORMAT = "Test JSON-L file"

    def __init__(self):
        """Initializes a JSON-L parser plugin."""
        super().__init__()
        self.records = []

    def _ParseRecord(self, parser_mediator, json_dict):
        """Parses a JSON-L log record.

        Args:
          parser_mediator (ParserMediator): mediates interactions between parsers
              and other components, such as storage and dfVFS.
          json_dict (dict): JSON dictionary of the log record.

        Raises:
          ParseError: if the record is marked as unsupported.
        """
        if json_dict.get("unsupported"):
            raise errors.ParseError("unsupported record")

        self.records.append(json_dict)

    def CheckRequiredFormat(self, json_dict):
        """Check if the log record has the minimal structure required by the plugin.

        Args:
          json_dict (dict): JSON dictionary of the log record.

        Returns:
          bool: True if this is the correct parser, False otherwise.
        """
        return True


class JSONLPluginTest(test_lib.JSONLPluginTestCase):
    """Tests for the JSON-L parser plugin interface."""

    # pylint: disable=protected-access

    def _ProcessData(self, plugin, data, abort=False):
        """Processes JSON-L data with a plugin.

        Args:
          plugin (JSONLPlugin): JSON-L log file plugin.
          data (bytes): JSON-L data.
          abort (Optional[bool]): True if parsing should be aborted.

        Returns:
          list[str]: messages of the extraction warnings.
        """
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)
        if abort:
            parser_mediator.SignalAbort()

        file_object = self._CreateFileObject("test.jsonl", data)
        plugin.Process(parser_mediator, file_object=file_object)

        return [
            warning.message
            for warning in storage_writer.GetAttributeContainers("extraction_warning")
        ]

    def testParseISO8601DateTimeString(self):
        """Tests the _ParseISO8601DateTimeString function."""
        plugin = TestJSONLPlugin()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        json_dict = {"time": "2022-02-09T03:04:54Z", "empty": ""}
        date_time, corrupted = plugin._ParseISO8601DateTimeString(
            parser_mediator, json_dict, "time"
        )
        self.assertEqual(
            date_time.CopyToDateTimeStringISO8601(), "2022-02-09T03:04:54.000000+00:00"
        )
        self.assertFalse(corrupted)

        for name in ("empty", "missing"):
            result = plugin._ParseISO8601DateTimeString(
                parser_mediator, json_dict, name
            )
            self.assertEqual(result, (None, False))

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        for value in (1600000000, "yesterday"):
            result = plugin._ParseISO8601DateTimeString(
                parser_mediator, {"time": value}, "time"
            )
            self.assertEqual(result, (None, True))

        warning_messages = [
            warning.message
            for warning in storage_writer.GetAttributeContainers("extraction_warning")
        ]
        self.assertEqual(len(warning_messages), 2)
        self.assertEqual(
            warning_messages[0],
            "Unable to parse value: time ISO8601 string: 1600000000 with error: "
            "unsupported value type",
        )
        self.assertTrue(
            warning_messages[1].startswith(
                "Unable to parse value: time ISO8601 string: yesterday with error: "
            )
        )

    def testProcess(self):
        """Tests the Process function."""
        plugin = TestJSONLPlugin()
        warning_messages = self._ProcessData(
            plugin, b'{"a": 1}\n\n{"unsupported": 1}\n{"b": 2}\n'
        )
        self.assertEqual(plugin.records, [{"a": 1}, {"b": 2}])
        self.assertEqual(
            warning_messages,
            ["unable to parse record: 3 with error: unsupported record"],
        )

    def testProcessWithUnsupportedEncoding(self):
        """Tests the Process function with data that is not UTF-8."""
        plugin = TestJSONLPlugin()
        warning_messages = self._ProcessData(plugin, b'{"a": "\xff"}\n{"b": 2}\n')
        self.assertEqual(plugin.records, [])
        self.assertEqual(len(warning_messages), 1)
        self.assertRegex(
            warning_messages[0],
            r"^unable to read and decode log line at offset: \d+ with error: .*0xff",
        )

    def testProcessWithAbort(self):
        """Tests the Process function when parsing is aborted."""
        plugin = TestJSONLPlugin()
        warning_messages = self._ProcessData(plugin, b'{"a": 1}\n', abort=True)
        self.assertEqual(plugin.records, [])
        self.assertEqual(warning_messages, [])


if __name__ == "__main__":
    unittest.main()
