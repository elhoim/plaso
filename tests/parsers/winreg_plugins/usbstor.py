#!/usr/bin/env python3
"""Tests for the USBStor Windows Registry plugin."""

import struct
import unittest

from dfwinreg import fake as dfwinreg_fake

from plaso.lib import errors
from plaso.parsers.winreg_plugins import usbstor

from tests.parsers.winreg_plugins import test_lib


class _TestUSBStorPluginWithParseError(usbstor.USBStorPlugin):
    """Test USBStor plugin of which parsing a device key fails."""

    def _ParseDeviceKey(self, parser_mediator, device_key):
        """Raises ParseError to simulate a damaged device key."""
        raise errors.ParseError("damaged device key")


class USBStorPlugin(test_lib.RegistryPluginTestCase):
    """Tests for the USBStor Windows Registry plugin."""

    def _CreatePropertySetKey(self, name, properties):
        """Creates a fake property set key.

        Args:
          name (str): name of the property set key.
          properties (dict[str, tuple[bytes, bytes]]): data of the Type and Data
              values per property key name.

        Returns:
          dfwinreg.FakeWinRegistryKey: property set key.
        """
        property_keys = []
        for property_name, (type_data, data) in properties.items():
            values = [
                self._CreateBinaryValue("Data", data),
                self._CreateBinaryValue("Type", type_data),
            ]
            value_key = dfwinreg_fake.FakeWinRegistryKey("00000000", values=values)
            property_keys.append(
                dfwinreg_fake.FakeWinRegistryKey(property_name, subkeys=[value_key])
            )

        return dfwinreg_fake.FakeWinRegistryKey(name, subkeys=property_keys)

    def testFilters(self):
        """Tests the FILTERS class attribute."""
        plugin = usbstor.USBStorPlugin()

        self._AssertFiltersOnKeyPath(
            plugin, "HKEY_LOCAL_MACHINE\\System", "ControlSet001\\Enum\\USBSTOR"
        )
        self._AssertNotFiltersOnKeyPath(plugin, "HKEY_LOCAL_MACHINE\\System", "Bogus")

    def testProcess(self):
        """Tests the Process function."""
        test_file_entry = self._GetTestFileEntry(["SYSTEM"])
        key_path = "HKEY_LOCAL_MACHINE\\System\\ControlSet001\\Enum\\USBSTOR"
        plugin = usbstor.USBStorPlugin()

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
            "data_type": "windows:registry:usbstor:instance",
            "device_display_name": "HP v100w USB Device",
            "device_last_arrival_time": None,
            "device_last_removal_time": None,
            "device_type": "Disk",
            "driver_first_installation_time": "2011-04-01T04:52:38.6860000+00:00",
            "driver_last_installation_time": "2011-04-01T04:52:38.6860000+00:00",
            "firmware_time": None,
            "key_path": (
                f"{key_path:s}\\Disk&Ven_HP&Prod_v100w&Rev_1024\\AA951D0000007252&0"
            ),
            "product": "Prod_v100w",
            "revision": "Rev_1024",
            "vendor": "Ven_HP",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testProcessWithDeviceProperties(self):
        """Tests the Process function with device property values."""
        filetime_type = struct.pack("<I", 0x10)
        # FILETIME values of 2020-01-01 00:00:00 UTC and the seconds after it.
        filetime_properties = [
            (filetime_type, struct.pack("<Q", 132223104000000000 + (second * 10000000)))
            for second in range(5)
        ]
        time_property_set = self._CreatePropertySetKey(
            "{83da6326-97a6-4088-9453-a1923f573b29}",
            {
                "00000064": filetime_properties[0],
                "00000065": filetime_properties[1],
                "00000066": filetime_properties[2],
                "00000067": filetime_properties[3],
            },
        )
        firmware_property_set = self._CreatePropertySetKey(
            "{540b947e-8b40-45bc-a8a2-6a0b894cbda2}",
            {"00000011": filetime_properties[4]},
        )
        damaged_property_set = self._CreatePropertySetKey(
            "{1}",
            {
                "00000001": (struct.pack("<I", 0x07), b"\x01"),
                "00000002": (struct.pack("<I", 0x99), bytes(4)),
                "00000003": (b"\x01", bytes(4)),
            },
        )
        instance_key = dfwinreg_fake.FakeWinRegistryKey(
            "1234&0",
            subkeys=[
                dfwinreg_fake.FakeWinRegistryKey(
                    "Properties",
                    subkeys=[
                        time_property_set,
                        firmware_property_set,
                        damaged_property_set,
                    ],
                )
            ],
        )
        registry_key = self._CreateRegistryKey(
            "HKEY_LOCAL_MACHINE\\System\\ControlSet001\\Enum\\USBSTOR",
            subkeys=[dfwinreg_fake.FakeWinRegistryKey("Disk", subkeys=[instance_key])],
        )
        plugin = usbstor.USBStorPlugin()

        storage_writer = self._ParseKeyWithPlugin(registry_key, plugin)

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(
            event_data,
            {
                "device_last_arrival_time": "2020-01-01T00:00:02.0000000+00:00",
                "device_last_removal_time": "2020-01-01T00:00:03.0000000+00:00",
                "device_type": "Disk",
                "driver_first_installation_time": "2020-01-01T00:00:00.0000000+00:00",
                "driver_last_installation_time": "2020-01-01T00:00:01.0000000+00:00",
                "firmware_time": "2020-01-01T00:00:04.0000000+00:00",
                "product": None,
                "revision": None,
                "vendor": None,
            },
        )
        messages = self._GetWarningMessages(storage_writer)
        self.assertEqual(len(messages), 3)
        self.assertIn("Unable to parse value: Data with error", messages[0])
        self.assertIn("Unsupported value type: 0x00000099", messages[1])
        self.assertIn("Unable to parse value: 'Type' with error", messages[2])

    def testProcessWithDeviceKeyParseError(self):
        """Tests the Process function with a device key that cannot be parsed."""
        registry_key = self._CreateRegistryKey(
            "HKEY_LOCAL_MACHINE\\System\\ControlSet001\\Enum\\USBSTOR",
            subkeys=[dfwinreg_fake.FakeWinRegistryKey("Disk")],
        )
        plugin = _TestUSBStorPluginWithParseError()

        storage_writer = self._ParseKeyWithPlugin(registry_key, plugin)

        self.assertEqual(
            self._GetWarningMessages(storage_writer),
            ["unable to parse device key with error: damaged device key"],
        )
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.assertEqual(event_data.data_type, "windows:registry:key_value")


if __name__ == "__main__":
    unittest.main()
