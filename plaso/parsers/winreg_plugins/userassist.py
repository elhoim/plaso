"""The UserAssist Windows Registry plugin."""

import codecs
import os
import re
import string

from dfdatetime import filetime as dfdatetime_filetime

from plaso.containers import events
from plaso.helpers.windows import known_folders
from plaso.lib import dtfabric_helper
from plaso.lib import errors
from plaso.parsers import winreg_parser
from plaso.parsers.winreg_plugins import interface


class UserAssistWindowsRegistryEventData(events.EventData):
    """UserAssist Windows Registry event data.

    Attributes:
      application_focus_count (int): application focus count.
      application_focus_duration (int): application focus duration.
      entry_index (int): entry index.
      key_path (str): Windows Registry key path.
      last_execution_time (dfdatetime.DateTimeValues): date and time the application was
          last executed (or run).
      number_of_executions (int): number of executions.
      value_name (str): name of the Windows Registry value.
    """

    DATA_TYPE = "windows:registry:userassist"

    def __init__(self):
        """Initializes event data."""
        super().__init__(data_type=self.DATA_TYPE)
        self.application_focus_count = None
        self.application_focus_duration = None
        self.entry_index = None
        self.key_path = None
        self.last_execution_time = None
        self.number_of_executions = None
        self.value_name = None


class UserAssistWindowsRegistryKeyPathFilter(interface.BaseWindowsRegistryKeyFilter):
    """UserAssist Windows Registry key path filter.

    Matches every GUID sub key of the UserAssist key.
    """

    _KEY_PATH_REGEX = re.compile(
        r"HKEY_CURRENT_USER\\Software\\(Wow6432Node\\)?Microsoft\\Windows\\"
        r"CurrentVersion\\Explorer\\UserAssist\\"
        r"\{[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}\}",
        re.IGNORECASE,
    )

    def Match(self, registry_key):
        """Determines if a Windows Registry key matches the filter.

        Args:
          registry_key (dfwinreg.WinRegistryKey): Windows Registry key.

        Returns:
          bool: True if the keys match.
        """
        return bool(self._KEY_PATH_REGEX.fullmatch(registry_key.path))


