#!/usr/bin/env python3
"""Tests for the Windows Registry file parser."""

import contextlib
import types
import unittest

from unittest import mock

from artifacts import reader as artifacts_reader
from artifacts import registry as artifacts_registry

from dfvfs.lib import definitions as dfvfs_definitions
from dfvfs.path import factory as path_spec_factory
from dfvfs.resolver import resolver as path_spec_resolver
from dfwinreg import definitions as dfwinreg_definitions
from dfwinreg import errors as dfwinreg_errors
from dfwinreg import fake as dfwinreg_fake
from dfwinreg import regf as dfwinreg_regf
from dfwinreg import registry as dfwinreg_registry

from plaso.containers import events
from plaso.engine import artifact_filters
from plaso.parsers import winreg_parser

# Register all plugins.
from plaso.parsers import winreg_plugins  # pylint: disable=unused-import

from tests.parsers import test_lib


@contextlib.contextmanager
def _PatchAttribute(target, attribute_name, value):
    """Temporarily replaces an attribute on a target object.

    Args:
      target (object): object whose attribute should be replaced.
      attribute_name (str): name of the attribute to replace.
      value (object): replacement value.
    """
    target_dict = getattr(target, "__dict__", {})
    has_own_attribute = attribute_name in target_dict
    if has_own_attribute:
        original_value = target_dict[attribute_name]
    else:
        original_value = None
    setattr(target, attribute_name, value)
    try:
        yield
    finally:
        if has_own_attribute:
            setattr(target, attribute_name, original_value)
        else:
            delattr(target, attribute_name)


