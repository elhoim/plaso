#!/usr/bin/env python3
"""Tests for the UserAssist Windows Registry plugin."""

import codecs
import unittest

from dfwinreg import definitions as dfwinreg_definitions
from dfwinreg import fake as dfwinreg_fake

from plaso.lib import errors
from plaso.parsers import mediator as parsers_mediator
from plaso.parsers.winreg_plugins import userassist

from tests.parsers.winreg_plugins import test_lib


class _TestUserAssistPluginWithReadError(userassist.UserAssistPlugin):
    """Test UserAssist plugin whose _ReadStructureFromByteStream fails."""

    # pylint: disable=unused-argument
    def _ReadStructureFromByteStream(
        self, byte_stream, file_offset, data_type_map, context=None
    ):
        """Raises ParseError to simulate a corrupt UserAssist entry."""
        raise errors.ParseError("corrupt entry")


class UserAssistPluginTest(test_lib.RegistryPluginTestCase):
    """Tests for the UserAssist Windows Registry plugin."""

    _TEST_GUIDS = [
        "{0D6D4F41-2994-4BA0-8FEF-620E43CD2812}",
        "{5E6AB780-7743-11CF-A12B-00AA004AE837}",
        "{75048700-EF1F-11D0-9888-006097DEACF9}",
        "{9E04CAB2-CC14-11DF-BB8C-A2F1DED72085}",
        "{A3D53349-6E61-4557-8FC7-0028EDCEEBF6}",
        "{B267E3AD-A825-4A09-82B9-EEC22AA3B847}",
        "{BCB48336-4DDD-48FF-BB0B-D3190DACB3E2}",
        "{CAA59E3C-4792-41A5-9909-6A6A8D32490E}",
        "{CEBFF5CD-ACE2-4F4F-9178-9926F41749EA}",
        "{F2A1CB5A-E3CC-4A2E-AF9D-505A7009D442}",
        "{F4E57C4B-2036-45F0-A9AB-443BCFE33D9F}",
        "{FA99DFC7-6AC2-453A-A5E2-5E2AFF4507BD}",
        "{01234567-89ab-cdef-0123-456789abcdef}",
    ]

    _USER_ASSIST_KEY_PATH = (
        "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\UserAssist"
    )

    def _CreateTestKey(self, value_names):
        """Creates a version 3 UserAssist GUID sub key for testing.

        Args:
          value_names (list[str]): names of the values in the Count sub key.

        Returns:
          dfwinreg.WinRegistryKey: Windows Registry key.
        """
        guid = self._TEST_GUIDS[2]
        registry_key = dfwinreg_fake.FakeWinRegistryKey(
            guid,
            key_path_prefix="HKEY_CURRENT_USER",
            relative_key_path=f"{self._USER_ASSIST_KEY_PATH:s}\\{guid:s}",
        )
        registry_value = dfwinreg_fake.FakeWinRegistryValue(
            "Version",
            data=b"\x03\x00\x00\x00",
            data_type=dfwinreg_definitions.REG_DWORD,
        )
        registry_key.AddValue(registry_value)

        count_key = dfwinreg_fake.FakeWinRegistryKey("Count")
        registry_key.AddSubkey("Count", count_key)

        for value_name in value_names:
            registry_value = dfwinreg_fake.FakeWinRegistryValue(
                value_name,
                data=(
                    b"\x01\x00\x00\x00\x06\x00\x00\x00\x80\x8d\x07\xf0\x1d\x15\xca\x01"
                ),
                data_type=dfwinreg_definitions.REG_BINARY,
            )
            count_key.AddValue(registry_value)

        return registry_key

    def _CreateTestSettingsKey(self, value_data):
        """Creates an UserAssist Settings key for testing.

        Args:
          value_data (bytes): data of the NoEncrypt value.

        Returns:
          dfwinreg.WinRegistryKey: Windows Registry key.
        """
        registry_key = dfwinreg_fake.FakeWinRegistryKey(
            "Settings",
            key_path_prefix="HKEY_CURRENT_USER",
            relative_key_path=f"{self._USER_ASSIST_KEY_PATH:s}\\Settings",
        )
        registry_value = dfwinreg_fake.FakeWinRegistryValue(
            "NoEncrypt",
            data=value_data,
            data_type=dfwinreg_definitions.REG_DWORD,
        )
        registry_key.AddValue(registry_value)

        return registry_key

    def _ParseValueNames(self, registry_key, settings_key=None):
        """Parses an UserAssist GUID sub key and retrieves the value names.

        Args:
          registry_key (dfwinreg.WinRegistryKey): UserAssist GUID sub key.
          settings_key (Optional[dfwinreg.WinRegistryKey]): UserAssist Settings key.

        Returns:
          list[str]: value names of the event data.
        """
        plugin = userassist.UserAssistPlugin()
        parser_mediator = parsers_mediator.ParserMediator()

        storage_writer = self._CreateStorageWriter()
        parser_mediator.SetStorageWriter(storage_writer)

        plugin.UpdateChainAndProcess(
            parser_mediator, registry_key, settings_key=settings_key
        )
        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        return [
            event_data.value_name
            for event_data in storage_writer.GetAttributeContainers("event_data")
        ]

    def testFilters(self):
        """Tests the FILTERS class attribute."""
        plugin = userassist.UserAssistPlugin()

        for guid in self._TEST_GUIDS:
            self._AssertFiltersOnKeyPath(
                plugin,
                "HKEY_CURRENT_USER",
                (
                    f"Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\"
                    f"UserAssist\\{guid:s}"
                ),
            )

        self._AssertFiltersOnKeyPath(
            plugin,
            "HKEY_CURRENT_USER",
            (
                f"Software\\Wow6432Node\\Microsoft\\Windows\\CurrentVersion\\Explorer\\"
                f"UserAssist\\{self._TEST_GUIDS[0]:s}"
            ),
        )

        self._AssertNotFiltersOnKeyPath(plugin, "HKEY_CURRENT_USER", "Bogus")

        for key_path in (
            self._USER_ASSIST_KEY_PATH,
            f"{self._USER_ASSIST_KEY_PATH:s}\\Settings",
            f"{self._USER_ASSIST_KEY_PATH:s}\\{self._TEST_GUIDS[0]:s}\\Count",
        ):
            self._AssertNotFiltersOnKeyPath(plugin, "HKEY_CURRENT_USER", key_path)

    def testProcessWithNoEncrypt(self):
        """Tests the Process function with the NoEncrypt setting."""
        value_names = ["UEME_CTLSESSION", "UEME_RUNPATH:C:\\Test.exe"]
        registry_key = self._CreateTestKey(value_names)

        settings_key = self._CreateTestSettingsKey(b"\x01\x00\x00\x00")
        self.assertEqual(
            self._ParseValueNames(registry_key, settings_key=settings_key),
            ["UEME_RUNPATH:C:\\Test.exe"],
        )

        value_names = ["HRZR_PGYFRFFVBA", "HRZR_EHACNGU:P:\\Grfg.rkr"]
        registry_key = self._CreateTestKey(value_names)

        settings_key = self._CreateTestSettingsKey(b"\x00\x00\x00\x00")
        self.assertEqual(
            self._ParseValueNames(registry_key, settings_key=settings_key),
            ["UEME_RUNPATH:C:\\Test.exe"],
        )
        self.assertEqual(
            self._ParseValueNames(registry_key), ["UEME_RUNPATH:C:\\Test.exe"]
        )

    def testProcessWithWindows7BetaNames(self):
        """Tests the Process function with Windows 7 beta obfuscated names."""
        # Names from the comments of:
        # https://blog.didierstevens.com/2009/01/18/quickpost-windows-7-beta-rot13-replaced-with-vigenere-great-joke/
        value_names = [
            "VATU_MMPRCXKTAE",
            "D:\\Mvxwsvq\\jpsvjft.ygs",
            "D:\\Mvxwsvq\\kjekkj32\\vgeidpu.lnr",
            "Nejhbchjs.Baypfcp.PymwpKzpuay",
        ]
        registry_key = self._CreateTestKey(value_names)

        self.assertEqual(
            self._ParseValueNames(registry_key),
            [
                "C:\\Windows\\regedit.exe",
                "C:\\Windows\\system32\\mspaint.exe",
                "Microsoft.Windows.MediaCenter",
            ],
        )

    def testProcessOnWinXP(self):
        """Tests the Process function on a Windows XP Registry file."""
        test_file_entry = self._GetTestFileEntry(["NTUSER.DAT"])
        key_path = (
            "HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\"
            "Explorer\\UserAssist\\{75048700-EF1F-11D0-9888-006097DEACF9}"
        )
        plugin = userassist.UserAssistPlugin()

        storage_writer = self._ParseKeyPathWithFileEntry(
            test_file_entry,
            key_path,
            plugin,
        )
        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 14)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "windows:registry:userassist",
            "key_path": f"{key_path:s}\\Count",
            "last_execution_time": "2009-08-04T15:11:22.8110676+00:00",
            "number_of_executions": 14,
            "value_name": "UEME_RUNPIDL:%csidl2%\\MSN.lnk",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessOnWindows8NtUserDat(self):
        """Tests the Process function on a Windows 8 NTUSER.DAT file."""
        test_file_entry = self._GetTestFileEntry(["regf", "NTUSER.DAT"])
        key_path = (
            "HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\"
            "Explorer\\UserAssist\\{CEBFF5CD-ACE2-4F4F-9178-9926F41749EA}"
        )
        plugin = userassist.UserAssistPlugin()

        storage_writer = self._ParseKeyPathWithFileEntry(
            test_file_entry,
            key_path,
            plugin,
        )
        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 9)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "application_focus_count": 8,
            "application_focus_duration": 842124,
            "data_type": "windows:registry:userassist",
            "key_path": f"{key_path:s}\\Count",
            "last_execution_time": "2016-10-09T19:58:01.7670000+00:00",
            "number_of_executions": 2,
            "value_name": "Microsoft.InternetExplorer.Default",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 2)
        self.CheckEventData(event_data, expected_event_values)

    def testExtractEventsErrorPaths(self):
        """Tests ExtractEvents warnings for invalid keys and values."""
        plugin = userassist.UserAssistPlugin()

        # Missing Version value.
        key_no_version = dfwinreg_fake.FakeWinRegistryKey("GUID")
        storage_writer = self._ParseKeyWithPlugin(key_no_version, plugin)
        self.assertEqual(
            storage_writer.GetNumberOfAttributeContainers("extraction_warning"), 1
        )

        # Non-integer Version value.
        key_bad_ver_type = dfwinreg_fake.FakeWinRegistryKey("GUID")
        key_bad_ver_type.AddValue(
            dfwinreg_fake.FakeWinRegistryValue(
                "Version",
                data="3\x00".encode("utf-16-le"),
                data_type=dfwinreg_definitions.REG_SZ,
            )
        )
        storage_writer = self._ParseKeyWithPlugin(key_bad_ver_type, plugin)
        self.assertEqual(
            storage_writer.GetNumberOfAttributeContainers("extraction_warning"), 1
        )

        # Unsupported Version value (4).
        key_bad_ver = dfwinreg_fake.FakeWinRegistryKey("GUID")
        key_bad_ver.AddValue(
            dfwinreg_fake.FakeWinRegistryValue(
                "Version",
                data=b"\x04\x00\x00\x00",
                data_type=dfwinreg_definitions.REG_DWORD_LE,
            )
        )
        storage_writer = self._ParseKeyWithPlugin(key_bad_ver, plugin)
        self.assertEqual(
            storage_writer.GetNumberOfAttributeContainers("extraction_warning"), 1
        )

        # Missing Count subkey.
        key_no_count = dfwinreg_fake.FakeWinRegistryKey("GUID")
        key_no_count.AddValue(
            dfwinreg_fake.FakeWinRegistryValue(
                "Version",
                data=b"\x03\x00\x00\x00",
                data_type=dfwinreg_definitions.REG_DWORD_LE,
            )
        )
        storage_writer = self._ParseKeyWithPlugin(key_no_count, plugin)
        self.assertEqual(
            storage_writer.GetNumberOfAttributeContainers("extraction_warning"), 1
        )

        # Count subkey with non-binary value, wrong-size binary, and parse error.
        key_with_count = dfwinreg_fake.FakeWinRegistryKey("GUID")
        key_with_count.AddValue(
            dfwinreg_fake.FakeWinRegistryValue(
                "Version",
                data=b"\x03\x00\x00\x00",
                data_type=dfwinreg_definitions.REG_DWORD_LE,
            )
        )
        count_subkey = dfwinreg_fake.FakeWinRegistryKey("Count")
        count_subkey.AddValue(
            dfwinreg_fake.FakeWinRegistryValue(
                "NonBinary",
                data="abc\x00".encode("utf-16-le"),
                data_type=dfwinreg_definitions.REG_SZ,
            )
        )
        count_subkey.AddValue(
            dfwinreg_fake.FakeWinRegistryValue(
                "WrongSize",
                data=b"\x00\x01",
                data_type=dfwinreg_definitions.REG_BINARY,
            )
        )
        count_subkey.AddValue(
            dfwinreg_fake.FakeWinRegistryValue(
                "ParseError",
                data=b"\x00" * 16,
                data_type=dfwinreg_definitions.REG_BINARY,
            )
        )
        key_with_count.AddSubkey("Count", count_subkey)

        error_plugin = _TestUserAssistPluginWithReadError()
        storage_writer = self._ParseKeyWithPlugin(key_with_count, error_plugin)

        self.assertEqual(
            storage_writer.GetNumberOfAttributeContainers("extraction_warning"), 3
        )

        # Version 5 known folder substitution and Windows path expansion.
        v5_key = dfwinreg_fake.FakeWinRegistryKey("GUID")
        v5_key.AddValue(
            dfwinreg_fake.FakeWinRegistryValue(
                "Version",
                data=b"\x05\x00\x00\x00",
                data_type=dfwinreg_definitions.REG_DWORD_LE,
            )
        )
        v5_count = dfwinreg_fake.FakeWinRegistryKey("Count")
        rot13_name = codecs.encode(
            "{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\cmd.exe", "rot-13"
        )
        v5_count.AddValue(
            dfwinreg_fake.FakeWinRegistryValue(
                rot13_name,
                data=b"\x00" * 72,
                data_type=dfwinreg_definitions.REG_BINARY,
            )
        )
        v5_key.AddSubkey("Count", v5_count)
        storage_writer = self._ParseKeyWithPlugin(v5_key, plugin)
        self.assertEqual(storage_writer.GetNumberOfAttributeContainers("event_data"), 1)
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.assertEqual(event_data.value_name, "%WINDIR%\\System32\\cmd.exe")


if __name__ == "__main__":
    unittest.main()
