#!/usr/bin/env python3
"""Tests for the BagMRU Windows Registry plugin."""

import struct
import unittest

from plaso.parsers.winreg_plugins import bagmru

from tests.parsers.winreg_plugins import test_lib


class TestBagMRUWindowsRegistryPlugin(test_lib.RegistryPluginTestCase):
    """Tests for the BagMRU plugin."""

    def testFilters(self):
        """Tests the FILTERS class attribute."""
        plugin = bagmru.BagMRUWindowsRegistryPlugin()

        self._AssertFiltersOnKeyPath(
            plugin, "HKEY_CURRENT_USER", "Software\\Microsoft\\Windows\\Shell\\BagMRU"
        )
        self._AssertFiltersOnKeyPath(
            plugin,
            "HKEY_CURRENT_USER",
            "Software\\Microsoft\\Windows\\ShellNoRoam\\BagMRU",
        )
        self._AssertFiltersOnKeyPath(
            plugin,
            "HKEY_CURRENT_USER\\Software\\Classes",
            "Local Settings\\Software\\Microsoft\\Windows\\Shell\\BagMRU",
        )
        self._AssertFiltersOnKeyPath(
            plugin,
            "HKEY_CURRENT_USER\\Software\\Classes",
            "Local Settings\\Software\\Microsoft\\Windows\\ShellNoRoam\\BagMRU",
        )
        self._AssertFiltersOnKeyPath(
            plugin,
            "HKEY_CURRENT_USER",
            "Local Settings\\Software\\Microsoft\\Windows\\Shell\\BagMRU",
        )
        self._AssertFiltersOnKeyPath(
            plugin,
            "HKEY_CURRENT_USER",
            "Local Settings\\Software\\Microsoft\\Windows\\ShellNoRoam\\BagMRU",
        )
        self._AssertNotFiltersOnKeyPath(plugin, "HKEY_CURRENT_USER", "Bogus")

    def testProcessWithNtUserDat(self):
        """Tests the Process function on a NTUSER.DAT file."""
        test_file_entry = self._GetTestFileEntry(["regf", "NTUSER.DAT"])
        key_path = "HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\Shell\\BagMRU"
        plugin = bagmru.BagMRUWindowsRegistryPlugin()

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
            "data_type": "windows:registry:bagmru",
            "entries": None,
            "key_path": key_path,
            "last_written_time": "2016-10-05T09:02:55.6114658+00:00",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessWithUsrClassDat(self):
        """Tests the Process function on an UsrClass.dat file."""
        test_file_entry = self._GetTestFileEntry(["regf", "UsrClass.dat"])
        key_path = (
            "HKEY_CURRENT_USER\\Software\\Classes\\Local Settings\\Software\\"
            "Microsoft\\Windows\\Shell\\BagMRU"
        )
        plugin = bagmru.BagMRUWindowsRegistryPlugin()

        storage_writer = self._ParseKeyPathWithFileEntry(
            test_file_entry,
            key_path,
            plugin,
        )
        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 7)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "windows:registry:bagmru",
            "entries": (
                "Index: 1 [MRU Value 0]: Shell item path: <Control Panel> "
                "Index: 2 [MRU Value 1]: Shell item path: <My Computer>"
            ),
            "key_path": key_path,
            "last_written_time": "2016-10-09T20:04:37.8092483+00:00",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

        expected_event_values = {
            "data_type": "windows:registry:bagmru",
            "entries": None,
            "key_path": f"{key_path:s}\\1\\0",
            "last_written_time": "2016-10-09T19:59:07.2344283+00:00",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 6)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessWithDamagedValues(self):
        """Tests the Process function with damaged entry values."""
        key_path = "HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\Shell\\BagMRU"
        # Entries 0, 1 and 2, a terminator and entry 3 after the terminator.
        mrulistex_data = struct.pack("<5i", 0, 1, 2, -1, 3)
        registry_key = self._CreateRegistryKey(
            key_path,
            values=[
                self._CreateBinaryValue("MRUListEx", mrulistex_data),
                self._CreateStringValue("1", "not binary"),
                # A shell item of which the size exceeds that of the data.
                self._CreateBinaryValue("2", b"\x10\x00\x00"),
                self._CreateBinaryValue("3", b""),
            ],
        )
        plugin = bagmru.BagMRUWindowsRegistryPlugin()

        storage_writer = self._ParseKeyWithPlugin(registry_key, plugin)

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(
            event_data,
            {
                "entries": (
                    "Index: 1 [MRU Value 0]: Shell item path: N/A "
                    "Index: 2 [MRU Value 1]: Shell item path: N/A "
                    "Index: 3 [MRU Value 2]: Shell item path: N/A "
                    "Index: 5 [MRU Value 3]: Shell item path: N/A"
                ),
                "key_path": key_path,
            },
        )
        messages = " | ".join(self._GetWarningMessages(storage_writer))
        self.assertIn("Missing MRUListEx entry value: 0 in key", messages)
        self.assertIn("Non-binary MRUListEx entry value: 1 in key", messages)
        self.assertIn(
            "unable to parse shell item list for MRUListEx entry: 2", messages
        )
        self.assertIn("found additional MRUListEx entries after terminator", messages)
        for entry_number in range(4):
            self.assertIn(f"Missing BagMRU sub key: {entry_number:d} in key", messages)

    def testProcessWithoutEntries(self):
        """Tests the Process function with absent, empty or damaged MRUListEx."""
        key_path = "HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\Shell\\BagMRU"
        plugin = bagmru.BagMRUWindowsRegistryPlugin()

        for values, number_of_warnings in (
            ([], 0),
            ([self._CreateBinaryValue("MRUListEx", b"")], 0),
            ([self._CreateBinaryValue("MRUListEx", b"\x01")], 1),
        ):
            registry_key = self._CreateRegistryKey(key_path, values=values)

            storage_writer = self._ParseKeyWithPlugin(registry_key, plugin)

            self.assertEqual(
                storage_writer.GetNumberOfAttributeContainers("event_data"), 0
            )
            messages = self._GetWarningMessages(storage_writer)
            self.assertEqual(len(messages), number_of_warnings)
            for message in messages:
                self.assertTrue(
                    message.startswith("unable to parse MRUListEx value with error:")
                )


if __name__ == "__main__":
    unittest.main()
