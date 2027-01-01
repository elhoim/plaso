#!/usr/bin/env python3
"""Tests for the Diagnosed Applications Windows Registry plugin."""

import unittest

from dfwinreg import fake as dfwinreg_fake

from plaso.parsers.winreg_plugins import diagnosed_applications

from tests.parsers.winreg_plugins import test_lib


class WindowsRegistryDiagnosedApplicationsPluginTest(test_lib.RegistryPluginTestCase):
    """Tests for the Diagnosed Applications Windows Registry plugin."""

    def testProcessValue(self):
        """Tests the Process function for Diagnosed Applications data."""
        test_file_entry = self._GetTestFileEntry(["SOFTWARE"])
        key_path = (
            "HKEY_LOCAL_MACHINE\\SOFTWARE\\Microsoft\\RADAR\\HeapLeakDetection\\"
            "DiagnosedApplications"
        )
        plugin = diagnosed_applications.DiagnosedApplicationsPlugin()

        storage_writer = self._ParseKeyPathWithFileEntry(
            test_file_entry,
            key_path,
            plugin,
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
            "data_type": "windows:registry:diagnosed_applications",
            "key_path": (
                "HKEY_LOCAL_MACHINE\\Software\\Microsoft\\RADAR\\HeapLeakDetection\\"
                "DiagnosedApplications\\TrustedInstaller.exe"
            ),
            "last_detection_time": "2011-09-17T13:21:44.0776364+00:00",
            "last_written_time": "2011-09-17T13:21:44.0776364+00:00",
            "process_name": "TrustedInstaller.exe",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessWithShortLastDetectionTime(self):
        """Tests the Process function with a truncated LastDetectionTime value."""
        subkey = dfwinreg_fake.FakeWinRegistryKey(
            "notepad.exe",
            values=[self._CreateBinaryValue("LastDetectionTime", b"\x01\x02\x03")],
        )
        registry_key = self._CreateRegistryKey(
            "HKEY_LOCAL_MACHINE\\Software\\Microsoft\\RADAR\\HeapLeakDetection\\"
            "DiagnosedApplications",
            subkeys=[subkey],
        )
        plugin = diagnosed_applications.DiagnosedApplicationsPlugin()

        storage_writer = self._ParseKeyWithPlugin(registry_key, plugin)

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(
            event_data,
            {"last_detection_time": None, "process_name": "notepad.exe"},
        )
        messages = self._GetWarningMessages(storage_writer)
        self.assertEqual(len(messages), 1)
        self.assertIn("unable to parse LastDetectionTime in key", messages[0])


if __name__ == "__main__":
    unittest.main()
