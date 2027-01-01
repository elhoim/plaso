#!/usr/bin/env python3
"""Tests for the XLSX output module."""

import datetime
import os
import unittest
import zipfile

from defusedxml import ElementTree

from plaso.containers import events
from plaso.lib import definitions
from plaso.output import xlsx

from tests import test_lib as shared_test_lib
from tests.containers import test_lib as containers_test_lib
from tests.output import test_lib


class XLSXOutputModuleTest(test_lib.OutputModuleTestCase):
    """Test the XLSX output module."""

    # pylint: disable=protected-access

    _SHARED_STRINGS = "xl/sharedStrings.xml"
    _SHEET1 = "xl/worksheets/sheet1.xml"

    _COLUMN_TAG = "}c"
    _ROW_TAG = "}row"
    _SHARED_STRING_TAG = "}t"
    _SHARED_STRING_TYPE = "s"
    _TYPE_ATTRIBUTE = "t"
    _VALUE_STRING_TAG = "}v"

    _TEST_EVENTS = [
        {
            "data_type": "test:event",
            "hostname": "ubuntu",
            "filename": "log/syslog.1",
            "text": (
                "Reporter <CRON> PID: 8442 (pam_unix(cron:session): session\n "
                "closed for user root)"
            ),
            "timestamp": "2012-06-27 18:17:01",
            "timestamp_desc": definitions.TIME_DESCRIPTION_METADATA_MODIFICATION,
        }
    ]

    def _GetSheetRows(self, filename):
        """Parses the contents of the first sheet of an XLSX document.

        Args:
          filename (str): The file path of the XLSX document to parse.

        Returns:
          list[list[str]]: A list of lists representing the rows of the first sheet.

        Raises:
          ValueError: if the sheet cannot be found, or a string cannot be read.
        """
        rows = []
        with zipfile.ZipFile(filename) as zip_file:
            if self._SHEET1 not in zip_file.namelist():
                # Fail if we cannot find the expected first sheet.
                raise ValueError(f"Unable to locate expected sheet: {self._SHEET1!s}")

            # Generate a reference table of shared strings if available.
            strings = []
            if self._SHARED_STRINGS in zip_file.namelist():
                with zip_file.open(self._SHARED_STRINGS) as zip_file_object:
                    for _, element in ElementTree.iterparse(zip_file_object):
                        if element.tag.endswith(self._SHARED_STRING_TAG):
                            strings.append(element.text)

            row = []
            value = ""
            with zip_file.open(self._SHEET1) as zip_file_object:
                for _, element in ElementTree.iterparse(zip_file_object):
                    if element.tag.endswith(
                        self._VALUE_STRING_TAG
                    ) or element.tag.endswith(self._SHARED_STRING_TAG):
                        value = element.text

                    if element.tag.endswith(self._COLUMN_TAG):
                        # Grab value from shared string reference table if type shared
                        # string.
                        if (
                            strings
                            and element.attrib.get(self._TYPE_ATTRIBUTE)
                            == self._SHARED_STRING_TYPE
                        ):
                            try:
                                value = strings[int(value)]
                            except (IndexError, ValueError):
                                raise ValueError(
                                    "Unable to successfully dereference shared string."
                                )

                        row.append(value)

                    # If we see the end tag of the row, record row in rows and reset.
                    if element.tag.endswith(self._ROW_TAG):
                        rows.append(row)
                        row = []

        return rows

    def testFormatDateTime(self):
        """Tests the _FormatDateTime function."""
        output_mediator = self._CreateOutputMediator()

        output_module = xlsx.XLSXOutputModule()

        event, event_data, _ = containers_test_lib.CreateEventFromValues(
            self._TEST_EVENTS[0]
        )

        date_time_value = output_module._FormatDateTime(
            output_mediator, event, event_data
        )
        self.assertEqual(date_time_value, datetime.datetime(2012, 6, 27, 18, 17, 1))

        output_mediator.SetTimeZone("Europe/Amsterdam")

        date_time_value = output_module._FormatDateTime(
            output_mediator, event, event_data
        )
        self.assertEqual(date_time_value, datetime.datetime(2012, 6, 27, 20, 17, 1))

        # Zero timestamp must not fabricate 1970-01-01.
        output_mediator.SetTimeZone("UTC")
        event.timestamp = 0
        self.assertEqual(
            output_module._FormatDateTime(output_mediator, event, event_data),
            "0000-00-00T00:00:00",
        )

        # Pre-1900 timestamp (for example Windows FILETIME 0) formats as text.
        event.timestamp = -11644473600000000
        self.assertEqual(
            output_module._FormatDateTime(output_mediator, event, event_data),
            "1601-01-01 00:00:00",
        )

    def testGetFieldValues(self):
        """Tests the GetFieldValues function."""
        output_mediator = self._CreateOutputMediator()

        formatters_directory_path = self._GetTestFilePath(["formatters"])
        output_mediator.ReadMessageFormattersFromDirectory(formatters_directory_path)

        output_module = xlsx.XLSXOutputModule()

        event, event_data, event_data_stream = (
            containers_test_lib.CreateEventFromValues(self._TEST_EVENTS[0])
        )

        event_tag = events.EventTag()
        event_tag.AddLabels(["Malware", "Printed"])

        expected_field_values = {
            "datetime": datetime.datetime(2012, 6, 27, 18, 17, 1),
            "display_name": "-",
            "message": (
                "Reporter <CRON> PID: 8442 (pam_unix(cron:session): session "
                "closed for user root)"
            ),
            "parser": "-",
            "source": "FILE",
            "source_long": "Test log file",
            "tag": "Malware Printed",
            "timestamp_desc": "Metadata Modification Time",
        }

        field_values = output_module.GetFieldValues(
            output_mediator, event, event_data, event_data_stream, event_tag
        )

        self.assertEqual(field_values, expected_field_values)

    def testWriteFieldValues(self):
        """Tests the WriteFieldValues function."""
        output_mediator = self._CreateOutputMediator()

        formatters_directory_path = self._GetTestFilePath(["formatters"])
        output_mediator.ReadMessageFormattersFromDirectory(formatters_directory_path)

        output_module = xlsx.XLSXOutputModule()

        with shared_test_lib.TempDirectory() as temp_directory:
            xslx_file = os.path.join(temp_directory, "xlsx.out")

            event, event_data, event_data_stream = (
                containers_test_lib.CreateEventFromValues(self._TEST_EVENTS[0])
            )

            event_tag = events.EventTag()
            event_tag.AddLabels(["Malware", "Printed"])

            output_module.Open(path=xslx_file)

            try:
                output_module.WriteHeader(output_mediator)

                field_values = output_module.GetFieldValues(
                    output_mediator, event, event_data, event_data_stream, event_tag
                )

                output_module.WriteFieldValues(output_mediator, field_values)

            finally:
                output_module.Close()

            try:
                rows = self._GetSheetRows(xslx_file)
            except ValueError as exception:
                self.fail(exception)

            expected_header = [
                "datetime",
                "timestamp_desc",
                "source",
                "source_long",
                "message",
                "parser",
                "display_name",
                "tag",
            ]
            expected_event_body = [
                "41087.76181712963",
                "Metadata Modification Time",
                "FILE",
                "Test log file",
                "Reporter <CRON> PID: 8442 (pam_unix(cron:session): session "
                "closed for user root)",
                "-",
                "-",
                "Malware Printed",
            ]

            self.assertEqual(expected_header, rows[0])
            self.assertEqual(len(expected_event_body), len(rows[1]))
            self.assertEqual(expected_event_body, rows[1])

    def testWriteHeader(self):
        """Tests the WriteHeader function."""
        expected_header = [
            "datetime",
            "timestamp_desc",
            "source",
            "source_long",
            "message",
            "parser",
            "display_name",
            "tag",
        ]

        with shared_test_lib.TempDirectory() as temp_directory:
            output_mediator = self._CreateOutputMediator()
            output_module = xlsx.XLSXOutputModule()

            xlsx_file = os.path.join(temp_directory, "xlsx.out")

            output_module.Open(path=xlsx_file)

            try:
                output_module.WriteHeader(output_mediator)
            finally:
                output_module.Close()

            try:
                rows = self._GetSheetRows(xlsx_file)
            except ValueError as exception:
                self.fail(exception)

            self.assertEqual(expected_header, rows[0])

    def testCloseUnopenedAndRowLimit(self):
        """Tests Close before Open and WriteFieldValues at _MAXIMUM_ROW_COUNT."""
        # pylint: disable=protected-access
        output_mediator = self._CreateOutputMediator()
        output_module = xlsx.XLSXOutputModule()

        # Closing an unopened module returns cleanly.
        output_module.Close()

        # At _MAXIMUM_ROW_COUNT, WriteFieldValues logs once and drops extra rows.
        output_module._current_row = output_module._MAXIMUM_ROW_COUNT
        output_module.WriteFieldValues(output_mediator, {"message": "dropped1"})
        self.assertEqual(
            output_module._current_row, output_module._MAXIMUM_ROW_COUNT + 1
        )
        output_module.WriteFieldValues(output_mediator, {"message": "dropped2"})
        self.assertEqual(
            output_module._current_row, output_module._MAXIMUM_ROW_COUNT + 1
        )

    def testFormatDateTimeOutOfBounds(self):
        """Tests the _FormatDateTime function with an out of bounds timestamp."""
        output_mediator = self._CreateOutputMediator()
        output_module = xlsx.XLSXOutputModule()

        event, event_data, _ = containers_test_lib.CreateEventFromValues(
            self._TEST_EVENTS[0]
        )
        event.timestamp = 2**62

        with self.assertLogs("output", level="ERROR") as log_context:
            date_time_value = output_module._FormatDateTime(
                output_mediator, event, event_data
            )

        self.assertEqual(date_time_value, "ERROR")
        log_output = log_context.output[0]
        self.assertIn("data type: test:event", log_output)
        self.assertIn("display name: N/A parser chain: N/A", log_output)
        self.assertIn("unable to copy timestamp: 4611686018427387904", log_output)

    def testOpenErrors(self):
        """Tests the Open function without a path or with an existing file."""
        output_module = xlsx.XLSXOutputModule()

        with self.assertRaisesRegex(ValueError, "Missing filename"):
            output_module.Open()

        with shared_test_lib.TempDirectory() as temp_directory:
            path = os.path.join(temp_directory, "xlsx.out")
            with open(path, "wb") as file_object:
                file_object.write(b"existing")

            with self.assertRaisesRegex(OSError, "already existing file"):
                output_module.Open(path=path)

            with open(path, "rb") as file_object:
                self.assertEqual(file_object.read(), b"existing")

    def testAdditionalAndCustomFields(self):
        """Tests the SetAdditionalFields and SetCustomFields functions."""
        output_mediator = self._CreateOutputMediator()
        output_module = xlsx.XLSXOutputModule()
        output_module.SetFields(["timestamp_desc"])
        output_module.SetAdditionalFields(["nonexistent"])
        output_module.SetCustomFields([("case_number", "42")])

        event, event_data, event_data_stream = (
            containers_test_lib.CreateEventFromValues(self._TEST_EVENTS[0])
        )
        field_values = output_module.GetFieldValues(
            output_mediator, event, event_data, event_data_stream, None
        )

        self.assertEqual(
            field_values,
            {
                "case_number": "42",
                "nonexistent": "-",
                "timestamp_desc": "Metadata Modification Time",
            },
        )

    def testWriteFieldValuesWithTruncatedValue(self):
        """Tests WriteFieldValues with a value that exceeds the cell limit."""
        output_mediator = self._CreateOutputMediator()
        output_module = xlsx.XLSXOutputModule()
        output_module.SetFields(["message"])

        with shared_test_lib.TempDirectory() as temp_directory:
            path = os.path.join(temp_directory, "xlsx.out")
            output_module.Open(path=path)

            try:
                output_module.WriteHeader(output_mediator)

                with self.assertLogs("output", level="WARNING") as log_context:
                    output_module.WriteFieldValues(
                        output_mediator, {"message": "A" * 32768}
                    )

            finally:
                output_module.Close()

            rows = self._GetSheetRows(path)

        self.assertIn("Truncated XLSX cell value at row 1", log_context.output[0])
        self.assertEqual(rows, [["message"], ["A" * 32767]])


if __name__ == "__main__":
    unittest.main()
