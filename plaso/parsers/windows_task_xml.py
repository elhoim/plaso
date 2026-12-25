"""Parser for Windows Task Scheduler XML task definition files.

Since Windows Vista Task Scheduler stores task definitions in:
%SystemRoot%\\System32\\Tasks

Also see:
  https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-tsch/0d6383e4-de92-43e7-b0bb-a60cfa36379f
"""

import codecs
import os
import re

from xml.parsers import expat

from defusedxml import ElementTree

from dfdatetime import time_elements as dfdatetime_time_elements

from plaso.containers import events
from plaso.lib import errors
from plaso.parsers import interface
from plaso.parsers import manager


class WindowsTaskXMLActionEventData(events.EventData):
    """Windows Task Scheduler XML action event data.

    Attributes:
      action_type (str): type of action, such as "Exec" or "ComHandler".
      application (str): path of the executable of an Exec action.
      author (str): author of the task.
      class_identifier (str): COM class identifier of a ComHandler action.
      description (str): description of the task.
      parameters (str): command line parameters of an Exec action.
      principal (str): user or group, as a name or SID, the task runs as.
      registration_time (dfdatetime.DateTimeValues): date and time the task was
          registered.
      uri (str): location of the task in Task Scheduler.
      working_directory (str): working directory of an Exec action.
    """

    DATA_TYPE = "windows:task_xml:action"

    def __init__(self):
        """Initializes event data."""
        super().__init__(data_type=self.DATA_TYPE)
        self.action_type = None
        self.application = None
        self.author = None
        self.class_identifier = None
        self.description = None
        self.parameters = None
        self.principal = None
        self.registration_time = None
        self.uri = None
        self.working_directory = None


class WindowsTaskXMLTriggerEventData(events.EventData):
    """Windows Task Scheduler XML trigger event data.

    Attributes:
      end_time (dfdatetime.DateTimeValues): date and time the trigger is
          deactivated.
      start_time (dfdatetime.DateTimeValues): date and time the trigger is
          activated.
      trigger_type (str): type of trigger, such as "LogonTrigger".
      uri (str): location of the task in Task Scheduler.
    """

    DATA_TYPE = "windows:task_xml:trigger"

    def __init__(self):
        """Initializes event data."""
        super().__init__(data_type=self.DATA_TYPE)
        self.end_time = None
        self.start_time = None
        self.trigger_type = None
        self.uri = None


