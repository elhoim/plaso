#!/usr/bin/env python3
"""Tests for the LastShutdown value plugin."""

import unittest

from plaso.parsers.winreg_plugins import shutdown

from tests.parsers.winreg_plugins import test_lib


class ShutdownWindowsRegistryPluginTest(test_lib.RegistryPluginTestCase):
    """Tests for the LastShutdown value plugin."""

    def testFilters(self):
        """Tests the FILTERS class attribute."""
        plugin = shutdown.ShutdownWindowsRegistryPlugin()

        self._AssertFiltersOnKeyPath(
            plugin, "HKEY_LOCAL_MACHINE\\System", "ControlSet001\\Control\\Windows"
        )
        self._AssertNotFiltersOnKeyPath(plugin, "HKEY_LOCAL_MACHINE\\System", "Bogus")

    def testProcess(self):
        """Tests the Process function."""
        test_file_entry = self._GetTestFileEntry(["SYSTEM"])
        key_path = "HKEY_LOCAL_MACHINE\\System\\ControlSet001\\Control\\Windows"
        plugin = shutdown.ShutdownWindowsRegistryPlugin()

        storage_writer = self._ParseKeyPathWithFileEntry(
            test_file_entry,
            key_path,
            plugin,
        )
        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 2)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "windows:registry:shutdown",
            "key_path": key_path,
            "last_shutdown_time": "2012-04-04T01:58:40.8392499+00:00",
            "value_name": "ShutdownTime",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessWithDamagedShutdownTime(self):
        """Tests the Process function with a damaged ShutdownTime value."""
        plugin = shutdown.ShutdownWindowsRegistryPlugin()

        for registry_value, expected_message in (
            (
                test_lib.TestUnreadableWinRegistryValue("ShutdownTime"),
                "Unable to retrieve value data from value: ShutdownTime",
            ),
            (
                self._CreateBinaryValue("ShutdownTime", b"\x01\x02"),
                "unable to determine shutdown timestamp with error:",
            ),
        ):
            registry_key = self._CreateRegistryKey(
                "HKEY_LOCAL_MACHINE\\System\\ControlSet001\\Control\\Windows",
                values=[registry_value],
            )

            storage_writer = self._ParseKeyWithPlugin(registry_key, plugin)

            event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
            self.assertIsNone(event_data.last_shutdown_time)
            self.assertEqual(event_data.value_name, "ShutdownTime")
            self.assertEqual(
                storage_writer.GetNumberOfAttributeContainers("recovery_warning"), 0
            )
            messages = self._GetWarningMessages(storage_writer)
            self.assertTrue(messages[0].startswith(expected_message), messages[0])


if __name__ == "__main__":
    unittest.main()
