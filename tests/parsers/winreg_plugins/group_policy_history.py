#!/usr/bin/env python3
"""Tests for the Group Policy History Windows Registry plugin."""

import unittest

from dfdatetime import filetime as dfdatetime_filetime

from dfwinreg import definitions as dfwinreg_definitions
from dfwinreg import fake as dfwinreg_fake

from plaso.parsers import winreg_parser
from plaso.parsers.winreg_plugins import group_policy_history

from tests.parsers.winreg_plugins import test_lib


class GroupPolicyHistoryPluginTest(test_lib.RegistryPluginTestCase):
    """Tests for the Group Policy History Windows Registry plugin."""

    _EXTENSION_IDENTIFIER = "{35378EAC-683F-11D2-A89A-00C04FBBCFA2}"

    _GROUP_POLICY_KEY_PATH = (
        "Software\\Microsoft\\Windows\\CurrentVersion\\Group Policy"
    )

    def _CreateTestKey(self, key_path_prefix, relative_key_path):
        """Creates a Registry key and values for testing.

        Args:
          key_path_prefix (str): Windows Registry key path prefix.
          relative_key_path (str): relative Windows Registry key path.

        Returns:
          dfwinreg.WinRegistryKey: a Windows Registry key.
        """
        filetime = dfdatetime_filetime.Filetime()
        filetime.CopyFromDateTimeString("2012-08-28 09:23:49.002031")

        _, _, name = relative_key_path.rpartition("\\")
        registry_key = dfwinreg_fake.FakeWinRegistryKey(
            name,
            key_path_prefix=key_path_prefix,
            last_written_time=filetime.timestamp,
            relative_key_path=relative_key_path,
        )
        for value_name in ("DisplayName", "GPOName"):
            registry_value = dfwinreg_fake.FakeWinRegistryValue(
                value_name,
                data="Local Group Policy".encode("utf_16_le"),
                data_type=dfwinreg_definitions.REG_SZ,
            )
            registry_key.AddValue(registry_value)

        registry_value = dfwinreg_fake.FakeWinRegistryValue(
            "GPOLink",
            data=b"\x01\x00\x00\x00",
            data_type=dfwinreg_definitions.REG_DWORD,
        )
        registry_key.AddValue(registry_value)

        return registry_key

    def testFilters(self):
        """Tests the FILTERS class attribute."""
        plugin = group_policy_history.GroupPolicyHistoryPlugin()

        entry_key_path = f"History\\{self._EXTENSION_IDENTIFIER:s}\\0"
        for key_path_prefix, sub_key_path, expected_result in (
            ("HKEY_CURRENT_USER", entry_key_path, True),
            ("HKEY_LOCAL_MACHINE", entry_key_path, True),
            ("HKEY_LOCAL_MACHINE", f"S-1-5-21-1-2-3-1105\\{entry_key_path:s}", True),
            ("HKEY_LOCAL_MACHINE", "History", False),
            ("HKEY_LOCAL_MACHINE", f"History\\{self._EXTENSION_IDENTIFIER:s}", False),
            ("HKEY_LOCAL_MACHINE", f"{entry_key_path:s}\\1", False),
            (
                "HKEY_LOCAL_MACHINE",
                f"S-1-5-21-1-2-3-1105\\Shadow\\{self._EXTENSION_IDENTIFIER:s}\\0",
                False,
            ),
            ("HKEY_LOCAL_MACHINE", "State\\Machine\\GPO-List\\0", False),
        ):
            relative_key_path = f"{self._GROUP_POLICY_KEY_PATH:s}\\{sub_key_path:s}"
            registry_key = self._CreateTestKey(key_path_prefix, relative_key_path)

            result = self._CheckFiltersOnKeyPath(plugin, registry_key)
            self.assertEqual(result, expected_result, registry_key.path)

        # Test with a key without values.
        self._AssertNotFiltersOnKeyPath(
            plugin,
            "HKEY_LOCAL_MACHINE",
            f"{self._GROUP_POLICY_KEY_PATH:s}\\{entry_key_path:s}",
        )

    def testProcess(self):
        """Tests the Process function on a virtual key."""
        registry_key = self._CreateTestKey(
            "HKEY_CURRENT_USER",
            f"{self._GROUP_POLICY_KEY_PATH:s}\\History\\"
            f"{self._EXTENSION_IDENTIFIER:s}\\0",
        )
        plugin = group_policy_history.GroupPolicyHistoryPlugin()
        storage_writer = self._ParseKeyWithPlugin(registry_key, plugin)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 1)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "windows:registry:group_policy_history",
            "directory_service_path": None,
            "display_name": "Local Group Policy",
            "extension_identifier": self._EXTENSION_IDENTIFIER,
            "file_system_path": None,
            "key_path": registry_key.path,
            "last_written_time": "2012-08-28T09:23:49.0020310+00:00",
            "link": None,
            "link_type": 1,
            "name": "Local Group Policy",
            "values": None,
            "version": None,
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessWithSoftware(self):
        """Tests the Process function on a SOFTWARE file."""
        test_file_entry = self._GetTestFileEntry(["SOFTWARE"])
        key_path = (
            f"HKEY_LOCAL_MACHINE\\{self._GROUP_POLICY_KEY_PATH:s}\\History\\"
            f"{self._EXTENSION_IDENTIFIER:s}\\0"
        )
        plugin = group_policy_history.GroupPolicyHistoryPlugin()
        storage_writer = self._ParseKeyPathWithFileEntry(
            test_file_entry, key_path, plugin
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 1)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)

        value_names = [name for name, _, _ in event_data.values]
        self.assertEqual(sorted(value_names), ["Extensions", "Options", "lParam"])

        expected_event_values = {
            "data_type": "windows:registry:group_policy_history",
            "directory_service_path": (
                "LDAP://CN=Machine,CN={31B2F340-016D-11D2-945F-00C04FB984F9},"
                "CN=Policies,CN=System,DC=shieldbase,DC=local"
            ),
            "display_name": "Default Domain Policy",
            "extension_identifier": self._EXTENSION_IDENTIFIER,
            "file_system_path": (
                "\\\\shieldbase.local\\sysvol\\shieldbase.local\\Policies\\"
                "{31B2F340-016D-11D2-945F-00C04FB984F9}\\Machine"
            ),
            "key_path": key_path,
            "last_written_time": "2011-08-30T18:47:11.1872755+00:00",
            "link": "LDAP://DC=shieldbase,DC=local",
            "link_type": 3,
            "name": "{31B2F340-016D-11D2-945F-00C04FB984F9}",
            "version": 5177423,
        }
        self.CheckEventData(event_data, expected_event_values)

    def testParseNTUserDat(self):
        """Tests the plugin is used by the parser on a NTUSER.DAT file."""
        parser = winreg_parser.WinRegistryParser()
        parser.EnablePlugins(["windows_group_policy_history"])
        storage_writer = self._ParseFile(["NTUSER-WIN7.DAT"], parser)

        key_paths = [
            event_data.key_path
            for event_data in storage_writer.GetAttributeContainers("event_data")
            if event_data.data_type == "windows:registry:group_policy_history"
        ]
        self.assertEqual(len(key_paths), 3)


if __name__ == "__main__":
    unittest.main()
