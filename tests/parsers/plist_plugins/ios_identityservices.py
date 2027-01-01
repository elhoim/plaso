#!/usr/bin/env python3
"""Tests for the iOS identityservices plist plugin."""

import unittest

from plaso.parsers.plist_plugins import ios_identityservices

from tests.parsers.plist_plugins import test_lib


class IOSIdstatusachePlistPluginTest(test_lib.PlistPluginTestCase):
    """Tests for the iOS identityservices plist plugin."""

    def testProcess(self):
        """Tests the Process function."""
        plist_name = "com.apple.identityservices.idstatuscache.plist"

        plugin = ios_identityservices.IOSIdstatusachePlistPlugin()
        storage_writer = self._ParsePlistFileWithPlugin(
            plugin, ["ios", plist_name], plist_name
        )
        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 40)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "apple_identifier": "tel:+13233208923",
            "data_type": "ios:idstatuscache:lookup",
            "lookup_time": "2021-02-20T01:00:30.799723+00:00",
            "process_name": "com.apple.private.alloy.tincan.audio",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 9)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessWithUnsupportedValues(self):
        """Tests the Process function with values of unsupported types."""
        plugin = ios_identityservices.IOSIdstatusachePlistPlugin()

        top_level = {
            "com.apple.madrid": {
                "mailto:first@example.com": "unsupported",
                "mailto:second@example.com": {"LookupDate": "unsupported"},
            }
        }
        storage_writer = self._ParsePlistWithPlugin(
            plugin, "com.apple.identityservices.idstatuscache.plist", top_level
        )
        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 1)

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.assertEqual(event_data.apple_identifier, "mailto:second@example.com")
        self.assertIsNone(event_data.lookup_time)


if __name__ == "__main__":
    unittest.main()
