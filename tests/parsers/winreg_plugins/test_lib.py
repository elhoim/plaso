"""Windows Registry plugin related functions and classes for testing."""

from dfvfs.path import fake_path_spec

from dfwinreg import definitions as dfwinreg_definitions
from dfwinreg import errors as dfwinreg_errors
from dfwinreg import fake as dfwinreg_fake
from dfwinreg import regf as dfwinreg_regf
from dfwinreg import registry as dfwinreg_registry

from plaso.containers import events
from plaso.parsers import mediator as parsers_mediator

from tests.parsers import test_lib


class TestFileEntry:
    """File entry object for testing purposes.

    Attributes:
      name (str): name of the file entry.
      path_spec (dfvfs.PathSpec): path specification of the file entry.
    """

    def __init__(self, name):
        """Initializes a file entry.

        Args:
          name (str): the file entry name.
        """
        super().__init__()
        self.name = name
        self.path_spec = fake_path_spec.FakePathSpec(location=name)


class TestUnreadableWinRegistryValue(dfwinreg_fake.FakeWinRegistryValue):
    """Windows Registry value of which the data cannot be read, for testing."""

    @property
    def data(self):
        """bytes: value data as a byte string.

        Raises:
          WinRegistryValueError: always.
        """
        raise dfwinreg_errors.WinRegistryValueError("test read error")

    def GetDataAsObject(self):
        """Retrieves the data as an object.

        Raises:
          WinRegistryValueError: always.
        """
        raise dfwinreg_errors.WinRegistryValueError("test read error")


