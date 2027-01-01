#!/usr/bin/env python3
"""Tests for the Terminal Server Windows Registry plugin."""

import unittest

from dfdatetime import filetime as dfdatetime_filetime
from dfwinreg import definitions as dfwinreg_definitions
from dfwinreg import fake as dfwinreg_fake

from plaso.parsers.winreg_plugins import terminal_server

from tests.parsers.winreg_plugins import test_lib


class TerminalServerClientPluginTest(test_lib.RegistryPluginTestCase):
    """Tests for the Terminal Server Client Connection plugin."""

    def _CreateTestKey(self):
        """Creates Registry keys and values for testing.

        Returns:
          dfwinreg.WinRegistryKey: a Windows Registry key.
        """
        filetime = dfdatetime_filetime.Filetime()
        filetime.CopyFromDateTimeString("2012-08-28 09:23:49.002031")
        registry_key = dfwinreg_fake.FakeWinRegistryKey(
            "Servers",
            key_path_prefix="HKEY_CURRENT_USER",
            last_written_time=filetime.timestamp,
            offset=865,
            relative_key_path=("Software\\Microsoft\\Terminal Server Client\\Servers"),
        )
        server_subkey_name = "myserver.com"
        server_subkey = dfwinreg_fake.FakeWinRegistryKey(
            server_subkey_name, last_written_time=filetime.timestamp, offset=1456
        )
        registry_key.AddSubkey(server_subkey_name, server_subkey)

        value_data = "DOMAIN\\username".encode("utf_16_le")
        registry_value = dfwinreg_fake.FakeWinRegistryValue(
            "UsernameHint",
            data=value_data,
            data_type=dfwinreg_definitions.REG_SZ,
            offset=1892,
        )
        server_subkey.AddValue(registry_value)

        return registry_key

    def testFilters(self):
        """Tests the FILTERS class attribute."""
        plugin = terminal_server.TerminalServerClientPlugin()

        self._AssertFiltersOnKeyPath(
            plugin,
            "HKEY_CURRENT_USER",
            "Software\\Microsoft\\Terminal Server Client\\Servers",
        )
        self._AssertFiltersOnKeyPath(
            plugin,
            "HKEY_CURRENT_USER",
            "Software\\Microsoft\\Terminal Server Client\\Default\\AddIns\\RDPDR",
        )
        self._AssertNotFiltersOnKeyPath(plugin, "HKEY_CURRENT_USER", "Bogus")

    def testProcess(self):
        """Tests the Process function."""
        registry_key = self._CreateTestKey()

        plugin = terminal_server.TerminalServerClientPlugin()
        storage_writer = self._ParseKeyWithPlugin(registry_key, plugin)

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

        expected_key_path = (
            "HKEY_CURRENT_USER\\Software\\Microsoft\\Terminal Server Client\\Servers"
        )
        expected_event_values = {
            "data_type": "windows:registry:mstsc:connection",
            "key_path": f"{expected_key_path:s}\\myserver.com",
            "last_written_time": "2012-08-28T09:23:49.0020310+00:00",
            "username": "DOMAIN\\username",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

        expected_event_values = {
            "data_type": "windows:registry:key_value",
            "key_path": expected_key_path,
            "last_written_time": "2012-08-28T09:23:49.0020310+00:00",
            "values": None,
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 1)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessWithoutUsernameHint(self):
        """Tests the Process function with sub keys without a username."""
        registry_key = self._CreateRegistryKey(
            "HKEY_CURRENT_USER\\Software\\Microsoft\\Terminal Server Client\\"
            "Servers",
            subkeys=[
                dfwinreg_fake.FakeWinRegistryKey("myserver"),
                dfwinreg_fake.FakeWinRegistryKey(
                    "other",
                    values=[self._CreateIntegerValue("UsernameHint", 1)],
                ),
            ],
        )
        plugin = terminal_server.TerminalServerClientPlugin()

        storage_writer = self._ParseKeyWithPlugin(registry_key, plugin)

        event_data_list = list(storage_writer.GetAttributeContainers("event_data"))
        self.assertEqual(
            [event_data.data_type for event_data in event_data_list],
            [
                "windows:registry:mstsc:connection",
                "windows:registry:mstsc:connection",
                "windows:registry:key_value",
            ],
        )
        self.assertEqual(
            [event_data.username for event_data in event_data_list[:2]],
            ["N/A", "N/A"],
        )


class TerminalServerClientMRUPluginTest(test_lib.RegistryPluginTestCase):
    """Tests for the Terminal Server Client Connection MRU plugin."""

    def _CreateTestKey(self):
        """Creates Registry keys and values for testing.

        Returns:
          dfwinreg.WinRegistryKey: a Windows Registry key.
        """
        filetime = dfdatetime_filetime.Filetime()
        filetime.CopyFromDateTimeString("2012-08-28 09:23:49.002031")
        registry_key = dfwinreg_fake.FakeWinRegistryKey(
            "Default",
            key_path_prefix="HKEY_CURRENT_USER",
            last_written_time=filetime.timestamp,
            offset=1456,
            relative_key_path=("Software\\Microsoft\\Terminal Server Client\\Default"),
        )
        value_data = "192.168.16.60".encode("utf_16_le")
        registry_value = dfwinreg_fake.FakeWinRegistryValue(
            "MRU0", data=value_data, data_type=dfwinreg_definitions.REG_SZ, offset=1892
        )
        registry_key.AddValue(registry_value)

        value_data = "computer.domain.com".encode("utf_16_le")
        registry_value = dfwinreg_fake.FakeWinRegistryValue(
            "MRU1", data=value_data, data_type=dfwinreg_definitions.REG_SZ, offset=612
        )
        registry_key.AddValue(registry_value)

        return registry_key

    def testProcess(self):
        """Tests the Process function."""
        registry_key = self._CreateTestKey()

        plugin = terminal_server.TerminalServerClientMRUPlugin()
        storage_writer = self._ParseKeyWithPlugin(registry_key, plugin)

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

        expected_key_path = (
            "HKEY_CURRENT_USER\\Software\\Microsoft\\Terminal Server Client\\Default"
        )
        expected_event_values = {
            "data_type": "windows:registry:mstsc:mru",
            "entries": "MRU0: 192.168.16.60 MRU1: computer.domain.com",
            "key_path": expected_key_path,
            "last_written_time": "2012-08-28T09:23:49.0020310+00:00",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessWithUnsupportedValues(self):
        """Tests the Process function with values that are skipped."""
        registry_key = self._CreateRegistryKey(
            "HKEY_CURRENT_USER\\Software\\Microsoft\\Terminal Server Client\\Default",
            values=[
                self._CreateStringValue("", "default"),
                self._CreateIntegerValue("MRU0", 1),
                self._CreateStringValue("MRU1", ""),
                self._CreateStringValue("MRU2", "192.168.1.1"),
            ],
        )
        plugin = terminal_server.TerminalServerClientMRUPlugin()

        storage_writer = self._ParseKeyWithPlugin(registry_key, plugin)

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.assertEqual(event_data.entries, "MRU2: 192.168.1.1")


if __name__ == "__main__":
    unittest.main()
