#!/usr/bin/env python3
"""Tests for the MacOS launchd plist plugin."""

import unittest

from plaso.parsers.plist_plugins import launchd

from tests.parsers.plist_plugins import test_lib


class MacOSLaunchdPlistPluginTest(test_lib.PlistPluginTestCase):
    """Tests for the MacOS launchd plist plugin."""

    def testProcess(self):
        """Tests the Process function."""
        plist_name = "launchd.plist"

        plugin = launchd.MacOSLaunchdPlistPlugin()
        storage_writer = self._ParsePlistFileWithPlugin(
            plugin, ["plist", plist_name], plist_name
        )
        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 1)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "macos:launchd:entry",
            "group_name": "nobody",
            "name": "com.foobar.test",
            "program": "/Test --flag arg1",
            "username": "nobody",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessMinimal(self):
        """Tests the Process function."""
        plist_name = "launchd.minimal.plist"

        plugin = launchd.MacOSLaunchdPlistPlugin()
        storage_writer = self._ParsePlistFileWithPlugin(
            plugin, ["plist", plist_name], plist_name
        )
        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 1)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "macos:launchd:entry",
            "name": "foo",
            "program": "/usr/bin/true",
            "username": None,
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessNoProgram(self):
        """Tests the Process function."""
        plist_name = "launchd.noprogram.plist"

        plugin = launchd.MacOSLaunchdPlistPlugin()
        storage_writer = self._ParsePlistFileWithPlugin(
            plugin, ["plist", plist_name], plist_name
        )
        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 1)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "macos:launchd:entry",
            "name": "foo",
            "program": "/usr/bin/true",
            "username": None,
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testCheckRequiredFormatAndProcessWithoutProgram(self):
        """Tests CheckRequiredFormat and Process without a supported program."""
        plugin = launchd.MacOSLaunchdPlistPlugin()

        self.assertTrue(plugin.CheckRequiredFormat({"Label": "a", "Program": "b"}))
        self.assertTrue(
            plugin.CheckRequiredFormat({"Label": "a", "ProgramArguments": ["b"]})
        )
        self.assertFalse(plugin.CheckRequiredFormat({"Label": "a"}))
        self.assertFalse(plugin.CheckRequiredFormat({"Program": "b"}))

        storage_writer = self._ParsePlistWithPlugin(
            plugin,
            "launchd.plist",
            {"Label": "label", "Program": 1, "ProgramArguments": [2]},
        )
        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 0)


if __name__ == "__main__":
    unittest.main()