class WinRegistryParserTest(test_lib.ParserTestCase):
    """Tests for the Windows Registry file parser."""

    # pylint: disable=protected-access

    def _GetParserChainOfPlugin(self, plugin_name):
        """Determines the parser chain of a parser plugin.

        Args:
          plugin_name (str): name of the parser plugin.

        Return:
          str: parser chain of the parser plugin.
        """
        return f"winreg/{plugin_name:s}"

    def _CreateTestKey(self, key_path, value_names):
        """Creates a Windows Registry key for testing.

        Args:
          key_path (str): Windows Registry key path.
          value_names (list[str]): names of the values.

        Returns:
          dfwinreg.WinRegistryKey: Windows Registry key.
        """
        _, _, name = key_path.rpartition("\\")
        registry_key = dfwinreg_fake.FakeWinRegistryKey(
            name, key_path_prefix="HKEY_LOCAL_MACHINE", relative_key_path=key_path
        )
        for value_name in value_names:
            registry_key.AddValue(
                dfwinreg_fake.FakeWinRegistryValue(
                    value_name,
                    data=b"\x01\x00\x00\x00",
                    data_type=dfwinreg_definitions.REG_DWORD,
                )
            )
        return registry_key

    def _GetMatchingPluginName(self, parser, registry_key):
        """Determines the name of the plugin a key is parsed with.

        Args:
          parser (WinRegistryParser): Windows Registry parser.
          registry_key (dfwinreg.WinRegistryKey): Windows Registry key.

        Returns:
          str: name of the plugin.
        """
        parser_mediator = self._CreateParserMediator(self._CreateStorageWriter())
        with mock.patch.object(parser, "_ParseKeyWithPlugin") as mock_method:
            parser._ParseKey(parser_mediator, None, registry_key)

        return mock_method.call_args[0][3].NAME

    def testCanProcessKeyWithPlugin(self):
        """Tests the _CanProcessKeyWithPlugin function."""
        parser = winreg_parser.WinRegistryParser()
        parser.EnablePlugins(["windows_services"])
        plugin = parser._plugins_per_name["windows_services"]

        value_names = frozenset(["errorcontrol", "start", "type"])
        registry_key = self._CreateTestKey("\\System\\Test", value_names)
        self.assertTrue(
            parser._CanProcessKeyWithPlugin(registry_key, plugin, value_names)
        )

        value_names = frozenset(["start"])
        registry_key = self._CreateTestKey("\\System\\Test", value_names)
        self.assertFalse(
            parser._CanProcessKeyWithPlugin(registry_key, plugin, value_names)
        )

    def testEnablePlugins(self):
        """Tests the EnablePlugins function."""
        parser = winreg_parser.WinRegistryParser()

        number_of_plugins = len(parser._plugin_classes)

        parser.EnablePlugins([])
        self.assertEqual(len(parser._plugins_per_name), 0)

        parser.EnablePlugins(parser.ALL_PLUGINS)
        # Extract 1 for the default plugin.
        self.assertEqual(len(parser._plugins_per_name), number_of_plugins - 1)

        parser.EnablePlugins(["appcompatcache"])
        self.assertEqual(len(parser._plugins_per_name), 1)

    def testParseKey(self):
        """Tests the _ParseKey function."""
        parser = winreg_parser.WinRegistryParser()
        parser.EnablePlugins(parser.ALL_PLUGINS)

        # Test with a plugin that defines a key path, with different case and
        # a specific control set.
        registry_key = self._CreateTestKey(
            "\\SYSTEM\\ControlSet001\\Control\\TimeZoneInformation", []
        )
        plugin_name = self._GetMatchingPluginName(parser, registry_key)
        self.assertEqual(plugin_name, "windows_timezone")

        # Test with a sub key of a key path defined by a plugin.
        registry_key = self._CreateTestKey(
            "\\System\\ControlSet001\\Control\\TimeZoneInformation\\Sub", []
        )
        plugin_name = self._GetMatchingPluginName(parser, registry_key)
        self.assertEqual(plugin_name, "winreg_default")

        # Test with plugins that define value names.
        registry_key = self._CreateTestKey("\\Software\\Test", ["Start", "Type"])
        plugin_name = self._GetMatchingPluginName(parser, registry_key)
        self.assertEqual(plugin_name, "windows_services")

        registry_key = self._CreateTestKey("\\Software\\Test", ["A", "mrulist"])
        plugin_name = self._GetMatchingPluginName(parser, registry_key)
        self.assertEqual(plugin_name, "mrulist_string")

        # Test with a key for which a filter ignores the key path.
        registry_key = self._CreateTestKey(
            "\\Software\\Explorer\\DesktopStreamMRU", ["a", "MRUList"]
        )
        plugin_name = self._GetMatchingPluginName(parser, registry_key)
        self.assertEqual(plugin_name, "winreg_default")

    def testParseKeyEnumeratesValuesOnce(self):
        """Tests the _ParseKey function enumerates the values of a key once."""
        parser = winreg_parser.WinRegistryParser()
        parser.EnablePlugins(parser.ALL_PLUGINS)

        registry_key = self._CreateTestKey("\\Software\\Test", ["Value"])
        with mock.patch.object(
            registry_key, "GetValues", wraps=registry_key.GetValues
        ) as mock_method:
            self._GetMatchingPluginName(parser, registry_key)

        self.assertEqual(mock_method.call_count, 1)

    def testParse(self):
        """Test the parse function on a Windows NT Registry file."""
        parser = winreg_parser.WinRegistryParser()
        storage_writer = self._ParseFile(["regf", "100_sub_keys.hiv"], parser)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 101)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

    def testParseCorruptionInSubKeyList(self):
        """Test the parse function on a corrupted Windows NT Registry file."""
        parser = winreg_parser.WinRegistryParser()
        storage_writer = self._ParseFile(["regf", "corrupt_sub_key_list.hiv"], parser)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 100)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 1)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

    def testParseNTUserDat(self):
        """Tests the Parse function on a NTUSER.DAT file."""
        parser = winreg_parser.WinRegistryParser()
        parser.EnablePlugins(parser.ALL_PLUGINS)
        storage_writer = self._ParseFile(["NTUSER.DAT"], parser)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 1190)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

    def testParseNTUserDatWithTypedURLsTime(self):
        """Tests the Parse function on a NTUSER.DAT file with TypedURLsTime."""
        parser = winreg_parser.WinRegistryParser()
        parser.EnablePlugins(parser.ALL_PLUGINS)
        storage_writer = self._ParseFile(["regf", "NTUSER.DAT"], parser)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 1620)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

    def testParseNoRootKey(self):
        """Test the parse function on a Registry file with no root key."""
        parser = winreg_parser.WinRegistryParser()
        storage_writer = self._ParseFile(["ntuser.dat.LOG"], parser)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

    def testParseSystem(self):
        """Tests the Parse function on a SYSTEM file."""
        parser = winreg_parser.WinRegistryParser()
        parser.EnablePlugins(parser.ALL_PLUGINS)
        storage_writer = self._ParseFile(["SYSTEM"], parser)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 31432)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

    def testParseSystemWithArtifactFilters(self):
        """Tests the Parse function on a SYSTEM file with artifact filters."""
        artifacts_path = self._GetTestFilePath(["artifacts"])
        self._SkipIfPathNotExists(artifacts_path)

        parser = winreg_parser.WinRegistryParser()
        parser.EnablePlugins(parser.ALL_PLUGINS)

        artifact_filter_names = ["TestRegistryKey", "TestRegistryValue"]
        registry = artifacts_registry.ArtifactDefinitionsRegistry()
        reader = artifacts_reader.YamlArtifactsReader()

        registry.ReadFromDirectory(reader, artifacts_path)

        artifacts_filters_helper = artifact_filters.ArtifactDefinitionsFiltersHelper(
            registry
        )

        artifacts_filters_helper.BuildFindSpecs(artifact_filter_names)

        storage_writer = self._ParseFile(
            ["SYSTEM"],
            parser,
            registry_find_specs=artifacts_filters_helper.registry_find_specs,
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 3535)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

    def testParseSystemWithBinaryValues(self):
        """Tests the Parse function on a SYSTEM file with binary values."""
        test_file_path = self._GetTestFilePath(["SYSTEM"])
        self._SkipIfPathNotExists(test_file_path)

        path_spec = path_spec_factory.Factory.NewPathSpec(
            dfvfs_definitions.TYPE_INDICATOR_OS, location=test_file_path
        )
        parser = winreg_parser.WinRegistryParser()
        parser.EnablePlugins(parser.ALL_PLUGINS)

        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        file_entry = path_spec_resolver.Resolver.OpenFileEntry(path_spec)
        parser_mediator.SetFileEntry(file_entry)

        parser_mediator.SetExtractWinRegBinaryValues(True)

        event_data_stream = events.EventDataStream()
        event_data_stream.path_spec = file_entry.path_spec
        parser_mediator.ProduceEventDataStream(event_data_stream)

        file_object = file_entry.GetFileObject()
        parser.Parse(parser_mediator, file_object)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 31432)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

    def testEdgeCasesAndErrorPaths(self):
        """Tests plugin filtering, duplicate paths, errors, AMCache, and abort."""
        parser = winreg_parser.WinRegistryParser()

        def _NoOp(*unused_args, **unused_kwargs):
            """No-op helper for patching."""

        # _CanProcessKeyWithPlugin skips filters with key_paths.
        match_calls = []

        def _Match(registry_key):
            match_calls.append(registry_key)
            return True

        path_filter_obj = types.SimpleNamespace(
            key_paths=["HKEY_LOCAL_MACHINE\\Software"],
            Match=_Match,
        )
        plugin_stub = types.SimpleNamespace(FILTERS=[path_filter_obj])
        self.assertFalse(
            parser._CanProcessKeyWithPlugin(
                types.SimpleNamespace(), plugin_stub, frozenset()
            )
        )
        self.assertEqual(match_calls, [])

        # EnablePlugins returns early when _plugin_classes is empty.
        with _PatchAttribute(parser, "_plugin_classes", {}):
            parser.EnablePlugins(parser.ALL_PLUGINS)
            self.assertEqual(parser._plugins_per_name, {})

        # EnablePlugins logs warning and skips duplicate key_paths.
        class _DupPlugin1:
            NAME = "dup1"
            FILTERS = [types.SimpleNamespace(key_paths=["HKEY_LOCAL_MACHINE\\Dup"])]

        class _DupPlugin2:
            NAME = "dup2"
            FILTERS = [types.SimpleNamespace(key_paths=["HKEY_LOCAL_MACHINE\\Dup"])]

        with _PatchAttribute(
            parser, "_plugin_classes", {"dup1": _DupPlugin1, "dup2": _DupPlugin2}
        ):
            parser.EnablePlugins(parser.ALL_PLUGINS)
            self.assertEqual(
                parser._plugins_per_key_path["hkey_local_machine\\dup"].NAME,
                "dup1",
            )

        # _ParseKeyWithPlugin catches WinRegistryValueError and emits warning.
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        def _RaiseValueError(unused_mediator, unused_key, **unused_kwargs):
            raise dfwinreg_errors.WinRegistryValueError("bad value")

        bad_plugin = types.SimpleNamespace(
            CONTEXT_KEYS={},
            UpdateChainAndProcess=_RaiseValueError,
        )
        fake_key = types.SimpleNamespace(path="HKEY_LOCAL_MACHINE\\Bad")
        parser._ParseKeyWithPlugin(
            parser_mediator, types.SimpleNamespace(), fake_key, bad_plugin
        )
        self.assertEqual(
            storage_writer.GetNumberOfAttributeContainers("extraction_warning"), 1
        )

        # _ParseRecurseKeys stops when parser_mediator.abort is True.
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)
        parser_mediator.SignalAbort()
        subkey_calls = []

        def _GetSubkeyByIndex(index):
            subkey_calls.append(index)

        root_key = types.SimpleNamespace(
            path="HKEY_LOCAL_MACHINE\\Root",
            number_of_subkeys=2,
            GetSubkeyByIndex=_GetSubkeyByIndex,
        )
        with _PatchAttribute(parser, "_ParseKey", _NoOp):
            parser._ParseRecurseKeys(parser_mediator, types.SimpleNamespace(), root_key)
        self.assertEqual(subkey_calls, [])

        # _ParseKeysFromFindSpecs stops when parser_mediator.abort is True.
        parse_key_calls = []

        def _RecordParseKey(*args, **kwargs):
            parse_key_calls.append((args, kwargs))

        def _FakeFind(unused_self, **unused_kwargs):
            return ["HKEY_LOCAL_MACHINE\\Sub"]

        with (
            _PatchAttribute(
                winreg_parser.dfwinreg_registry_searcher.WinRegistrySearcher,
                "Find",
                _FakeFind,
            ),
            _PatchAttribute(parser, "_ParseKey", _RecordParseKey),
        ):
            parser._ParseKeysFromFindSpecs(parser_mediator, types.SimpleNamespace(), [])
        self.assertEqual(parse_key_calls, [])

        # ParseFileObject handles OSError when opening invalid regf file.
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)
        bad_file = self._CreateFileObject("not_regf.hiv", b"not a registry file")
        parser.ParseFileObject(parser_mediator, bad_file)
        self.assertEqual(
            storage_writer.GetNumberOfAttributeContainers("extraction_warning"), 1
        )

        # ParseFileObject AMCache root key path.
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)
        amcache_root = types.SimpleNamespace(
            name="{11517b7c-e79d-4e20-961b-75a811715add}",
            path="\\",
            number_of_subkeys=0,
        )
        recurse_calls = []

        def _RecordRecurseKeys(*args, **kwargs):
            recurse_calls.append((args, kwargs))

        def _GetAmcacheRootKey(unused_self):
            return amcache_root

        def _GetEmptyMapping(unused_self, unused_file):
            return ""

        with (
            _PatchAttribute(dfwinreg_regf.REGFWinRegistryFile, "Open", _NoOp),
            _PatchAttribute(
                dfwinreg_regf.REGFWinRegistryFile,
                "GetRootKey",
                _GetAmcacheRootKey,
            ),
            _PatchAttribute(dfwinreg_regf.REGFWinRegistryFile, "Close", _NoOp),
            _PatchAttribute(
                dfwinreg_registry.WinRegistry,
                "GetRegistryFileMapping",
                _GetEmptyMapping,
            ),
            _PatchAttribute(parser, "_ParseRecurseKeys", _RecordRecurseKeys),
        ):
            parser.ParseFileObject(parser_mediator, bad_file)
        self.assertEqual(len(recurse_calls), 1)

        # ParseFileObject with incompatible artifact filters logs warning.
        parser = winreg_parser.WinRegistryParser()
        storage_writer = self._ParseFile(
            ["regf", "100_sub_keys.hiv"],
            parser,
            registry_find_specs=[types.SimpleNamespace()],
        )
        self.assertEqual(storage_writer.GetNumberOfAttributeContainers("event_data"), 0)

        # ParseFileObject catches OSError during parsing and produces warning.
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        def _RaiseMappingError(unused_self, unused_file):
            raise OSError("mapping failure")

        with (
            _PatchAttribute(dfwinreg_regf.REGFWinRegistryFile, "Open", _NoOp),
            _PatchAttribute(dfwinreg_regf.REGFWinRegistryFile, "Close", _NoOp),
            _PatchAttribute(
                dfwinreg_registry.WinRegistry,
                "GetRegistryFileMapping",
                _RaiseMappingError,
            ),
        ):
            parser.ParseFileObject(parser_mediator, bad_file)
        self.assertEqual(
            storage_writer.GetNumberOfAttributeContainers("extraction_warning"), 1
        )


if __name__ == "__main__":
    unittest.main()
