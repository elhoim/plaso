#!/usr/bin/env python3
"""Tests for the Windows Registry plugin interface."""

import struct
import unittest

from dfdatetime import filetime as dfdatetime_filetime
from dfdatetime import semantic_time as dfdatetime_semantic_time
from dfwinreg import definitions as dfwinreg_definitions
from dfwinreg import errors as dfwinreg_errors
from dfwinreg import fake as dfwinreg_fake

from plaso.containers import sessions
from plaso.lib import errors
from plaso.parsers.winreg_plugins import interface
from plaso.storage.fake import writer as fake_writer

from tests.parsers.winreg_plugins import test_lib


class BaseWindowsRegistryKeyFilterTest(test_lib.RegistryPluginTestCase):
    """Tests for the Windows Registry key filter interface."""

    def testKeyPaths(self):
        """Tests the key_paths property."""
        path_filter = interface.BaseWindowsRegistryKeyFilter()
        self.assertEqual(path_filter.key_paths, [])


class WindowsRegistryKeyPathFilterTest(test_lib.RegistryPluginTestCase):
    """Tests for the Windows Registry key path filter."""

    def testInitialize(self):
        """Tests the __init__ function."""
        path_filter = interface.WindowsRegistryKeyPathFilter(
            "HKEY_LOCAL_MACHINE\\System"
        )
        self.assertIsNotNone(path_filter)

    def testKeyPaths(self):
        """Tests the key_paths property."""
        path_filter = interface.WindowsRegistryKeyPathFilter(
            "HKEY_LOCAL_MACHINE\\System"
        )
        self.assertEqual(path_filter.key_paths, ["HKEY_LOCAL_MACHINE\\System"])

        path_filter = interface.WindowsRegistryKeyPathFilter(
            "HKEY_CURRENT_USER\\Software\\Microsoft"
        )
        self.assertEqual(
            path_filter.key_paths,
            [
                "HKEY_CURRENT_USER\\Software\\Microsoft",
                "HKEY_CURRENT_USER\\Software\\Wow6432Node\\Microsoft",
            ],
        )

    def testMatch(self):
        """Tests the Match function."""
        path_filter = interface.WindowsRegistryKeyPathFilter(
            "HKEY_LOCAL_MACHINE\\System"
        )

        registry_key = dfwinreg_fake.FakeWinRegistryKey(
            "System", key_path_prefix="HKEY_LOCAL_MACHINE\\System", relative_key_path=""
        )

        result = path_filter.Match(registry_key)
        self.assertTrue(result)

        registry_key = dfwinreg_fake.FakeWinRegistryKey(
            "Select",
            key_path_prefix="HKEY_LOCAL_MACHINE\\System",
            relative_key_path="Select",
        )

        result = path_filter.Match(registry_key)
        self.assertFalse(result)

        registry_key = dfwinreg_fake.FakeWinRegistryKey(
            "Software",
            key_path_prefix="HKEY_LOCAL_MACHINE\\Software",
            relative_key_path="",
        )

        result = path_filter.Match(registry_key)
        self.assertFalse(result)


class WindowsRegistryKeyPathPrefixFilterTest(test_lib.RegistryPluginTestCase):
    """Tests for Windows Registry key path prefix filter."""

    def testInitialize(self):
        """Tests the __init__ function."""
        path_filter = interface.WindowsRegistryKeyPathPrefixFilter(
            "HKEY_LOCAL_MACHINE\\System"
        )
        self.assertIsNotNone(path_filter)

    def testKeyPaths(self):
        """Tests the key_paths property."""
        path_filter = interface.WindowsRegistryKeyPathPrefixFilter(
            "HKEY_LOCAL_MACHINE\\System"
        )
        self.assertEqual(path_filter.key_paths, [])

    def testMatch(self):
        """Tests the Match function."""
        path_filter = interface.WindowsRegistryKeyPathPrefixFilter(
            "HKEY_LOCAL_MACHINE\\System"
        )

        registry_key = dfwinreg_fake.FakeWinRegistryKey(
            "System", key_path_prefix="HKEY_LOCAL_MACHINE\\System", relative_key_path=""
        )

        result = path_filter.Match(registry_key)
        self.assertTrue(result)

        registry_key = dfwinreg_fake.FakeWinRegistryKey(
            "Select",
            key_path_prefix="HKEY_LOCAL_MACHINE\\System",
            relative_key_path="Select",
        )

        result = path_filter.Match(registry_key)
        self.assertTrue(result)

        registry_key = dfwinreg_fake.FakeWinRegistryKey(
            "Software",
            key_path_prefix="HKEY_LOCAL_MACHINE\\Software",
            relative_key_path="",
        )

        result = path_filter.Match(registry_key)
        self.assertFalse(result)