class WindowsTaskXMLParser(interface.FileObjectParser):
    """Parses Windows Task Scheduler XML task definition files."""

    NAME = "windows_task_xml"
    DATA_FORMAT = "Windows Task Scheduler XML task definition file"

    _HEADER_READ_SIZE = 1024

    _NAMESPACE = "http://schemas.microsoft.com/windows/2004/02/mit/task"

    _NAMESPACE_PREFIX = f"{{{_NAMESPACE:s}}}"

    _HEADER_RE = re.compile(
        r"(<\?xml\s[^>]*\?>)?\s*<Task\s([^>]*\s)?xmlns\s*=\s*[\"']"
        f"{re.escape(_NAMESPACE):s}[\"']"
    )

    # Task Scheduler writes UTF-16 little-endian with a byte-order mark.
    _ENCODING_PER_BYTE_ORDER_MARK = (
        (codecs.BOM_UTF16_LE, "utf-16-le"),
        (codecs.BOM_UTF16_BE, "utf-16-be"),
        (codecs.BOM_UTF8, "utf-8"),
    )

    def _CheckHeader(self, data):
        """Checks if the data starts with a Task root element.

        Args:
          data (bytes): start of the file.

        Returns:
          bool: True if the data starts with a Task root element in the Task
              Scheduler namespace.
        """
        encoding = "utf-8"
        for (
            byte_order_mark,
            byte_order_mark_encoding,
        ) in self._ENCODING_PER_BYTE_ORDER_MARK:
            if data.startswith(byte_order_mark):
                data = data[len(byte_order_mark) :]
                encoding = byte_order_mark_encoding
                break

        # The data can end within a multi-byte character.
        header = data.decode(encoding, errors="replace")
        return bool(self._HEADER_RE.match(header))

    def _GetText(self, xml_element, path):
        """Retrieves the text of a descendant XML element.

        Args:
          xml_element (xml.etree.ElementTree.Element): XML element.
          path (str): path of the descendant, relative to the XML element.

        Returns:
          str: text or None if not available.
        """
        text = xml_element.findtext(path, namespaces={"": self._NAMESPACE})
        if text:
            text = text.strip()
        return text or None

    def _ParseDateTime(self, parser_mediator, xml_element, path):
        """Parses the date and time in a descendant XML element.

        Args:
          parser_mediator (ParserMediator): mediates interactions between parsers and
              other components, such as storage and dfVFS.
          xml_element (xml.etree.ElementTree.Element): XML element.
          path (str): path of the descendant, relative to the XML element.

        Returns:
          dfdatetime.TimeElementsInMicroseconds: date and time value or None if not
              available.
        """
        date_time_string = self._GetText(xml_element, path)
        if not date_time_string:
            return None

        date_time = dfdatetime_time_elements.TimeElementsInMicroseconds()
        try:
            date_time.CopyFromStringISO8601(date_time_string)
        except ValueError as exception:
            parser_mediator.ProduceWarning(
                f"unable to parse {path:s}: {date_time_string:s} with error: "
                f"{exception!s}"
            )
            return None

        # A date and time without a time zone offset is in local time, see:
        # https://learn.microsoft.com/en-us/windows/win32/api/taskschd/nf-taskschd-itrigger-put_startboundary
        if date_time.time_zone_offset is None:
            date_time.is_local_time = True

        return date_time

    def _ParseTask(self, parser_mediator, xml_root):
        """Parses a Task XML element.

        Args:
          parser_mediator (ParserMediator): mediates interactions between parsers and
              other components, such as storage and dfVFS.
          xml_root (xml.etree.ElementTree.Element): Task XML element.
        """
        namespaces = {"": self._NAMESPACE}

        author = self._GetText(xml_root, "RegistrationInfo/Author")
        description = self._GetText(xml_root, "RegistrationInfo/Description")
        principal = self._GetText(
            xml_root, "Principals/Principal/UserId"
        ) or self._GetText(xml_root, "Principals/Principal/GroupId")
        registration_time = self._ParseDateTime(
            parser_mediator, xml_root, "RegistrationInfo/Date"
        )
        uri = self._GetText(xml_root, "RegistrationInfo/URI")

        for xml_element in xml_root.iterfind("Actions/*", namespaces=namespaces):
            event_data = WindowsTaskXMLActionEventData()
            event_data.action_type = xml_element.tag.removeprefix(
                self._NAMESPACE_PREFIX
            )
            event_data.application = self._GetText(xml_element, "Command")
            event_data.author = author
            event_data.class_identifier = self._GetText(xml_element, "ClassId")
            event_data.description = description
            event_data.parameters = self._GetText(xml_element, "Arguments")
            event_data.principal = principal
            event_data.registration_time = registration_time
            event_data.uri = uri
            event_data.working_directory = self._GetText(
                xml_element, "WorkingDirectory"
            )

            parser_mediator.ProduceEventData(event_data)

        for xml_element in xml_root.iterfind("Triggers/*", namespaces=namespaces):
            event_data = WindowsTaskXMLTriggerEventData()
            event_data.end_time = self._ParseDateTime(
                parser_mediator, xml_element, "EndBoundary"
            )
            event_data.start_time = self._ParseDateTime(
                parser_mediator, xml_element, "StartBoundary"
            )
            event_data.trigger_type = xml_element.tag.removeprefix(
                self._NAMESPACE_PREFIX
            )
            event_data.uri = uri

            parser_mediator.ProduceEventData(event_data)

    def ParseFileObject(self, parser_mediator, file_object):
        """Parses a Windows Task Scheduler XML file-like object.

        Args:
          parser_mediator (ParserMediator): mediates interactions between parsers and
              other components, such as storage and dfVFS.
          file_object (dfvfs.FileIO): file-like object.

        Raises:
          WrongParser: when the file cannot be parsed.
        """
        data = file_object.read(self._HEADER_READ_SIZE)
        if not self._CheckHeader(data):
            raise errors.WrongParser("Not a Windows Task Scheduler XML file")

        file_object.seek(0, os.SEEK_SET)

        try:
            xml_tree = ElementTree.parse(file_object)
        except (
            LookupError,
            ValueError,
            ElementTree.ParseError,
            expat.ExpatError,
        ) as exception:
            parser_mediator.ProduceWarning(
                f"unable to parse XML with error: {exception!s}"
            )
            return

        self._ParseTask(parser_mediator, xml_tree.getroot())


manager.ParsersManager.RegisterParser(WindowsTaskXMLParser)