class UserAssistPlugin(interface.WindowsRegistryPlugin, dtfabric_helper.DtFabricHelper):
    """Plugin that parses an UserAssist key."""

    NAME = "userassist"
    DATA_FORMAT = "User Assist Registry data"

    CONTEXT_KEYS = {
        "settings_key": (
            "HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\"
            "Explorer\\UserAssist\\Settings"
        )
    }

    FILTERS = frozenset([UserAssistWindowsRegistryKeyPathFilter()])

    _DEFINITION_FILE = os.path.join(os.path.dirname(__file__), "userassist.yaml")

    # Windows 7 beta obfuscates the value names with a Vigenere cipher instead of
    # ROT-13. Also see:
    # https://winreg-kb.readthedocs.io/en/latest/sources/explorer-keys/User-assist.html
    _VIGENERE_KEY = "BWHQNKTEZYFSLMRGXADUJOPIVC"

    # The value name "UEME_CTLSESSION" obfuscated with the Vigenere cipher.
    _VIGENERE_SESSION_VALUE_NAME = "VATU_MMPRCXKTAE"

    def _DecodeVigenere(self, value_name):
        """Decodes a value name obfuscated with the Windows 7 beta Vigenere cipher.

        Note that characters outside of the ASCII [A-Za-z] range are not obfuscated,
        but do advance the position in the key.

        Args:
          value_name (str): obfuscated value name.

        Returns:
          str: value name.
        """
        characters = []
        for index, character in enumerate(value_name):
            for alphabet in (string.ascii_lowercase, string.ascii_uppercase):
                if character in alphabet:
                    key_character = self._VIGENERE_KEY[index % len(self._VIGENERE_KEY)]
                    shift = string.ascii_uppercase.index(key_character)
                    character = alphabet[(alphabet.index(character) - shift) % 26]
                    break

            characters.append(character)

        return "".join(characters)

    def _NamesAreObfuscated(self, settings_key):
        """Determines if the settings indicate value names are obfuscated.

        Args:
          settings_key (dfwinreg.WinRegistryKey): UserAssist Settings key or None if
              not available.

        Returns:
          bool: False if the NoEncrypt setting is set, True otherwise.
        """
        if not settings_key:
            return True

        registry_value = settings_key.GetValueByName("NoEncrypt")
        if not registry_value or not registry_value.DataIsInteger():
            return True

        return not registry_value.GetDataAsObject()

    # pylint: disable=arguments-differ
    def ExtractEvents(self, parser_mediator, registry_key, settings_key=None, **kwargs):
        """Extracts events from a Windows Registry key.

        Args:
          parser_mediator (ParserMediator): mediates interactions between parsers
              and other components, such as storage and dfVFS.
          registry_key (dfwinreg.WinRegistryKey): Windows Registry key.
          settings_key (Optional[dfwinreg.WinRegistryKey]): UserAssist Settings key.
        """
        version_value = registry_key.GetValueByName("Version")
        count_subkey = registry_key.GetSubkeyByName("Count")

        if not version_value:
            parser_mediator.ProduceWarning("missing version value")
            return

        if not version_value.DataIsInteger():
            parser_mediator.ProduceWarning("unsupported version value data type")
            return

        format_version = version_value.GetDataAsObject()
        if format_version not in (3, 5):
            parser_mediator.ProduceWarning(
                f"unsupported format version: {format_version:d}"
            )
            return

        if not count_subkey:
            parser_mediator.ProduceWarning("missing count subkey")
            return

        names_are_obfuscated = self._NamesAreObfuscated(settings_key)
        names_use_vigenere = names_are_obfuscated and count_subkey.GetValueByName(
            self._VIGENERE_SESSION_VALUE_NAME
        )

        userassist_entry_index = 0

        for registry_value in count_subkey.GetValues():
            value_name = registry_value.name
            if names_use_vigenere:
                value_name = self._DecodeVigenere(value_name)
            elif names_are_obfuscated:
                value_name = codecs.decode(value_name, "rot-13")

            if format_version == 5:
                path_segments = value_name.split("\\")

                for segment_index, path_segment in enumerate(path_segments):
                    path = known_folders.WindowsKnownFoldersHelper.GetPath(path_segment)
                    if path:
                        path_segments[segment_index] = path

                value_name = "\\".join(path_segments)
                # Check if we might need to substitute values.
                if "%" in value_name:
                    value_name = parser_mediator.ExpandWindowsPath(value_name)

            if value_name == "UEME_CTLSESSION":
                continue

            if format_version == 3:
                entry_map = self._GetDataTypeMap("user_assist_entry_v3")
                entry_data_size = 16
            elif format_version == 5:
                entry_map = self._GetDataTypeMap("user_assist_entry_v5")
                entry_data_size = 72
            else:
                parser_mediator.ProduceWarning(
                    f"unsupported format version: {format_version:d}"
                )
                continue

            if not registry_value.DataIsBinaryData():
                parser_mediator.ProduceWarning(
                    f"unsupported value data type: {registry_value.data_type_string:s}"
                )
                continue

            value_data_size = len(registry_value.data)
            if entry_data_size != value_data_size:
                parser_mediator.ProduceWarning(
                    f"unsupported value data size: {value_data_size:d}"
                )
                continue

            try:
                user_assist_entry = self._ReadStructureFromByteStream(
                    registry_value.data, 0, entry_map
                )
            except (ValueError, errors.ParseError) as exception:
                parser_mediator.ProduceWarning(
                    f"unable to parse UserAssist entry value with error: {exception!s}"
                )
                continue

            event_data = UserAssistWindowsRegistryEventData()
            event_data.key_path = count_subkey.path
            event_data.number_of_executions = user_assist_entry.number_of_executions
            event_data.value_name = value_name

            if format_version == 3:
                if event_data.number_of_executions > 5:
                    event_data.number_of_executions -= 5

            elif format_version == 5:
                userassist_entry_index += 1

                event_data.application_focus_count = (
                    user_assist_entry.application_focus_count
                )
                event_data.application_focus_duration = (
                    user_assist_entry.application_focus_duration
                )
                event_data.entry_index = userassist_entry_index

            timestamp = user_assist_entry.last_execution_time
            if timestamp:
                event_data.last_execution_time = dfdatetime_filetime.Filetime(
                    timestamp=timestamp
                )

            parser_mediator.ProduceEventData(event_data)


winreg_parser.WinRegistryParser.RegisterPlugin(UserAssistPlugin)
