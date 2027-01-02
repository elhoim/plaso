#!/usr/bin/env python3
"""Tests for the Windows SetupAPI log text parser plugin."""

import io
import unittest

from plaso.lib import errors
from plaso.parsers import mediator as parsers_mediator
from plaso.parsers import text_parser
from plaso.parsers.text_plugins import setupapi

from tests.parsers.text_plugins import test_lib


class SetupAPILogTextPluginTest(test_lib.TextPluginTestCase):
    """Tests for the Windows SetupAPI log text parser plugin."""

    # pylint: disable=protected-access

    def testCheckRequiredFormat(self):
        """Tests for the CheckRequiredFormat function."""
        plugin = setupapi.SetupAPILogTextPlugin()
        parser_mediator = parsers_mediator.ParserMediator()

        file_object = io.BytesIO(
            b"[Device Install Log]\n"
            b"     OS Version = 10.0.10240\n"
            b"     Service Pack = 0.0\n"
            b"     Suite = 0x0100\n"
            b"     ProductType = 1\n"
            b"     Architecture = amd64\n"
            b"\n"
            b"[BeginLog]\n"
            b"\n"
            b"[Boot Session: 2015/11/22 17:58:03.498]\n"
            b"\n"
            b">>>  [Device Install (Hardware initiated) - "
            b"SWD\\IP_TUNNEL_VBUS\\ISATAP_0]\n"
        )
        text_reader = text_parser.EncodedTextReader(file_object)
        text_reader.ReadLines()

        self.assertTrue(plugin.CheckRequiredFormat(parser_mediator, text_reader))

        # Check non-matching format.
        file_object = io.BytesIO(
            b"Jan 22 07:52:33 myhostname.myhost.com client[30840]: INFO No new "
            b"content in image.dd.\n"
        )
        text_reader = text_parser.EncodedTextReader(file_object)
        text_reader.ReadLines()

        self.assertFalse(plugin.CheckRequiredFormat(parser_mediator, text_reader))

    def testProcessWithDevLog(self):
        """Tests the Process function with setupapi.dev.log."""
        plugin = setupapi.SetupAPILogTextPlugin()
        storage_writer = self._ParseTextFileWithPlugin(["setupapi.dev.log"], plugin)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 194)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "windows:setupapi:log:line",
            "end_time": "2016-10-12T03:36:30.998",
            "entry_type": (
                "Device Install (DiInstallDriver) - C:\\Windows\\System32"
                "\\DriverStore\\FileRepository\\prnms003.inf_x86_8f17aac186c70ea6"
                "\\prnms003.inf"
            ),
            "exit_status": "SUCCESS",
            "start_time": "2016-10-12T03:36:30.936",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 28)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessWithSetupLog(self):
        """Tests the Process function with setupapi.setup.log."""
        plugin = setupapi.SetupAPILogTextPlugin()
        storage_writer = self._ParseTextFileWithPlugin(["setupapi.setup.log"], plugin)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 16)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "windows:setupapi:log:line",
            "end_time": "2015-11-22T17:57:17.704",
            "entry_type": (
                "Setup Import Driver Package - C:\\Windows\\system32\\spool\\tools\\"
                "Microsoft XPS Document Writer\\prnms001.Inf"
            ),
            "start_time": "2015-11-22T17:57:17.502",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 15)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessUnclosedAndNestedSections(self):
        """Tests unclosed and nested SetupAPI sections are flushed, not dropped."""
        plugin = setupapi.SetupAPILogTextPlugin()
        log_data = (
            b"[Device Install Log]\n"
            b"     OS Version = 10.0.19041\n"
            b"[BeginLog]\n"
            b">>>  [Device Install - First]\n"
            b">>>  Section start 2024/01/01 12:00:00.000\n"
            b">>>  [Device Install - Second]\n"
            b">>>  Section start 2024/01/01 12:01:00.000\n"
        )
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)
        plugin.UpdateChainAndProcess(parser_mediator, file_object=io.BytesIO(log_data))
        self.assertEqual(storage_writer.GetNumberOfAttributeContainers("event_data"), 2)
        first_event = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        second_event = storage_writer.GetAttributeContainerByIndex("event_data", 1)
        self.assertEqual(first_event.entry_type, "Device Install - First")
        self.assertEqual(second_event.entry_type, "Device Install - Second")

    def testProcessWithUnsupportedHeader(self):
        """Tests the Process function with unsupported headers."""
        header = "[Device Install Log]\n     OS Version = 10.0\n\n[BeginLog]\n"
        for text in ("bogus\n", f"bogus\n{header:s}"):
            plugin = setupapi.SetupAPILogTextPlugin()

            storage_writer = self._ParseTextWithPlugin(plugin, text)

            warning = storage_writer.GetAttributeContainerByIndex(
                "extraction_warning", 0
            )
            self.assertIn("unable to parse header", warning.message)
            self.assertIn("No match found.", warning.message)

    def testParseHeaderWithGrammarError(self):
        """Tests the _ParseHeader function with a grammar that fails."""

        class _TestSetupAPILogTextPlugin(setupapi.SetupAPILogTextPlugin):
            """Text log file plugin with a grammar that fails."""

            _HEADER_GRAMMAR = test_lib.TestFailingGrammar()

        plugin = _TestSetupAPILogTextPlugin()
        text_reader = text_parser.EncodedTextReader(io.BytesIO(b"text\n"))
        text_reader.ReadLines()

        with self.assertRaises(errors.ParseError):
            plugin._ParseHeader(None, text_reader)

        self.assertEqual(text_reader.lines, "text\n")

    def testParseRecordWithoutSectionHeader(self):
        """Tests the _ParseRecord function without a section header."""
        plugin = setupapi.SetupAPILogTextPlugin()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        for key in ("section_start_line", "section_end_line", "exit_status_line"):
            with self.assertRaises(errors.ParseError):
                plugin._ParseRecord(parser_mediator, key, {})

        self.assertEqual(storage_writer.GetNumberOfAttributeContainers("event_data"), 0)

    def testParseRecordWithUnsupportedTimes(self):
        """Tests the _ParseRecord function with unsupported times."""
        plugin = setupapi.SetupAPILogTextPlugin()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)
        plugin._ParseRecord(
            parser_mediator, "section_header_line", {"entry_type": "Install"}
        )

        for key, name in (
            ("section_start_line", "start_time"),
            ("section_end_line", "end_time"),
        ):
            for value in ("bogus", "2016/13/01 10:00:00.000"):
                with self.assertRaises(errors.ParseError):
                    plugin._ParseRecord(parser_mediator, key, {name: value})

        # The event data of the unfinished section is produced when finalizing.
        plugin._ParseFinalize(parser_mediator)

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.assertEqual(event_data.entry_type, "Install")
        self.assertIsNone(event_data.start_time)
        self.assertIsNone(event_data.end_time)


if __name__ == "__main__":
    unittest.main()
