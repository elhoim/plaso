"""Windows Registry plugin to parse the Group Policy History keys.

Also see:
  https://learn.microsoft.com/en-us/windows/win32/api/userenv/ns-userenv-group_policy_objectw
"""

import re

from plaso.containers import events
from plaso.parsers import winreg_parser
from plaso.parsers.winreg_plugins import interface


class GroupPolicyHistoryEventData(events.EventData):
    """Group Policy History event data attribute container.

    Attributes:
      directory_service_path (str): Active Directory path of the Group Policy Object
          (GPO).
      display_name (str): display name of the GPO.
      extension_identifier (str): identifier (GUID) of the client-side extension that
          processed the GPO.
      file_system_path (str): file system path of the GPO.
      key_path (str): Windows Registry key path.
      last_written_time (dfdatetime.DateTimeValues): entry last written date and time.
      link (str): Active Directory path of the site, domain or organizational unit
          the GPO is linked to.
      link_type (int): type of object the GPO is linked to.
      name (str): unique name of the GPO, which typically is a GUID.
      values (list[tuple[str, str, str]]): name, data type and data of the additional
          values in the key.
      version (int): version of the GPO.
    """

    DATA_TYPE = "windows:registry:group_policy_history"

    def __init__(self):
        """Initializes event data."""
        super().__init__(data_type=self.DATA_TYPE)
        self.directory_service_path = None
        self.display_name = None
        self.extension_identifier = None
        self.file_system_path = None
        self.key_path = None
        self.last_written_time = None
        self.link = None
        self.link_type = None
        self.name = None
        self.values = None
        self.version = None


class GroupPolicyHistoryRegistryKeyFilter(interface.WindowsRegistryKeyWithValuesFilter):
    """Group Policy History entry Windows Registry key filter."""

    # The history of user policies is stored in a sub key named after the security
    # identifier (SID) of the user.
    _KEY_PATH_RE = re.compile(
        r"HKEY_(CURRENT_USER|LOCAL_MACHINE)\\Software\\Microsoft\\Windows\\"
        r"CurrentVersion\\Group Policy\\(S-1-[0-9-]+\\)?History\\[^\\]+\\[0-9]+",
        re.IGNORECASE,
    )

    _VALUE_NAMES = ["GPOName"]

    def __init__(self):
        """Initializes a Group Policy History entry Windows Registry key filter."""
        super().__init__(self._VALUE_NAMES)

    def Match(self, registry_key):
        """Determines if a Windows Registry key matches the filter.

        Args:
          registry_key (dfwinreg.WinRegistryKey): Windows Registry key.

        Returns:
          bool: True if the keys match.
        """
        if not self._KEY_PATH_RE.fullmatch(registry_key.path):
            return False

        return super().Match(registry_key)


class GroupPolicyHistoryPlugin(interface.WindowsRegistryPlugin):
    """Windows Registry plugin to parse the Group Policy History keys."""

    NAME = "windows_group_policy_history"
    DATA_FORMAT = "Windows Group Policy history Registry data"

    FILTERS = frozenset([GroupPolicyHistoryRegistryKeyFilter()])

    def ExtractEvents(self, parser_mediator, registry_key, **kwargs):
        """Extracts events from a Windows Registry key.

        Args:
          parser_mediator (ParserMediator): mediates interactions between parsers and
              other components, such as storage and dfVFS.
          registry_key (dfwinreg.WinRegistryKey): Windows Registry key.
        """
        event_data = GroupPolicyHistoryEventData()
        event_data.directory_service_path = self._GetValueFromKey(
            registry_key, "DSPath"
        )
        event_data.display_name = self._GetValueFromKey(registry_key, "DisplayName")
        event_data.extension_identifier = registry_key.path.split("\\")[-2]
        event_data.file_system_path = self._GetValueFromKey(registry_key, "FileSysPath")
        event_data.key_path = registry_key.path
        event_data.last_written_time = registry_key.last_written_time
        event_data.link = self._GetValueFromKey(registry_key, "Link")
        event_data.link_type = self._GetValueFromKey(registry_key, "GPOLink")
        event_data.name = self._GetValueFromKey(registry_key, "GPOName")
        event_data.values = self._GetValuesFromKey(
            parser_mediator,
            registry_key,
            names_to_skip=[
                "DisplayName",
                "DSPath",
                "FileSysPath",
                "GPOLink",
                "GPOName",
                "Link",
                "Version",
            ],
        )
        event_data.version = self._GetValueFromKey(registry_key, "Version")

        parser_mediator.ProduceEventData(event_data)


winreg_parser.WinRegistryParser.RegisterPlugin(GroupPolicyHistoryPlugin)