class RegistryPluginTestCase(test_lib.ParserTestCase):
    """The unit test case for a Windows Registry plugin."""

    # pylint: disable=protected-access

    def _AssertFiltersOnKeyPath(self, plugin, key_path_prefix, relative_key_path):
        """Asserts if the key path matches one of the plugin filters.

        Args:
          plugin (WindowsRegistryPlugin): Windows Registry plugin.
          key_path_prefix (str): Windows Registry key path prefix.
          relative_key_path (Optional[str]): relative Windows Registry key path.
        """
        _, _, name = relative_key_path.rpartition("\\")
        registry_key = dfwinreg_fake.FakeWinRegistryKey(
            name, key_path_prefix=key_path_prefix, relative_key_path=relative_key_path
        )
        result = self._CheckFiltersOnKeyPath(plugin, registry_key)
        self.assertTrue(result)

    def _AssertNotFiltersOnKeyPath(self, plugin, key_path_prefix, relative_key_path):
        """Asserts if the key path does not match one of the plugin filters.

        Args:
          plugin (WindowsRegistryPlugin): Windows Registry plugin.
          key_path_prefix (str): Windows Registry key path prefix.
          relative_key_path (Optional[str]): relative Windows Registry key path.
        """
        _, _, name = relative_key_path.rpartition("\\")
        registry_key = dfwinreg_fake.FakeWinRegistryKey(
            name, key_path_prefix=key_path_prefix, relative_key_path=relative_key_path
        )
        result = self._CheckFiltersOnKeyPath(plugin, registry_key)
        self.assertFalse(result)

    def _CheckFiltersOnKeyPath(self, plugin, registry_key):
        """Checks if the key path matches one of the plugin filters.

        Args:
          plugin (WindowsRegistryPlugin): Windows Registry plugin.
          registry_key (dfwinreg.WinRegistryKey): Windows Registry key.

        Returns:
          bool: True if the key path matches one of the plugin filters,
              False otherwise.
        """
        result = False
        for path_filter in plugin.FILTERS:
            if path_filter.Match(registry_key):
                result = True

        return result

    def _CreateBinaryValue(self, name, data):
        """Creates a fake binary Windows Registry value.

        Args:
          name (str): name of the value.
          data (bytes): value data.

        Returns:
          dfwinreg.FakeWinRegistryValue: Windows Registry value.
        """
        return dfwinreg_fake.FakeWinRegistryValue(
            name, data=data, data_type=dfwinreg_definitions.REG_BINARY
        )

    def _CreateIntegerValue(self, name, number):
        """Creates a fake 32-bit integer Windows Registry value.

        Args:
          name (str): name of the value.
          number (int): value data.

        Returns:
          dfwinreg.FakeWinRegistryValue: Windows Registry value.
        """
        return dfwinreg_fake.FakeWinRegistryValue(
            name,
            data=number.to_bytes(4, byteorder="little"),
            data_type=dfwinreg_definitions.REG_DWORD,
        )

    def _CreateRegistryKey(self, key_path, values=None, subkeys=None):
        """Creates a fake Windows Registry key.

        Args:
          key_path (str): Windows Registry key path.
          values (Optional[list[dfwinreg.FakeWinRegistryValue]]): values of the key.
          subkeys (Optional[list[dfwinreg.FakeWinRegistryKey]]): sub keys of the key.

        Returns:
          dfwinreg.FakeWinRegistryKey: Windows Registry key.
        """
        key_path_prefix, _, relative_key_path = key_path.partition("\\")
        _, _, name = key_path.rpartition("\\")

        return dfwinreg_fake.FakeWinRegistryKey(
            name,
            key_path_prefix=key_path_prefix,
            relative_key_path=relative_key_path,
            subkeys=subkeys,
            values=values,
        )

    def _CreateStringValue(self, name, string):
        """Creates a fake string Windows Registry value.

        Args:
          name (str): name of the value.
          string (str): value data.

        Returns:
          dfwinreg.FakeWinRegistryValue: Windows Registry value.
        """
        return dfwinreg_fake.FakeWinRegistryValue(
            name,
            data=string.encode("utf-16-le"),
            data_type=dfwinreg_definitions.REG_SZ,
        )

    def _GetWarningMessages(self, storage_writer):
        """Retrieves the messages of the extraction warnings.

        Args:
          storage_writer (FakeStorageWriter): storage writer.

        Returns:
          list[str]: messages of the extraction warnings.
        """
        return [
            warning.message
            for warning in storage_writer.GetAttributeContainers("extraction_warning")
        ]

    def _GetWinRegistryFromFileEntry(self, file_entry):
        """Retrieves a Windows Registry from a file entry.

        Args:
          file_entry (dfvfs.FileEntry): file entry that references a test file.

        Returns:
          dfwinreg.WinRegistry: Windows Registry or None.
        """
        file_object = file_entry.GetFileObject()
        if not file_object:
            return None

        registry_file = dfwinreg_regf.REGFWinRegistryFile(ascii_codepage="cp1252")
        registry_file.Open(file_object)

        win_registry = dfwinreg_registry.WinRegistry()
        key_path_prefix = win_registry.GetRegistryFileMapping(registry_file)
        win_registry.MapFile(key_path_prefix, registry_file)

        return win_registry

    def _ParseKeyWithPlugin(self, registry_key, plugin, file_entry=None):
        """Parses a key within a Windows Registry file using the plugin.

        Args:
          registry_key (dfwinreg.WinRegistryKey): Windows Registry key.
          plugin (WindowsRegistryPlugin): Windows Registry plugin.
          file_entry (Optional[dfvfs.FileEntry]): file entry.

        Returns:
          FakeStorageWriter: storage writer.
        """
        self.assertIsNotNone(registry_key)

        parser_mediator = parsers_mediator.ParserMediator()

        storage_writer = self._CreateStorageWriter()
        parser_mediator.SetStorageWriter(storage_writer)

        parser_mediator.SetFileEntry(file_entry)

        if file_entry:
            event_data_stream = events.EventDataStream()
            event_data_stream.path_spec = file_entry.path_spec

            parser_mediator.ProduceEventDataStream(event_data_stream)

        # AppendToParserChain needs to be run after SetFileEntry.
        parser_mediator.AppendToParserChain("winreg")

        plugin.UpdateChainAndProcess(parser_mediator, registry_key)

        return storage_writer

    def _ParseKeyPathWithFileEntry(self, file_entry, key_path, plugin):
        """Parses a key path within a Windows Registry file using the plugin.

        Args:
          file_entry (dfvfs.FileEntry): file entry of the Windows Registry file.
          key_path (str): key path.
          plugin (WindowsRegistryPlugin): Windows Registry plugin.

        Returns:
          FakeStorageWriter: storage writer.
        """
        win_registry = self._GetWinRegistryFromFileEntry(file_entry)

        registry_key = win_registry.GetKeyByPath(key_path)
        self.assertIsNotNone(registry_key)

        parser_mediator = parsers_mediator.ParserMediator()

        storage_writer = self._CreateStorageWriter()
        parser_mediator.SetStorageWriter(storage_writer)

        parser_mediator.SetFileEntry(file_entry)

        if file_entry:
            event_data_stream = events.EventDataStream()
            event_data_stream.path_spec = file_entry.path_spec

            parser_mediator.ProduceEventDataStream(event_data_stream)

        # AppendToParserChain needs to be run after SetFileEntry.
        parser_mediator.AppendToParserChain("winreg")

        kwargs = {}
        for attribute_name, context_key_path in plugin.CONTEXT_KEYS.items():
            kwargs[attribute_name] = win_registry.GetKeyByPath(context_key_path)

        plugin.UpdateChainAndProcess(parser_mediator, registry_key, **kwargs)

        return storage_writer