class WindowsRegistryKeyPathSuffixFilterTest(test_lib.RegistryPluginTestCase):
    """Tests for Windows Registry key path suffix filter."""

    def testInitialize(self):
        """Tests the __init__ function."""
        path_filter = interface.WindowsRegistryKeyPathSuffixFilter("Windows\\Explorer")
        self.assertIsNotNone(path_filter)

    def testKeyPaths(self):
        """Tests the key_paths property."""
        path_filter = interface.WindowsRegistryKeyPathSuffixFilter("Windows\\Explorer")
        self.assertEqual(path_filter.key_paths, [])

    def testMatch(self):
        """Tests the Match function."""
        path_filter = interface.WindowsRegistryKeyPathSuffixFilter("Windows\\Explorer")

        registry_key = dfwinreg_fake.FakeWinRegistryKey(
            "Explorer",
            key_path_prefix="HKEY_LOCAL_MACHINE\\Software",
            relative_key_path="Windows\\Explorer",
        )

        result = path_filter.Match(registry_key)
        self.assertTrue(result)

        registry_key = dfwinreg_fake.FakeWinRegistryKey(
            "Windows",
            key_path_prefix="HKEY_LOCAL_MACHINE\\Software",
            relative_key_path="Windows",
        )

        result = path_filter.Match(registry_key)
        self.assertFalse(result)

        registry_key = dfwinreg_fake.FakeWinRegistryKey(
            "Explorer",
            key_path_prefix="HKEY_LOCAL_MACHINE\\Software",
            relative_key_path="Windows\\Explorer\\Zones",
        )

        result = path_filter.Match(registry_key)
        self.assertFalse(result)


class WindowsRegistryKeyWithValuesFilterTest(test_lib.RegistryPluginTestCase):
    """Tests for Windows Registry key with values filter."""

    def testInitialize(self):
        """Tests the __init__ function."""
        path_filter = interface.WindowsRegistryKeyWithValuesFilter(("a", "MRUList"))
        self.assertIsNotNone(path_filter)

    def testKeyPaths(self):
        """Tests the key_paths property."""
        path_filter = interface.WindowsRegistryKeyWithValuesFilter(("a", "MRUList"))
        self.assertEqual(path_filter.key_paths, [])

    def testMatch(self):
        """Tests the Match function."""
        path_filter = interface.WindowsRegistryKeyWithValuesFilter(("a", "MRUList"))

        registry_key = dfwinreg_fake.FakeWinRegistryKey(
            "Explorer",
            key_path_prefix="HKEY_LOCAL_MACHINE\\Software",
            relative_key_path="Windows\\MRU",
        )

        result = path_filter.Match(registry_key)
        self.assertFalse(result)

        registry_value = dfwinreg_fake.FakeWinRegistryValue(
            "MRUList", data_type=dfwinreg_definitions.REG_BINARY
        )
        registry_key.AddValue(registry_value)

        result = path_filter.Match(registry_key)
        self.assertFalse(result)

        registry_value = dfwinreg_fake.FakeWinRegistryValue(
            "a", data_type=dfwinreg_definitions.REG_SZ
        )
        registry_key.AddValue(registry_value)

        result = path_filter.Match(registry_key)
        self.assertTrue(result)

        # Matching is case-insensitive.
        lower_filter = interface.WindowsRegistryKeyWithValuesFilter(("A", "mrulist"))
        self.assertTrue(lower_filter.Match(registry_key))


class _TestUnsetWinRegistryValue(dfwinreg_fake.FakeWinRegistryValue):
    """Windows Registry value without data."""

    @property
    def data(self):
        """bytes: value data, which is not set."""
        return None


class TestPlugin(interface.WindowsRegistryPlugin):
    """Windows Registry plugin for testing."""

    NAME = "test_plugin"

    def ExtractEvents(self, parser_mediator, registry_key, **kwargs):
        """Extracts no events."""
        return


