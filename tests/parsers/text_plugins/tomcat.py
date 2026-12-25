#!/usr/bin/env python3
"""Tests for the Apache Tomcat log text parser plugin."""

import io
import unittest

from plaso.parsers import mediator as parsers_mediator
from plaso.parsers import text_parser
from plaso.parsers.text_plugins import tomcat

from tests.parsers.text_plugins import test_lib


class TomcatLogTextPluginTest(test_lib.TextPluginTestCase):
    """Tests for the Apache Tomcat log text parser plugin."""

    def _CheckRequiredFormat(self, data):
        """Checks if data has the format required by the plugin.

        Args:
          data (bytes): data of a log file.

        Returns:
          bool: True if the data has the format required by the plugin.
        """
        plugin = tomcat.TomcatLogTextPlugin()
        parser_mediator = parsers_mediator.ParserMediator()

        file_object = io.BytesIO(data)
        text_reader = text_parser.EncodedTextReader(file_object)
        text_reader.ReadLines()

        return plugin.CheckRequiredFormat(parser_mediator, text_reader)

    def _ParseLogLines(self, data):
        """Parses log lines.

        Args:
          data (bytes): log lines.

        Returns:
          FakeStorageWriter: storage writer.
        """
        plugin = tomcat.TomcatLogTextPlugin()
        storage_writer = self._CreateStorageWriter()

        parser_mediator = parsers_mediator.ParserMediator()
        parser_mediator.SetStorageWriter(storage_writer)

        file_object = io.BytesIO(data)
        plugin.Process(parser_mediator, file_object=file_object)

        return storage_writer

    def testCheckRequiredFormat(self):
        """Tests for the CheckRequiredFormat function."""
        log_line = (
            b"24-Dec-2026 22:12:02.426 INFO [main] "
            b"org.apache.catalina.core.StandardService.startInternal Starting service "
            b"[Catalina]\n"
        )
        result = self._CheckRequiredFormat(log_line)
        self.assertTrue(result)

        # Check a log file that starts with lines written by the Java launcher.
        result = self._CheckRequiredFormat(
            b"Picked up JAVA_TOOL_OPTIONS: -Xmx1g\n"
            b"NOTE: Picked up JDK_JAVA_OPTIONS:  --add-opens=java.base/java.io=ALL\n"
            + log_line
        )
        self.assertTrue(result)

        # Check that other lines before the first log line do not match.
        result = self._CheckRequiredFormat(b"Using CATALINA_BASE\n" + log_line)
        self.assertFalse(result)

        # Check that a log line with an invalid date does not match.
        result = self._CheckRequiredFormat(
            b"31-Feb-2026 22:12:02.426 INFO [main] com.example.Class.run Test\n"
        )
        self.assertFalse(result)

        # Check that a log line without a thread does not match.
        result = self._CheckRequiredFormat(
            b"24-Dec-2026 22:12:02.426 INFO com.example.Class.run Test\n"
        )
        self.assertFalse(result)

        # Check that a log line without a class and method does not match.
        result = self._CheckRequiredFormat(
            b"24-Dec-2026 22:12:02.426 INFO [main] Test\n"
        )
        self.assertFalse(result)

        # Check that a log line with an ISO 8601 date does not match.
        result = self._CheckRequiredFormat(
            b"2026-12-24 22:12:02.426 INFO [main] com.example.Class.run Test\n"
        )
        self.assertFalse(result)

    def testProcessCatalinaOut(self):
        """Tests the Process function on a catalina.out file."""
        plugin = tomcat.TomcatLogTextPlugin()
        storage_writer = self._ParseTextFileWithPlugin(
            ["tomcat", "catalina.out"], plugin
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 52)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "tomcat:log:entry",
            "level": "INFO",
            "message_body": "Server version name:   Apache Tomcat/9.0.125",
            "recorded_time": "2026-12-24T22:16:50.255",
            "source_class": "org.apache.catalina.startup.VersionLoggerListener",
            "source_method": "log",
            "thread": "main",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessLocalhostLog(self):
        """Tests the Process function on a localhost.log file with stack traces."""
        plugin = tomcat.TomcatLogTextPlugin()
        storage_writer = self._ParseTextFileWithPlugin(
            ["tomcat", "localhost.2026-12-24.log"], plugin
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 3)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "tomcat:log:entry",
            "level": "SEVERE",
            "message_body": (
                "Skipped installing application listeners due to previous error(s)"
            ),
            "recorded_time": "2026-12-24T22:17:10.019",
            "source_class": "org.apache.catalina.core.StandardContext",
            "source_method": "listenerStart",
            "thread": "main",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 1)
        self.CheckEventData(event_data, expected_event_values)

        # A message that contains empty and not indented lines and a stack trace.
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 2)
        self.assertEqual(event_data.thread, "http-nio-8080-exec-2")

        lines = event_data.message_body.split("\n")
        self.assertEqual(len(lines), 34)
        self.assertEqual(
            lines[2], '1: <% throw new IllegalStateException("example failure"); %>'
        )
        self.assertEqual(lines[6], "\tjava.lang.IllegalStateException: example failure")
        self.assertEqual(
            lines[33], "\t\tat java.base/java.lang.Thread.run(Thread.java:1583)"
        )

    def testProcessWithLevelsAndThreads(self):
        """Tests the Process function with localized levels and thread names."""
        storage_writer = self._ParseLogLines(
            "24-Dec-2026 22:12:02.426 INFORMATION [main] com.example.Class.run Test\n"
            "24-Dec-2026 22:12:18.131 情報 [main] com.example.Class.method 起動します\n"
            "24-Dec-2026 22:12:18.132 INFO [ContainerBackgroundProcessor["
            "StandardEngine[Catalina]]] com.example.Class.<init> \n"
            "24-Dec-2026 22:12:18.133 INFO [main] com.example.Class.method Last"
            "".encode()
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 4)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.assertEqual(event_data.level, "INFORMATION")

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 1)
        self.assertEqual(event_data.level, "情報")
        self.assertEqual(event_data.message_body, "起動します")

        expected_event_values = {
            "message_body": None,
            "source_class": "com.example.Class",
            "source_method": "<init>",
            "thread": "ContainerBackgroundProcessor[StandardEngine[Catalina]]",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 2)
        self.CheckEventData(event_data, expected_event_values)

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 3)
        self.assertEqual(event_data.message_body, "Last")

    def testProcessWithLargeMessage(self):
        """Tests the Process function with a message larger than the lines buffer."""
        log_line = b"24-Dec-2026 22:12:02.426 INFO [main] com.example.Class.run Test\n"
        output_line = b"2026-12-24 22:12:03 output of a web application\n"
        storage_writer = self._ParseLogLines(log_line + output_line * 50000 + log_line)

        # The log line after the large message must be parsed.
        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 2)

        generator = storage_writer.GetAttributeContainers("extraction_warning")
        test_warnings = list(generator)
        self.assertGreaterEqual(len(test_warnings), 1)
        self.assertEqual(
            test_warnings[0].message,
            (
                "unable to parse record: continuation_lines with error: lines without "
                "a date and time"
            ),
        )

    def testProcessWithInvalidLogLine(self):
        """Tests the Process function with an invalid log line."""
        log_line = b"24-Dec-2026 22:12:02.426 INFO [main] com.example.Class.run Test\n"
        storage_writer = self._ParseLogLines(
            log_line + b"24-Dec-2026 22:12:02.427 invalid\n\n" + log_line
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 2)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertGreaterEqual(number_of_warnings, 1)


if __name__ == "__main__":
    unittest.main()
