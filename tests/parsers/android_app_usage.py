#!/usr/bin/env python3
"""Tests for the Android Application Usage history parsers."""

import unittest

from plaso.lib import errors
from plaso.parsers import android_app_usage

from tests.parsers import test_lib


class AndroidAppUsageParserTest(test_lib.ParserTestCase):
    """Tests for the Android Application Usage History parser."""

    def testParse(self):
        """Tests the Parse function."""
        parser = android_app_usage.AndroidAppUsageParser()
        storage_writer = self._ParseFile(["usage-history.xml"], parser)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 28)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "component": "com.sec.android.widgetapp.ap.hero.accuweather.menu.MenuAdd",
            "data_type": "android:app_usage",
            "last_resume_time": "2013-12-09T19:28:33.047+00:00",
            "package": "com.sec.android.widgetapp.ap.hero.accuweather",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 22)
        self.CheckEventData(event_data, expected_event_values)

    def testParseFileObjectWithUnsupportedFile(self):
        """Tests the ParseFileObject function with unsupported files."""
        parser = android_app_usage.AndroidAppUsageParser()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        test_data_per_error_message = [
            (b"<usage-history/>", "not XML"),
            (b'<?xml version="1.0"?>\n<other-history/>', "wrong XML root key"),
            (b'<?xml version="1.0"?>\n<usage-history>', "Unable to parse"),
            (
                b'<?xml version="1.0"?><!DOCTYPE d [<!ENTITY e "v">]>\n'
                b"<usage-history/>",
                "Unable to parse",
            ),
        ]
        for data, error_message in test_data_per_error_message:
            file_object = self._CreateFileObject("usage-history.xml", data)
            with self.assertRaisesRegex(errors.WrongParser, error_message):
                parser.ParseFileObject(parser_mediator, file_object)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 0)

    def testParseFileObjectWithCorruptedValues(self):
        """Tests the ParseFileObject function with corrupted last resume times."""
        parser = android_app_usage.AndroidAppUsageParser()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        file_object = self._CreateFileObject(
            "usage-history.xml",
            (
                b'<?xml version="1.0"?>\n'
                b'<usage-history><pkg name="package">'
                b'<comp name="missing"/>'
                b'<comp name="unsupported" lrt="yesterday"/>'
                b'<comp name="valid" lrt="1386617313047"/>'
                b"</pkg></usage-history>"
            ),
        )
        parser.ParseFileObject(parser_mediator, file_object)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 3)

        warning_messages = [
            warning.message
            for warning in storage_writer.GetAttributeContainers("extraction_warning")
        ]
        self.assertEqual(
            warning_messages,
            [
                "missing last resume time.",
                "unsupported last resume time: yesterday.",
            ],
        )

        expected_values = [
            ("missing", None, True),
            ("unsupported", None, True),
            ("valid", "2013-12-09T19:28:33.047+00:00", False),
        ]
        for index, (component, last_resume_time, corrupted) in enumerate(
            expected_values
        ):
            event_data = storage_writer.GetAttributeContainerByIndex(
                "event_data", index
            )
            expected_event_values = {
                "component": component,
                "last_resume_time": last_resume_time,
                "package": "package",
            }
            self.CheckEventData(event_data, expected_event_values)
            self.assertEqual(getattr(event_data, "_corrupted"), corrupted)


if __name__ == "__main__":
    unittest.main()
