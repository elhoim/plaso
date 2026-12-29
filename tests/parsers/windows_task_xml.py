#!/usr/bin/env python3
"""Tests for the Windows Task Scheduler XML task definition file parser."""

import unittest

from plaso.lib import errors
from plaso.parsers import windows_task_xml

from tests.parsers import test_lib


class WindowsTaskXMLParserTest(test_lib.ParserTestCase):
    """Tests for the Windows Task Scheduler XML task definition file parser."""

    # pylint: disable=protected-access

    _TASK_START_TAG = (
        b'<Task version="1.2" '
        b'xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">'
    )

    def _ParseData(self, data):
        """Parses data with the Windows Task Scheduler XML parser.

        Args:
          data (bytes): contents of the file.

        Returns:
          FakeStorageWriter: storage writer.
        """
        parser = windows_task_xml.WindowsTaskXMLParser()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)
        file_object = self._CreateFileObject("task", data)

        parser.Parse(parser_mediator, file_object)

        return storage_writer

    def testCheckHeader(self):
        """Tests the _CheckHeader function."""
        parser = windows_task_xml.WindowsTaskXMLParser()

        header = self._TASK_START_TAG.decode("ascii")
        self.assertTrue(parser._CheckHeader(self._TASK_START_TAG))
        self.assertTrue(parser._CheckHeader(header.encode("utf-8-sig")))
        self.assertTrue(parser._CheckHeader(b"\xff\xfe" + header.encode("utf-16-le")))
        self.assertTrue(parser._CheckHeader(b"\xfe\xff" + header.encode("utf-16-be")))

        # Test with a Task root element that is not in the namespace.
        self.assertFalse(parser._CheckHeader(b'<Task version="1.2">'))
        self.assertFalse(parser._CheckHeader(b'<Task xmlns="http://example.com/task">'))

        # Test with a different root element that is in the namespace.
        self.assertFalse(
            parser._CheckHeader(self._TASK_START_TAG.replace(b"<Task", b"<Tasks"))
        )

    def testParse(self):
        """Tests the Parse function."""
        parser = windows_task_xml.WindowsTaskXMLParser()
        storage_writer = self._ParseFile(["windows_task.xml"], parser)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 4)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "action_type": "Exec",
            "application": "C:\\Example\\synchronize.exe",
            "author": "EXAMPLE\\alice",
            "class_identifier": None,
            "data_type": "windows:task_xml:action",
            "description": "Synchronizes the example files.",
            "parameters": '--all "C:\\Example Files"',
            "principal": "S-1-5-18",
            "registration_time": "2026-03-02T09:15:00.123456",
            "uri": "\\Example\\Synchronize",
            "working_directory": "C:\\Example",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

        expected_event_values = {
            "action_type": "ComHandler",
            "application": None,
            "class_identifier": "{01234567-89AB-CDEF-0123-456789ABCDEF}",
            "data_type": "windows:task_xml:action",
            "parameters": None,
            "registration_time": "2026-03-02T09:15:00.123456",
            "working_directory": None,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 1)
        self.CheckEventData(event_data, expected_event_values)

        expected_event_values = {
            "data_type": "windows:task_xml:trigger",
            "end_time": "2026-12-31T23:59:59.000000+00:00",
            "start_time": "2026-03-03T02:00:00.000000",
            "trigger_type": "CalendarTrigger",
            "uri": "\\Example\\Synchronize",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 2)
        self.CheckEventData(event_data, expected_event_values)

        expected_event_values = {
            "data_type": "windows:task_xml:trigger",
            "end_time": None,
            "start_time": None,
            "trigger_type": "LogonTrigger",
            "uri": "\\Example\\Synchronize",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 3)
        self.CheckEventData(event_data, expected_event_values)

    def testParseWithoutOptionalElements(self):
        """Tests the Parse function with only the required elements."""
        storage_writer = self._ParseData(
            self._TASK_START_TAG
            + b"<Actions><Exec><Command>example.exe</Command></Exec></Actions></Task>"
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 1)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "application": "example.exe",
            "data_type": "windows:task_xml:action",
            "principal": None,
            "registration_time": None,
            "uri": None,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testParseMalformed(self):
        """Tests the Parse function with malformed files."""
        # Test with truncated XML.
        storage_writer = self._ParseData(self._TASK_START_TAG + b"<Actions>")

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 1)

        # Test with an unsupported registration date.
        storage_writer = self._ParseData(
            self._TASK_START_TAG
            + b"<RegistrationInfo><Date>bogus</Date></RegistrationInfo>"
            + b"<Actions><Exec><Command>example.exe</Command></Exec></Actions></Task>"
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 1)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 1)

    def testParseOversizedNumber(self):
        """Tests the Parse function with oversized numbers in dates."""
        number = b"1" * 5000
        # Note that dfDateTime ignores the digits of a fraction of second it does not
        # support.
        for date_time_string, expected_number_of_warnings in (
            (number + b"-01-01T00:00:00", 1),
            (b"2026-01-01T00:00:00." + number, 0),
            (b"2026-01-01T00:00:00+" + number, 1),
        ):
            storage_writer = self._ParseData(
                self._TASK_START_TAG
                + b"<Triggers><TimeTrigger><StartBoundary>"
                + date_time_string
                + b"</StartBoundary></TimeTrigger></Triggers>"
                + b"<Actions><Exec><Command>example.exe</Command></Exec></Actions>"
                + b"</Task>"
            )

            number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
                "event_data"
            )
            self.assertEqual(number_of_event_data, 2)

            number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
                "extraction_warning"
            )
            self.assertEqual(number_of_warnings, expected_number_of_warnings)

    def testParseWrongFormat(self):
        """Tests the Parse function with other XML files."""
        for filename in (
            "ReAgent.xml",
            "SAFStore.xml",
            "SampleMachineList.xml",
            "typed_history.xml",
        ):
            parser = windows_task_xml.WindowsTaskXMLParser()

            with self.assertRaises(errors.WrongParser):
                self._ParseFile([filename], parser)


if __name__ == "__main__":
    unittest.main()
