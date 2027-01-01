#!/usr/bin/env python3
"""Tests for the parsers and plugins interface classes."""

import unittest

from plaso.lib import errors
from plaso.parsers import interface
from plaso.parsers import plugins

from tests.parsers import test_lib


class TestParserWithPlugins(interface.BaseParser):
    """Test parser with plugins."""

    NAME = "test_parser_with_plugins"
    DATA_FORMAT = "Test parser with plugins"

    _plugin_classes = {}


class TestPlugin(plugins.BasePlugin):
    """Test plugin."""

    NAME = "test_plugin"
    DATA_FORMAT = "Test plugin"


class BaseParserTest(test_lib.ParserTestCase):
    """Tests for the parser interface."""

    # pylint: disable=protected-access

    def testEnablePlugins(self):
        """Tests the EnablePlugins function."""
        parser = interface.BaseParser()

        parser.EnablePlugins([])
        self.assertEqual(len(parser._plugins_per_name), 0)

        parser.EnablePlugins(parser.ALL_PLUGINS)
        self.assertEqual(len(parser._plugins_per_name), 0)

    def testGetPluginNames(self):
        """Tests the GetPluginNames function."""
        plugin_names = TestParserWithPlugins.GetPluginNames()
        self.assertEqual(plugin_names, [])

        TestParserWithPlugins.RegisterPlugin(TestPlugin)

        try:
            plugin_names = TestParserWithPlugins.GetPluginNames()
            self.assertEqual(plugin_names, ["test_plugin"])

        finally:
            TestParserWithPlugins.DeregisterPlugin(TestPlugin)

    def testGetPluginObjectByName(self):
        """Tests the GetPluginObjectByName function."""
        TestParserWithPlugins.RegisterPlugin(TestPlugin)

        try:
            plugin = TestParserWithPlugins.GetPluginObjectByName("test_plugin")
            self.assertIsInstance(plugin, TestPlugin)

            plugin = TestParserWithPlugins.GetPluginObjectByName("bogus")
            self.assertIsNone(plugin)

        finally:
            TestParserWithPlugins.DeregisterPlugin(TestPlugin)

    def testGetPlugins(self):
        """Tests the GetPlugins function."""
        plugin_tuples = list(TestParserWithPlugins.GetPlugins())
        self.assertEqual(plugin_tuples, [])

        TestParserWithPlugins.RegisterPlugin(TestPlugin)

        try:
            plugin_tuples = list(TestParserWithPlugins.GetPlugins())
            self.assertEqual(plugin_tuples, [("test_plugin", TestPlugin)])

        finally:
            TestParserWithPlugins.DeregisterPlugin(TestPlugin)

    def testInitialize(self):
        """Tests the initialization."""
        parser = interface.BaseParser()

        self.assertIsNotNone(parser)
        self.assertIsNone(parser._default_plugin)
        self.assertEqual(parser._plugins_per_name, {})

    def testSupportsPlugins(self):
        """Tests the SupportsPlugins function."""
        self.assertFalse(interface.BaseParser.SupportsPlugins())
        self.assertTrue(TestParserWithPlugins.SupportsPlugins())

    # The DeregisterPlugin and RegisterPlugin functions are tested in manager.py

    def testParseBaseParsersWithoutInput(self):
        """Tests the file entry filter and parsers without input."""
        file_entry_filter = interface.FileNameFileEntryFilter("test")
        self.assertFalse(file_entry_filter.Match(None))

        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        with self.assertRaisesRegex(errors.WrongParser, "Invalid file entry"):
            interface.FileEntryParser().Parse(parser_mediator)

        with self.assertRaisesRegex(errors.WrongParser, "Invalid file object"):
            interface.FileObjectParser().Parse(parser_mediator, None)

        self.assertEqual(parser_mediator.GetParserChain(), "")

    def testDeregisterPluginThatIsNotRegistered(self):
        """Tests the DeregisterPlugin function with a plugin that is not set."""
        with self.assertRaisesRegex(KeyError, "Plugin class not set"):
            TestParserWithPlugins.DeregisterPlugin(TestPlugin)

        self.assertEqual(TestParserWithPlugins.GetPluginNames(), [])

    def testParseWithUnsupportedFileSize(self):
        """Tests the FileObjectParser.Parse function with unsupported file sizes."""

        class _TestFileObjectParser(interface.FileObjectParser):
            """File-like object parser that records the parsed files."""

            NAME = "test_file_object_parser"

            _MAXIMUM_FILE_SIZE = 8
            _MINIMUM_FILE_SIZE = 4

            def __init__(self):
                """Initializes a parser."""
                super().__init__()
                self.parsed_sizes = []

            def ParseFileObject(self, parser_mediator, file_object):
                """Records the size of the file-like object."""
                self.parsed_sizes.append(file_object.get_size())

        parser = _TestFileObjectParser()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        test_cases = [
            (3, "File size: 3 too small, minimum: 4"),
            (9, "File size: 9 too large, maximum: 8"),
        ]
        for file_size, error_message in test_cases:
            file_object = self._CreateFileObject("test", b"a" * file_size)
            with self.assertRaisesRegex(errors.WrongParser, error_message):
                parser.Parse(parser_mediator, file_object)

        # Empty files are skipped and the limits are supported sizes.
        for file_size in (0, 4, 8):
            file_object = self._CreateFileObject("test", b"a" * file_size)
            parser.Parse(parser_mediator, file_object)

        self.assertEqual(parser.parsed_sizes, [4, 8])


if __name__ == "__main__":
    unittest.main()
