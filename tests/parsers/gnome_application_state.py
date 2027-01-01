#!/usr/bin/env python3
"""Tests for the GNOME Shell application state (application_state) file parser."""

import unittest

from plaso.lib import errors
from plaso.parsers import gnome_application_state

from tests.parsers import test_lib


class GNOMEApplicationStateParserTest(test_lib.ParserTestCase):
    """Tests for the GNOME Shell application state (application_state) file parser."""

    def _ParseData(self, data):
        """Parses data with the GNOME Shell application state parser.

        Args:
          data (bytes): contents of the file.

        Returns:
          FakeStorageWriter: storage writer.
        """
        parser = gnome_application_state.GNOMEApplicationStateParser()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)
        file_object = self._CreateFileObject("application_state", data)

        parser.Parse(parser_mediator, file_object)

        return storage_writer

    def testParse(self):
        """Tests the Parse function."""
        parser = gnome_application_state.GNOMEApplicationStateParser()
        storage_writer = self._ParseFile(["gnome", "application_state"], parser)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 3)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "application_identifier": "org.gnome.Terminal.desktop",
            "data_type": "gnome:application_state:entry",
            "last_seen_time": "2026-01-05T14:15:12+00:00",
            "score": 1543.5,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

        # Test an application without a last seen time.
        expected_event_values = {
            "application_identifier": "org.gnome.Settings.desktop",
            "data_type": "gnome:application_state:entry",
            "last_seen_time": None,
            "score": 0.0,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 2)
        self.CheckEventData(event_data, expected_event_values)

    def testParseMultipleContexts(self):
        """Tests the Parse function with the layout of GNOME Shell 3.0."""
        storage_writer = self._ParseData(
            b'<?xml version="1.0"?>\n'
            b"<application-state>\n"
            b'  <context id="">\n'
            b'    <application id="first.desktop" open-window-count="1" score="2"'
            b' last-seen="1301922000"/>\n'
            b'  </context>  <context id="work">\n'
            b'    <application id="second.desktop" open-window-count="0" score="3"'
            b' last-seen="1301922060"/>\n'
            b"  </context>\n"
            b"</application-state>\n"
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 2)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

    def testParseMalformed(self):
        """Tests the Parse function with malformed files."""
        # Test with truncated XML.
        storage_writer = self._ParseData(
            b'<?xml version="1.0"?>\n<application-state>\n  <context id="">\n'
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 1)

        # Test with an unsupported last seen time and without a score.
        storage_writer = self._ParseData(
            b'<?xml version="1.0"?>\n<application-state>\n  <context id="">\n'
            b'    <application id="first.desktop" last-seen="bogus"/>\n'
            b"  </context>\n</application-state>\n"
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 1)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 2)

    def testParseOversizedNumber(self):
        """Tests the Parse function with oversized numbers."""
        # Test with an oversized score.
        storage_writer = self._ParseData(
            b'<?xml version="1.0"?>\n<application-state>\n  <context id="">\n'
            b'    <application id="first.desktop" score="'
            + b"1" * 5000
            + b'" last-seen="1"/>\n'
            b"  </context>\n</application-state>\n"
        )

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 1)

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.assertIsNone(event_data.score)

        # Test with an oversized last seen time.
        for number_of_digits in (11, 5000):
            number = b"1" * number_of_digits
            storage_writer = self._ParseData(
                b'<?xml version="1.0"?>\n<application-state>\n  <context id="">\n'
                b'    <application id="first.desktop" score="1" last-seen="'
                + number
                + b'"/>\n'
                b'    <application id="second.desktop" score="1" last-seen="1"/>\n'
                b"  </context>\n</application-state>\n"
            )

            number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
                "event_data"
            )
            self.assertEqual(number_of_event_data, 2)

            number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
                "extraction_warning"
            )
            self.assertEqual(number_of_warnings, 1)

    def testParseWrongFormat(self):
        """Tests the Parse function with other XML files."""
        for filename in ("ReAgent.xml", "typed_history.xml", "usage-history.xml"):
            parser = gnome_application_state.GNOMEApplicationStateParser()

            with self.assertRaises(errors.WrongParser):
                self._ParseFile([filename], parser)


if __name__ == "__main__":
    unittest.main()
