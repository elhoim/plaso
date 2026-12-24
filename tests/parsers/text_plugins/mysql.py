#!/usr/bin/env python3
"""Tests for the MySQL error log text parser plugin."""

import io
import unittest

from dfvfs.helpers import fake_file_system_builder

from plaso.parsers import mediator as parsers_mediator
from plaso.parsers import text_parser
from plaso.parsers.text_plugins import mysql

from tests.parsers.text_plugins import test_lib


class MySQLErrorLogTextPluginTest(test_lib.TextPluginTestCase):
    """Tests for the MySQL error log text parser plugin."""

    def _CheckRequiredFormat(self, data):
        """Checks if data has the format required by the plugin.

        Args:
          data (bytes): data of a log file.

        Returns:
          bool: True if the data has the format required by the plugin.
        """
        plugin = mysql.MySQLErrorLogTextPlugin()
        parser_mediator = parsers_mediator.ParserMediator()

        file_object = io.BytesIO(data)
        text_reader = text_parser.EncodedTextReader(file_object)
        text_reader.ReadLines()

        return plugin.CheckRequiredFormat(parser_mediator, text_reader)

    def testCheckRequiredFormat(self):
        """Tests for the CheckRequiredFormat function."""
        result = self._CheckRequiredFormat(
            b"2026-12-24T22:08:43.808823Z 1 [System] [MY-013576] [InnoDB] InnoDB "
            b"initialization has started.\n"
        )
        self.assertTrue(result)

        # Check a log line with a time zone offset.
        result = self._CheckRequiredFormat(
            b"2026-12-24T17:08:43.808823-05:00 1 [System] [MY-013576] [InnoDB] InnoDB "
            b"initialization has started.\n"
        )
        self.assertTrue(result)

        # Check a log file that starts with a mysqld_safe line.
        result = self._CheckRequiredFormat(
            b"2026-12-24T22:48:21.946111Z mysqld_safe Starting mysqld daemon with "
            b"databases from /var/lib/mysql\n"
            b"2026-12-24T22:48:22.277845Z 1 [System] [MY-013576] [InnoDB] InnoDB "
            b"initialization has started.\n"
        )
        self.assertTrue(result)

        # Check that a MySQL 5.7 log file that starts with a mysqld_safe line does not
        # match.
        result = self._CheckRequiredFormat(
            b"2026-12-24T22:03:16.101010Z mysqld_safe Starting mysqld daemon with "
            b"databases from /var/lib/mysql\n"
            b"2026-12-24T22:03:16.873383Z 0 [Note] mysqld (mysqld 5.7.44) starting as "
            b"process 125 ...\n"
        )
        self.assertFalse(result)

        # Check that a log line with an invalid date does not match.
        result = self._CheckRequiredFormat(
            b"2026-02-30T22:08:43.808823Z 1 [System] [MY-013576] [InnoDB] InnoDB "
            b"initialization has started.\n"
        )
        self.assertFalse(result)

        # Check that a MySQL 5.7 error log line does not match.
        result = self._CheckRequiredFormat(
            b"2026-12-24T22:03:16.873383Z 0 [Note] mysqld (mysqld 5.7.44) starting as "
            b"process 125 ...\n"
        )
        self.assertFalse(result)

        # Check that a MariaDB error log line does not match.
        result = self._CheckRequiredFormat(
            b"2026-12-24 22:03:17 0 [Note] InnoDB: Compressed tables use zlib 1.3\n"
        )
        self.assertFalse(result)

        # Check that a rsyslog line does not match.
        result = self._CheckRequiredFormat(
            b"2020-05-31T00:00:45.738158+00:00 localhost systemd[1]: Reloaded System "
            b"Logging Service.\n"
        )
        self.assertFalse(result)

    def testProcess(self):
        """Tests the Process function."""
        plugin = mysql.MySQLErrorLogTextPlugin()
        storage_writer = self._ParseTextFileWithPlugin(["mysql_error.log"], plugin)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 19)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "mysql:error_log:entry",
            "error_code": "MY-010926",
            "message_body": (
                "Access denied for user 'root'@'localhost' (using password: YES)"
            ),
            "recorded_time": "2026-12-24T22:09:23.862833+00:00",
            "severity": "Note",
            "subsystem": "Server",
            "thread_identifier": 8,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 4)
        self.CheckEventData(event_data, expected_event_values)

        # A message of multiple lines.
        expected_event_values = {
            "data_type": "mysql:error_log:entry",
            "error_code": "MY-012469",
            "message_body": (
                "*** (1) TRANSACTION: \n"
                "TRANSACTION 1820, ACTIVE 5 sec starting index read\n"
                "mysql tables in use 1, locked 1\n"
                "LOCK WAIT 3 lock struct(s), heap size 1128, 2 row lock(s), undo log "
                "entries 1\n"
                "MySQL thread id 10, OS thread handle 136205024822848, query id 17 "
                "localhost root updating\n"
                "update a set v=2 where i=2"
            ),
            "recorded_time": "2026-12-24T22:09:29.513951+00:00",
            "severity": "Note",
            "subsystem": "InnoDB",
            "thread_identifier": 0,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 6)
        self.CheckEventData(event_data, expected_event_values)

        # A message written by the signal handler.
        expected_event_values = {
            "data_type": "mysql:error_log:entry",
            "error_code": None,
            "recorded_time": "2026-12-24T22:09:29+00:00",
            "severity": None,
            "subsystem": None,
            "thread_identifier": None,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 10)
        self.CheckEventData(event_data, expected_event_values)

        lines = event_data.message_body.split("\n")
        self.assertEqual(len(lines), 18)
        self.assertEqual(lines[0], "mysqld got signal 11 ;")

        # A log line with a time zone offset.
        expected_event_values = {
            "data_type": "mysql:error_log:entry",
            "error_code": "MY-015015",
            "message_body": "MySQL Server - start.",
            "recorded_time": "2026-12-24T23:09:50.083737+01:00",
            "severity": "System",
            "subsystem": "Server",
            "thread_identifier": 0,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 11)
        self.CheckEventData(event_data, expected_event_values)

        expected_event_values = {
            "data_type": "mysql:error_log:entry",
            "error_code": "MY-000067",
            "message_body": "unknown variable 'foo=1'.",
            "recorded_time": "2026-12-24T22:19:28.432136+00:00",
            "severity": "ERROR",
            "subsystem": "Server",
            "thread_identifier": 0,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 13)
        self.CheckEventData(event_data, expected_event_values)

        # A line written by mysqld_safe.
        expected_event_values = {
            "data_type": "mysql:error_log:entry",
            "error_code": None,
            "message_body": (
                "mysqld_safe Starting mysqld daemon with databases from /d"
            ),
            "recorded_time": "2026-12-24T22:48:21.946111+00:00",
            "severity": None,
            "subsystem": None,
            "thread_identifier": None,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 16)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessWithInvalidThreadIdentifier(self):
        """Tests the Process function with an invalid thread identifier."""
        plugin = mysql.MySQLErrorLogTextPlugin()

        # Python limits the number of digits of a string converted to an integer.
        data = b"".join(
            [
                b"2026-12-24T22:08:43.770307Z 0 [System] [MY-010116] [Server] first\n",
                b"2026-12-24T22:08:43.808823Z ",
                b"1" * 5000,
                b" [System] [MY-013576] [InnoDB] second\n",
                b"2026-12-24T22:08:45.065017Z 8 [Warning] [MY-010068] [Server] third\n",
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
            "data_type": "mysql:error_log:entry",
            "message_body": "second",
            "thread_identifier": None,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 1)
        self.CheckEventData(event_data, expected_event_values)

        expected_event_values = {
            "data_type": "mysql:error_log:entry",
            "message_body": "third",
            "thread_identifier": 8,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 2)
        self.CheckEventData(event_data, expected_event_values)


if __name__ == "__main__":
    unittest.main()
