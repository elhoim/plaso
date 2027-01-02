#!/usr/bin/env python3
"""Tests for the JSON-L parser plugin for iOS application privacy reports."""

import unittest

from plaso.parsers.jsonl_plugins import ios_app_privacy

from tests.parsers.jsonl_plugins import test_lib


class IOSAppPrivacPluginTest(test_lib.JSONLPluginTestCase):
    """Tests for the JSON-L parser plugin for iOS application privacy reports."""

    def testProcess(self):
        """Tests for the Process function."""
        plugin = ios_app_privacy.IOSAppPrivacPlugin()
        storage_writer = self._ParseJSONLFileWithPlugin(
            ["ios_app_privacy_report.ndjson"], plugin
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 72)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        # Test access event data.
        expected_event_values = {
            "accessor_identifier": "com.apple.mobileslideshow",
            "accessor_identifier_type": "bundleID",
            "data_type": "ios:app_privacy:access",
            "recorded_time": "2022-04-27T10:53:24.555000-04:00",
            "resource_category": "photos",
            "resource_identifier": "0E0134C2-8E0C-40AD-8620-099F6D9C0BEB",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

        # Test network activity event data.
        expected_event_values = {
            "bundle_identifier": "com.apple.mobilecal",
            "data_type": "ios:app_privacy:network",
            "domain": "calendars.icloud.com",
            "recorded_time": "2022-04-27T10:59:33.170000-04:00",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 8)
        self.CheckEventData(event_data, expected_event_values)

    def testParseRecordWithUnsupportedValues(self):
        """Tests the _ParseRecord function with unsupported values."""
        plugin = ios_app_privacy.IOSAppPrivacPlugin()

        storage_writer = self._ParseRecordWithPlugin(
            plugin, {"type": "access", "accessor": "unsupported", "category": "camera"}
        )
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.assertEqual(event_data.resource_category, "camera")
        self.assertIsNone(event_data.accessor_identifier)

        test_cases = [
            ({}, "Missing event type."),
            ({"type": "other"}, "Unsupported event type: other."),
        ]
        for json_dict, expected_message in test_cases:
            storage_writer = self._ParseRecordWithPlugin(plugin, json_dict)

            number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
                "event_data"
            )
            self.assertEqual(number_of_event_data, 0)

            number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
                "extraction_warning"
            )
            self.assertEqual(number_of_warnings, 1)

            warning = storage_writer.GetAttributeContainerByIndex(
                "extraction_warning", 0
            )
            self.assertEqual(warning.message, expected_message)

    def testCheckRequiredFormatWithUnsupportedRecords(self):
        """Tests the CheckRequiredFormat function with unsupported records."""
        plugin = ios_app_privacy.IOSAppPrivacPlugin()

        access_record = {
            "accessor": {"identifier": "com.example"},
            "category": "camera",
            "timeStamp": "2022-02-09T03:04:54Z",
            "type": "access",
        }
        network_record = {
            "bundleID": "com.example",
            "domain": "example.com",
            "timeStamp": "2022-02-09T03:04:54Z",
            "type": "networkActivity",
        }
        self.assertTrue(plugin.CheckRequiredFormat(access_record))
        self.assertTrue(plugin.CheckRequiredFormat(network_record))

        unsupported_records = [
            dict(access_record, type="other"),
            dict(access_record, accessor="com.example"),
            dict(access_record, accessor={}),
            dict(access_record, category=""),
            dict(access_record, timeStamp="yesterday"),
            dict(network_record, domain=""),
            dict(network_record, bundleID=""),
        ]
        for json_dict in unsupported_records:
            self.assertFalse(plugin.CheckRequiredFormat(json_dict), json_dict)


if __name__ == "__main__":
    unittest.main()