class WindowsRegistryPluginTest(test_lib.RegistryPluginTestCase):
    """Tests for the Windows Registry plugin interface."""

    # pylint: disable=protected-access

    def testGetValuesFromKey(self):
        """Tests the _GetValuesFromKey function."""
        session = sessions.Session()
        storage_writer = fake_writer.FakeStorageWriter()
        storage_writer.Open()

        parser_mediator = self._CreateParserMediator(session, storage_writer)

        registry_key = dfwinreg_fake.FakeWinRegistryKey(
            "Explorer",
            key_path_prefix="HKEY_LOCAL_MACHINE\\Software",
            relative_key_path="Windows\\MRU",
        )

        value_data = b"a\x00"
        registry_value = dfwinreg_fake.FakeWinRegistryValue(
            "MRUList", data=value_data, data_type=dfwinreg_definitions.REG_BINARY
        )
        registry_key.AddValue(registry_value)

        value_data = b"o\x00n\x00e\x00"
        registry_value = dfwinreg_fake.FakeWinRegistryValue(
            "a", data=value_data, data_type=dfwinreg_definitions.REG_SZ
        )
        registry_key.AddValue(registry_value)

        plugin = interface.WindowsRegistryPlugin()

        expected_value_tuples = [
            ("MRUList", "REG_BINARY", "(2 bytes)"),
            ("a", "REG_SZ", "one"),
        ]

        value_tuples = plugin._GetValuesFromKey(parser_mediator, registry_key)
        self.assertEqual(sorted(value_tuples), expected_value_tuples)

        # _GetValueData catches WinRegistryValueError and emits a warning.
        class _BrokenValue:
            """Fake Registry value whose .data property raises."""

            name = "Broken"

            @property
            def data(self):
                """Raises WinRegistryValueError."""
                raise dfwinreg_errors.WinRegistryValueError("corrupt")

        test_storage_writer = self._CreateStorageWriter()
        test_parser_mediator = self._CreateParserMediator(test_storage_writer)
        self.assertIsNone(
            plugin._GetValueData(test_parser_mediator, registry_key, _BrokenValue())
        )
        self.assertEqual(
            test_storage_writer.GetNumberOfAttributeContainers("extraction_warning"), 1
        )

        # _ParseFiletime handles valid, zero, and truncated byte streams.
        self.assertIsInstance(
            plugin._ParseFiletime(struct.pack("<Q", 0)),
            dfdatetime_semantic_time.NotSet,
        )
        self.assertIsInstance(
            plugin._ParseFiletime(struct.pack("<Q", 130000000000000000)),
            dfdatetime_filetime.Filetime,
        )
        with self.assertRaises(errors.ParseError):
            plugin._ParseFiletime(b"\x01\x02")

    def testKeyPathFilterWithInvalidControlSet(self):
        """Tests the Match function with an invalid control set number."""
        path_filter = interface.WindowsRegistryKeyPathFilter(
            "HKEY_LOCAL_MACHINE\\System\\CurrentControlSet\\Services"
        )

        registry_key = self._CreateRegistryKey(
            "HKEY_LOCAL_MACHINE\\System\\ControlSet001\\Services"
        )
        self.assertTrue(path_filter.Match(registry_key))

        registry_key = self._CreateRegistryKey(
            "HKEY_LOCAL_MACHINE\\System\\ControlSetBogus\\Services"
        )
        self.assertFalse(path_filter.Match(registry_key))

    def testGetValueDataAndValueFromKeyWithReadError(self):
        """Tests the _GetValueDataFromKey and _GetValueFromKey read errors."""
        plugin = TestPlugin()
        registry_key = self._CreateRegistryKey(
            "HKEY_CURRENT_USER\\Test",
            values=[
                test_lib.TestUnreadableWinRegistryValue("Bad"),
                self._CreateStringValue("Good", "text"),
            ],
        )

        self.assertIsNone(plugin._GetValueDataFromKey(registry_key, "Missing"))
        self.assertIsNone(plugin._GetValueDataFromKey(registry_key, "Bad"))
        self.assertEqual(
            plugin._GetValueDataFromKey(registry_key, "Good"),
            "text".encode("utf-16-le"),
        )

        self.assertIsNone(plugin._GetValueFromKey(registry_key, "Missing"))
        self.assertIsNone(plugin._GetValueFromKey(registry_key, "Bad"))
        self.assertEqual(plugin._GetValueFromKey(registry_key, "Good"), "text")

    def testGetValuesFromKeyWithReadErrors(self):
        """Tests the _GetValuesFromKey function with values that cannot be read."""
        plugin = TestPlugin()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        registry_key = self._CreateRegistryKey(
            "HKEY_CURRENT_USER\\Test",
            values=[
                test_lib.TestUnreadableWinRegistryValue(
                    "Unreadable", data_type=dfwinreg_definitions.REG_SZ
                ),
                dfwinreg_fake.FakeWinRegistryValue(
                    "Odd",
                    data=b"\x00\x00\x00",
                    data_type=dfwinreg_definitions.REG_SZ,
                ),
            ],
        )
        value_tuples = plugin._GetValuesFromKey(parser_mediator, registry_key)

        self.assertEqual(
            sorted(value_tuples, key=lambda value_tuple: value_tuple[0]),
            [
                ("Odd", "REG_SZ", "(3 bytes)"),
                ("Unreadable", "REG_SZ", None),
            ],
        )
        messages = self._GetWarningMessages(storage_writer)
        self.assertEqual(len(messages), 2)
        self.assertIn("from value: Unreadable in key", " ".join(messages))
        self.assertIn("from value: Odd in key", " ".join(messages))

    def testGetValuesFromKeyWithNamesToSkipAndUnsetData(self):
        """Tests the _GetValuesFromKey function with skipped and unset values."""
        plugin = TestPlugin()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)
        registry_key = self._CreateRegistryKey(
            "HKEY_CURRENT_USER\\Test",
            values=[
                self._CreateStringValue("Skipped", "text"),
                _TestUnsetWinRegistryValue("Unset"),
            ],
        )

        value_tuples = plugin._GetValuesFromKey(
            parser_mediator, registry_key, names_to_skip=["SKIPPED"]
        )

        self.assertEqual(value_tuples, [("Unset", "REG_NONE", None)])

    def testGetValuesFromKeyWithBinaryValuesExtraction(self):
        """Tests the _GetValuesFromKey function extracting binary values."""
        plugin = TestPlugin()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)
        parser_mediator.SetExtractWinRegBinaryValues(True)
        registry_key = self._CreateRegistryKey(
            "HKEY_CURRENT_USER\\Test",
            values=[self._CreateBinaryValue("Binary", b"\x01\x02")],
        )

        value_tuples = plugin._GetValuesFromKey(parser_mediator, registry_key)

        self.assertEqual(value_tuples, [("Binary", "REG_BINARY", b"\x01\x02")])

    def testGetValueAsObjectWithReadError(self):
        """Tests the _GetValueAsObject function with a value that cannot be read."""
        plugin = TestPlugin()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)
        registry_value = test_lib.TestUnreadableWinRegistryValue("Bad")

        value_object = plugin._GetValueAsObject(parser_mediator, None, registry_value)

        self.assertIsNone(value_object)
        self.assertEqual(
            self._GetWarningMessages(storage_writer),
            [
                "Unable to retrieve value data as object from value: Bad in key: "
                "N/A with error: test read error"
            ],
        )

    def testGetValueDataWithReadError(self):
        """Tests the _GetValueData function with a value that cannot be read."""
        plugin = TestPlugin()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)
        registry_value = test_lib.TestUnreadableWinRegistryValue("Bad")
        registry_key = self._CreateRegistryKey(
            "HKEY_CURRENT_USER\\Test", values=[registry_value]
        )

        value_data = plugin._GetValueData(parser_mediator, registry_key, registry_value)

        self.assertIsNone(value_data)
        self.assertEqual(
            self._GetWarningMessages(storage_writer),
            [
                "Unable to retrieve value data from value: Bad in key: "
                "HKEY_CURRENT_USER\\Test with error: test read error"
            ],
        )

    def testProcessWithoutRegistryKey(self):
        """Tests the Process function without a Windows Registry key."""
        plugin = TestPlugin()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        with self.assertRaises(ValueError):
            plugin.Process(parser_mediator, None)

        self.assertEqual(storage_writer.GetNumberOfAttributeContainers("event_data"), 0)


if __name__ == "__main__":
    unittest.main()
