#!/usr/bin/env python3
"""Tests for the OLE Compound Files (OLECF) parser."""

import io
import types
import unittest

from plaso.containers import warnings
from plaso.parsers import olecf
from plaso.parsers import olecf_plugins  # pylint: disable=unused-import

from tests.parsers import test_lib


class OLECFParserTest(test_lib.ParserTestCase):
    """Tests for the OLE Compound Files (OLECF) parser."""

    # pylint: disable=protected-access

    def testEnablePlugins(self):
        """Tests the EnablePlugins function."""
        parser = olecf.OLECFParser()

        number_of_plugins = len(parser._plugin_classes)

        parser.EnablePlugins([])
        self.assertEqual(len(parser._plugins_per_name), 0)

        parser.EnablePlugins(parser.ALL_PLUGINS)
        # Extract 1 for the default plugin.
        self.assertEqual(len(parser._plugins_per_name), number_of_plugins - 1)

        parser.EnablePlugins(["olecf_document_summary"])
        self.assertEqual(len(parser._plugins_per_name), 1)

    def testParse(self):
        """Tests the Parse function."""
        parser = olecf.OLECFParser()
        storage_writer = self._ParseFile(["Document.doc"], parser)

        # OLE Compound File information:
        #     Version             : 3.62
        #     Sector size         : 512
        #     Short sector size   : 64

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 12)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "olecf:item",
            "modification_time": "2013-05-16T02:29:49.7850000+00:00",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 8)
        self.CheckEventData(event_data, expected_event_values)

        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        parser = olecf.OLECFParser()
        parser.ParseFileObject(parser_mediator, None)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 1)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        generator = storage_writer.GetAttributeContainers(
            warnings.ExtractionWarning.CONTAINER_TYPE
        )

        test_warnings = list(generator)
        test_warning = test_warnings[0]
        self.assertIsNotNone(test_warning)

        expected_message = (
            "unable to open file with error: pyolecf_file_open_file_object: "
        )
        self.assertTrue(test_warning.message.startswith(expected_message))

    def testParseWithFailingPluginsAndAbort(self):
        """Tests the Parse function with plugins that fail and with abort."""

        class _TestPlugin:
            """OLECF plugin that fails."""

            NAME = "test"
            REQUIRED_ITEMS = frozenset()

            def __init__(self):
                """Initializes a plugin."""
                self.number_of_calls = 0

            def UpdateChainAndProcess(self, unused_parser_mediator, **unused_kwargs):
                """Raises RuntimeError."""
                self.number_of_calls += 1
                raise RuntimeError("broken")

        test_file_path = self._GetTestFilePath(["Document.doc"])
        self._SkipIfPathNotExists(test_file_path)

        parser = olecf.OLECFParser()
        plugin = _TestPlugin()
        default_plugin = _TestPlugin()
        parser._plugins_per_name = {"test": plugin}
        parser._default_plugin = default_plugin

        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(
            storage_writer, file_entry=self._GetTestFileEntry(["Document.doc"])
        )

        with open(test_file_path, "rb") as file_object:
            parser.ParseFileObject(parser_mediator, file_object)

        messages = [
            warning.message
            for warning in storage_writer.GetAttributeContainers("extraction_warning")
        ]
        self.assertEqual(
            messages,
            [
                "plugin: test unable to parse OLECF file with error: broken",
                "plugin: olecf_default unable to parse OLECF file with error: broken",
            ],
        )

        parser_mediator.SignalAbort()
        with open(test_file_path, "rb") as file_object:
            parser.ParseFileObject(parser_mediator, file_object)

        self.assertEqual(plugin.number_of_calls, 1)
        self.assertEqual(default_plugin.number_of_calls, 1)

    def testParseWithoutRootItem(self):
        """Tests the ParseFileObject function on a file without a root item."""

        class _TestOLECFFile:
            """OLECF file without a root item."""

            # pylint: disable=invalid-name

            root_item = None
            is_closed = False
            instances = []

            def __init__(self):
                """Initializes a file."""
                self.instances.append(self)

            def close(self):
                """Closes the file."""
                self.is_closed = True

            def open_file_object(self, unused_file_object):
                """Opens the file."""

            def set_ascii_codepage(self, unused_codepage):
                """Sets the code page."""

        class _TestPlugin:
            """OLECF plugin that records if it was used."""

            NAME = "test"
            REQUIRED_ITEMS = frozenset()

            number_of_calls = 0

            def UpdateChainAndProcess(self, unused_parser_mediator, **unused_kwargs):
                """Counts the calls."""
                self.number_of_calls += 1

        parser = olecf.OLECFParser()
        plugin = _TestPlugin()
        parser._plugins_per_name = {"test": plugin}
        parser._default_plugin = plugin
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        original_pyolecf = olecf.pyolecf
        olecf.pyolecf = types.SimpleNamespace(file=_TestOLECFFile)
        try:
            parser.ParseFileObject(parser_mediator, io.BytesIO())
        finally:
            olecf.pyolecf = original_pyolecf

        self.assertEqual(plugin.number_of_calls, 0)
        self.assertTrue(_TestOLECFFile.instances[0].is_closed)
        self.assertEqual(
            storage_writer.GetNumberOfAttributeContainers("extraction_warning"), 0
        )


if __name__ == "__main__":
    unittest.main()
