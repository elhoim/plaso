#!/usr/bin/env python3
"""Tests for the Windows firewall log text parser plugin."""

import io
import unittest

from plaso.lib import errors
from plaso.parsers import mediator as parsers_mediator
from plaso.parsers import text_parser
from plaso.parsers.text_plugins import winfirewall

from tests.parsers.text_plugins import test_lib


class WinFirewallLogTextPluginTest(test_lib.TextPluginTestCase):
    """Tests for the Windows firewall log text parser plugin."""

    # pylint: disable=protected-access

    def testCheckRequiredFormat(self):
        """Tests for the CheckRequiredFormat function."""
        plugin = winfirewall.WinFirewallLogTextPlugin()
        parser_mediator = parsers_mediator.ParserMediator()

        file_object = io.BytesIO(
            b"#Version: 1.5\n"
            b"#Software: Microsoft Windows Firewall\n"
            b"#Time Format: Local\n"
            b"#Fields: date time action protocol src-ip dst-ip src-port "
            b"dst-port size tcpflags tcpsyn tcpack tcpwin icmptype icmpcode info "
            b"path\n"
            b"2005-04-11 08:05:57 DROP UDP 123.45.78.90 123.156.78.255 "
            b"137 137 78 - - - - - - - RECEIVE\n"
        )
        text_reader = text_parser.EncodedTextReader(file_object)
        text_reader.ReadLines()

        self.assertTrue(plugin.CheckRequiredFormat(parser_mediator, text_reader))

        # Verify VERIFICATION_LITERALS matches the standard header line.
        for literal in plugin.VERIFICATION_LITERALS:
            self.assertIn(literal, text_reader.lines)

        # Check non-matching format.
        file_object = io.BytesIO(
            b"Jan 22 07:52:33 myhostname.myhost.com client[30840]: INFO No new "
            b"content in image.dd.\n"
        )
        text_reader = text_parser.EncodedTextReader(file_object)
        text_reader.ReadLines()

        self.assertFalse(plugin.CheckRequiredFormat(parser_mediator, text_reader))

    def testProcess(self):
        """Tests the Process function."""
        plugin = winfirewall.WinFirewallLogTextPlugin()
        storage_writer = self._ParseTextFileWithPlugin(["windows_firewall.log"], plugin)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 15)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "windows:firewall_log:entry",
            "destination_ip": "123.156.78.90",
            "destination_port": 1774,
            "last_written_time": "2005-04-11T08:06:26",
            "source_ip": "123.45.78.90",
            "source_port": 80,
            "packet_size": 576,
            "tcp_ack": 987654321,
            "tcp_flags": "A",
            "tcp_sequence_number": 123456789,
            "tcp_window_size": 12345,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 7)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessWithUnknownFieldAndComments(self):
        """Tests the Process function with unknown fields and later comments."""
        plugin = winfirewall.WinFirewallLogTextPlugin()
        text = (
            "#Version: 1.5\n"
            "#Software: Microsoft Windows Firewall\n"
            "#Time Format: UTC\n"
            "#Fields: date  time action bogus\n"
            "2005-04-11 08:05:57 DROP a\n"
            "#Time Format: Local\n"
            "#Fields: date time action\n"
            "2005-04-11 08:05:58 OPEN\n"
        )

        storage_writer = self._ParseTextWithPlugin(plugin, text)

        event_data_list = list(storage_writer.GetAttributeContainers("event_data"))
        self.assertEqual(
            [event_data.action for event_data in event_data_list], ["DROP", "OPEN"]
        )
        self.assertFalse(event_data_list[0].last_written_time.is_local_time)
        self.assertTrue(event_data_list[1].last_written_time.is_local_time)

        warning = storage_writer.GetAttributeContainerByIndex("extraction_warning", 0)
        self.assertEqual(
            warning.message,
            "missing definition for field: bogus defaulting to WORD_OR_BLANK",
        )

    def testProcessWithUnsupportedHeader(self):
        """Tests the Process function with unsupported headers."""
        for text in ("bogus\n", "bogus\n#Version: 1.5\n"):
            plugin = winfirewall.WinFirewallLogTextPlugin()

            storage_writer = self._ParseTextWithPlugin(plugin, text)

            warning = storage_writer.GetAttributeContainerByIndex(
                "extraction_warning", 0
            )
            self.assertIn("unable to parse header", warning.message)

    def testParseHeaderAndTimeElementsWithErrors(self):
        """Tests the _ParseHeader and _ParseTimeElements functions with errors."""

        class _TestWinFirewallLogTextPlugin(winfirewall.WinFirewallLogTextPlugin):
            """Text log file plugin with a grammar that fails."""

            _HEADER_GRAMMAR = test_lib.TestFailingGrammar()

        plugin = _TestWinFirewallLogTextPlugin()
        text_reader = text_parser.EncodedTextReader(io.BytesIO(b"text\n"))
        text_reader.ReadLines()

        with self.assertRaises(errors.ParseError):
            plugin._ParseHeader(None, text_reader)

        with self.assertRaises(errors.ParseError):
            plugin._ParseTimeElements({"date": (2005, 13, 1), "time": (1, 2, 3)})


if __name__ == "__main__":
    unittest.main()
