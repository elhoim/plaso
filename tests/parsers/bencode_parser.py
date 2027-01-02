#!/usr/bin/env python3
"""Tests for the Bencode file parser."""

import types
import unittest

from plaso.lib import errors
from plaso.parsers import bencode_parser
from plaso.parsers import bencode_plugins  # pylint: disable=unused-import
from plaso.parsers.bencode_plugins import interface as bencode_interface

from tests.parsers import test_lib


class BencodeTest(test_lib.ParserTestCase):
    """Tests for the Bencode file parser."""

    # pylint: disable=protected-access

    def testEnablePlugins(self):
        """Tests the EnablePlugins function."""
        parser = bencode_parser.BencodeParser()

        number_of_plugins = len(parser._plugin_classes)

        parser.EnablePlugins([])
        self.assertEqual(len(parser._plugins_per_name), 0)

        parser.EnablePlugins(parser.ALL_PLUGINS)
        self.assertEqual(len(parser._plugins_per_name), number_of_plugins)

        parser.EnablePlugins(["bencode_transmission"])
        self.assertEqual(len(parser._plugins_per_name), 1)

    def testBencodeValuesAndFile(self):
        """Tests BencodeValues and BencodeFile parsing and error handling."""
        bencode_file = bencode_parser.BencodeFile()

        file_object = self._CreateFileObject(
            "valid.bencode", b"d3:key5:value4:listli1e3:twoe4:timei1600000000ee"
        )
        bencode_file.Open(file_object)
        self.assertEqual(bencode_file.keys, {"key", "list", "time"})
        bencode_values = bencode_file.GetValues()
        self.assertEqual(bencode_values.GetDecodedValue("key"), "value")
        self.assertEqual(bencode_values.GetDecodedValue("list"), [1, "two"])
        self.assertIsNone(bencode_values.GetDecodedValue("missing"))
        self.assertIsNotNone(bencode_values.GetDateTimeValue("time"))
        self.assertIsNone(bencode_values.GetDateTimeValue("key"))
        self.assertEqual(
            dict(bencode_values.GetValues()),
            {"key": "value", "list": [1, "two"], "time": 1600000000},
        )
        bencode_file.Close()

        # Opening non-bencode data raises OSError.
        invalid_file = bencode_parser.BencodeFile()
        with self.assertRaises(OSError):
            invalid_file.Open(self._CreateFileObject("invalid.bin", b"not bencode"))

        # Parsing non-bencode data via BencodeParser raises WrongParser.
        parser = bencode_parser.BencodeParser()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)
        with self.assertRaises(errors.WrongParser):
            parser.ParseFileObject(
                parser_mediator, self._CreateFileObject("invalid.bin", b"not bencode")
            )

    def testBencodeValuesWithByteStrings(self):
        """Tests BencodeValues with names and values stored as bytes."""
        bencode_values = bencode_parser.BencodeValues(
            {b"name": b"value\xff", b"k\xff": 1}
        )

        self.assertEqual(bencode_values.GetDecodedValue("name"), "value\\xff")
        self.assertEqual(
            list(bencode_values.GetValues()),
            [("name", b"value\xff"), ("k\\xff", 1)],
        )

    def testBencodeFileOpenErrors(self):
        """Tests the BencodeFile.Open function with unsupported data."""
        bencode_file = bencode_parser.BencodeFile()

        with self.assertRaisesRegex(ValueError, "Missing file object"):
            bencode_file.Open(None)

        file_object = self._CreateFileObject("list.bencode", b"li1ee")
        with self.assertRaisesRegex(OSError, "not a dictionary"):
            bencode_file.Open(file_object)

    def testBencodeFileOpenWithByteKeys(self):
        """Tests the BencodeFile.Open function with keys decoded as bytes."""

        def _ReadWithByteKeys(unused_file_object):
            """Reads a dictionary with keys as bytes, as bencode 3.0.1 does."""
            return {b"name": 1, b"k\xff": 2}

        bencode_file = bencode_parser.BencodeFile()
        file_object = self._CreateFileObject("bytes.bencode", b"de")

        original_bread = bencode_parser.bencode.bread
        bencode_parser.bencode.bread = _ReadWithByteKeys
        try:
            bencode_file.Open(file_object)
        finally:
            bencode_parser.bencode.bread = original_bread

        self.assertEqual(bencode_file.keys, {"name", "k\\xff"})

    def testParseFileObjectWithUnsupportedFile(self):
        """Tests the ParseFileObject function with unsupported files."""

        class _TestBencodeParser(bencode_parser.BencodeParser):
            """Bencode parser with a small maximum file size."""

            _MAXIMUM_FILE_SIZE = 8

        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(
            storage_writer,
            file_entry=types.SimpleNamespace(name="test.bencode", path_spec=None),
        )

        file_object = self._CreateFileObject("large.bencode", b"d1:ai10ee")
        parser = _TestBencodeParser()
        with self.assertRaisesRegex(errors.WrongParser, "9 exceeds maximum"):
            parser.ParseFileObject(parser_mediator, file_object)

        # A file of the maximum size is supported.
        parser._plugins_per_name = {}
        file_object = self._CreateFileObject("maximum.bencode", b"d1:ai1ee")
        parser.ParseFileObject(parser_mediator, file_object)

        file_object = self._CreateFileObject("truncated.bencode", b"d1:a")
        parser = bencode_parser.BencodeParser()
        with self.assertRaisesRegex(errors.WrongParser, "unable to parse file"):
            parser.ParseFileObject(parser_mediator, file_object)

    def testParseFileObjectWithFailingPluginAndAbort(self):
        """Tests the ParseFileObject function with a failing plugin and abort."""

        class _TestPlugin(bencode_interface.BencodePlugin):
            """Bencode plugin that fails."""

            NAME = "bencode_test"
            _BENCODE_KEYS = frozenset(["a"])

            def Process(self, parser_mediator, bencode_file=None, **kwargs):
                """Raises ValueError."""
                raise ValueError("process failed")

        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(
            storage_writer,
            file_entry=types.SimpleNamespace(name="test.bencode", path_spec=None),
        )

        parser = bencode_parser.BencodeParser()
        parser._plugins_per_name = {"bencode_test": _TestPlugin()}

        file_object = self._CreateFileObject("test.bencode", b"d1:ai1ee")
        parser.ParseFileObject(parser_mediator, file_object)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 1)

        warning = storage_writer.GetAttributeContainerByIndex("extraction_warning", 0)
        self.assertEqual(
            warning.message,
            "plugin: bencode_test unable to parse Bencode file with error: "
            "process failed",
        )

        parser_mediator.SignalAbort()
        file_object.seek(0)
        parser.ParseFileObject(parser_mediator, file_object)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 1)

    def testCheckRequiredKeysWithoutKeys(self):
        """Tests the CheckRequiredKeys function of a plugin without keys."""

        class _TestPlugin(bencode_interface.BencodePlugin):
            """Bencode plugin without required keys."""

            _BENCODE_KEYS = frozenset()

            def Process(self, parser_mediator, bencode_file=None, **kwargs):
                """Does nothing."""

        bencode_file = bencode_parser.BencodeFile()
        bencode_file.Open(self._CreateFileObject("test.bencode", b"d1:ai1ee"))

        plugin = _TestPlugin()
        self.assertFalse(plugin.CheckRequiredKeys(bencode_file))


if __name__ == "__main__":
    unittest.main()
