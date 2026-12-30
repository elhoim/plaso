#!/usr/bin/env python3
"""Tests for the Jenkins log text parser plugin."""

import io
import unittest

from dfvfs.helpers import fake_file_system_builder

from plaso.parsers import mediator as parsers_mediator
from plaso.parsers import text_parser
from plaso.parsers.text_plugins import jenkins

from tests.parsers.text_plugins import test_lib


class JenkinsLogTextPluginTest(test_lib.TextPluginTestCase):
    """Tests for the Jenkins log text parser plugin."""

    def _CheckRequiredFormat(self, data):
        """Checks if data has the format required by the plugin.

        Args:
          data (bytes): data of a log file.

        Returns:
          bool: True if the data has the format required by the plugin.
        """
        plugin = jenkins.JenkinsLogTextPlugin()
        parser_mediator = parsers_mediator.ParserMediator()

        file_object = io.BytesIO(data)
        text_reader = text_parser.EncodedTextReader(file_object)
        text_reader.ReadLines()

        return plugin.CheckRequiredFormat(parser_mediator, text_reader)

    def testCheckRequiredFormat(self):
        """Tests for the CheckRequiredFormat function."""
        result = self._CheckRequiredFormat(
            b"2026-12-24 22:08:26.856+0000 [id=33]\tINFO\t"
            b"jenkins.model.Jenkins#<init>: Starting version 2.580.3\n"
        )
        self.assertTrue(result)

        # Check a log file that starts with the location of the WAR file.
        result = self._CheckRequiredFormat(
            b"Running from: /usr/share/jenkins/jenkins.war\n"
            b"webroot: /var/jenkins_home/war\n"
            b"2026-12-24 22:08:26.856+0000 [id=33]\tINFO\t"
            b"jenkins.model.Jenkins#<init>: Starting version 2.580.3\n"
        )
        self.assertTrue(result)

        # Check that a location of the WAR file without a log entry does not match.
        result = self._CheckRequiredFormat(
            b"Running from: /usr/share/jenkins/jenkins.war\n"
            b"webroot: /var/jenkins_home/war\n"
        )
        self.assertFalse(result)

        # Check that a log line with an invalid date does not match.
        result = self._CheckRequiredFormat(
            b"2026-02-30 22:08:26.856+0000 [id=33]\tINFO\t"
            b"jenkins.model.Jenkins#<init>: Starting version 2.580.3\n"
        )
        self.assertFalse(result)

        # Check that the java.util.logging format does not match.
        result = self._CheckRequiredFormat(
            b"Dec 24, 2026 10:08:26 PM jenkins.model.Jenkins <init>\n"
            b"INFO: Starting version 2.580.3\n"
        )
        self.assertFalse(result)

        # Check that a PostgreSQL application log line does not match.
        result = self._CheckRequiredFormat(
            b"2022-04-12 00:16:05.526 UTC [17048] LOG:  starting PostgreSQL 13.6\n"
        )
        self.assertFalse(result)

    def testProcess(self):
        """Tests the Process function."""
        plugin = jenkins.JenkinsLogTextPlugin()
        storage_writer = self._ParseTextFileWithPlugin(["jenkins.log"], plugin)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 7)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "jenkins:log:entry",
            "level": "INFO",
            "message_body": "Starting version 2.580.3",
            "recorded_time": "2026-12-24T22:20:30.154+00:00",
            "source": "jenkins.model.Jenkins#<init>",
            "thread_identifier": 33,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 1)
        self.CheckEventData(event_data, expected_event_values)

        # A message of multiple lines, of which the first line is empty.
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 2)
        self.assertEqual(event_data.source, "jenkins.install.SetupWizard#init")
        self.assertTrue(event_data.message_body.startswith("[LF]> \n[LF]> *****"))
        self.assertTrue(event_data.message_body.endswith("*****"))

        # A message of multiple lines.
        expected_event_values = {
            "data_type": "jenkins:log:entry",
            "level": "INFO",
            "message_body": "first line\n[LF]> second line",
            "recorded_time": "2026-12-24T22:20:37.489+00:00",
            "source": "java_util_logging_Logger$info$0#call",
            "thread_identifier": 44,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 3)
        self.CheckEventData(event_data, expected_event_values)

        # A message with a stack trace that has more lines than the maximum number
        # of consecutive lines that do not match the grammar.
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 4)
        self.assertEqual(event_data.level, "WARNING")

        lines = event_data.message_body.split("\n")
        self.assertEqual(len(lines), 37)
        self.assertEqual(lines[0], "Example failure")
        self.assertEqual(lines[1], "java.io.IOException: inner")
        self.assertEqual(
            lines[36], "\tat java.base/java.lang.Thread.run(Unknown Source)"
        )

        # A log entry before and after a restart of Jenkins.
        expected_event_values = {
            "data_type": "jenkins:log:entry",
            "message_body": "Jenkins is fully up and running",
            "recorded_time": "2026-12-24T22:20:51.268+00:00",
            "source": "hudson.lifecycle.Lifecycle#onReady",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 5)
        self.CheckEventData(event_data, expected_event_values)

        expected_event_values = {
            "data_type": "jenkins:log:entry",
            "message_body": "Jenkins is fully up and running",
            "recorded_time": "2026-12-24T22:22:47.893+00:00",
            "source": "hudson.WebAppMain$3#run",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 6)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessWithInvalidThreadIdentifier(self):
        """Tests the Process function with an invalid thread identifier."""
        plugin = jenkins.JenkinsLogTextPlugin()

        # Python limits the number of digits of a string converted to an integer.
        data = b"".join(
            [
                b"2026-12-24 22:08:26.856+0000 [id=33]\tINFO\t"
                b"jenkins.model.Jenkins: first\n",
                b"2026-12-24 22:08:27.013+0000 [id=",
                b"1" * 5000,
                b"]\tINFO\tjenkins.model.Jenkins: second\n",
                b"2026-12-24 22:08:28.581+0000 [id=45]\tINFO\t"
                b"jenkins.model.Jenkins: third\n",
            ]
        )

        file_system_builder = fake_file_system_builder.FakeFileSystemBuilder()
        file_system_builder.AddFile("/file.txt", data)

        file_entry = file_system_builder.file_system.GetFileEntryByPath("/file.txt")

        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(
            storage_writer, file_entry=file_entry
        )
        parser_mediator.AppendToParserChain("text")

        file_object = file_entry.GetFileObject()
        plugin.UpdateChainAndProcess(parser_mediator, file_object=file_object)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 3)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "jenkins:log:entry",
            "message_body": "second",
            "thread_identifier": None,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 1)
        self.CheckEventData(event_data, expected_event_values)

        expected_event_values = {
            "data_type": "jenkins:log:entry",
            "message_body": "third",
            "thread_identifier": 45,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 2)
        self.CheckEventData(event_data, expected_event_values)


if __name__ == "__main__":
    unittest.main()
