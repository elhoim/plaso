"""Parser for GNOME Shell application state (application_state) files.

GNOME Shell stores the application usage in the file:
~/.local/share/gnome-shell/application_state

Also see:
  https://gitlab.gnome.org/GNOME/gnome-shell/-/blob/48.0/src/shell-app-usage.c
"""

import math
import os

from xml.parsers import expat

from defusedxml import ElementTree

from dfdatetime import posix_time as dfdatetime_posix_time

from plaso.containers import events
from plaso.lib import errors
from plaso.parsers import interface
from plaso.parsers import manager


class GNOMEApplicationStateEventData(events.EventData):
    """GNOME Shell application state event data.

    Attributes:
      application_identifier (str): identifier of the application, which is the name
          of its desktop file.
      last_seen_time (dfdatetime.DateTimeValues): date and time GNOME Shell last saw
          the application start or have the focus.
      score (float): usage score of the application.
    """

    DATA_TYPE = "gnome:application_state:entry"

    def __init__(self):
        """Initializes event data."""
        super().__init__(data_type=self.DATA_TYPE)
        self.application_identifier = None
        self.last_seen_time = None
        self.score = None


class GNOMEApplicationStateParser(interface.FileObjectParser):
    """Parses GNOME Shell application state (application_state) files."""

    NAME = "gnome_application_state"
    DATA_FORMAT = "GNOME Shell application state (application_state) file"

    # GNOME Shell writes the XML declaration and root element as a fixed string.
    _FILE_HEADER = b'<?xml version="1.0"?>\n<application-state>'

    def _ParseApplicationElement(self, parser_mediator, xml_element):
        """Parses an application XML element.

        Args:
          parser_mediator (ParserMediator): mediates interactions between parsers and
              other components, such as storage and dfVFS.
          xml_element (xml.etree.ElementTree.Element): application XML element.
        """
        corrupted = False

        event_data = GNOMEApplicationStateEventData()
        event_data.application_identifier = xml_element.get("id")

        last_seen = xml_element.get("last-seen")
        try:
            timestamp = int(last_seen, 10)

            # GNOME Shell writes the timestamp as an unsigned 32-bit integer.
            if not 0 <= timestamp <= 0xFFFFFFFF:
                raise ValueError("timestamp value out of bounds")

            # GNOME Shell writes 0 for an application it did not see yet.
            if timestamp:
                event_data.last_seen_time = dfdatetime_posix_time.PosixTime(
                    timestamp=timestamp
                )
        except (TypeError, ValueError):
            parser_mediator.ProduceWarning(f"unsupported last seen time: {last_seen!s}")
            corrupted = True

        score = xml_element.get("score")
        try:
            value = float(score)
            if not math.isfinite(value):
                raise ValueError("score value out of bounds")

            event_data.score = value
        except (TypeError, ValueError):
            parser_mediator.ProduceWarning(f"unsupported score: {score!s}")
            corrupted = True

        parser_mediator.ProduceEventData(event_data, corrupted=corrupted)

    def ParseFileObject(self, parser_mediator, file_object):
        """Parses a GNOME Shell application state file-like object.

        Args:
          parser_mediator (ParserMediator): mediates interactions between parsers and
              other components, such as storage and dfVFS.
          file_object (dfvfs.FileIO): file-like object.

        Raises:
          WrongParser: when the file cannot be parsed.
        """
        data = file_object.read(len(self._FILE_HEADER))
        if data != self._FILE_HEADER:
            raise errors.WrongParser("Not a GNOME Shell application state file")

        file_object.seek(0, os.SEEK_SET)

        try:
            xml_tree = ElementTree.parse(file_object)
        except (ValueError, ElementTree.ParseError, expat.ExpatError) as exception:
            parser_mediator.ProduceWarning(
                f"unable to parse XML with error: {exception!s}"
            )
            return

        for xml_element in xml_tree.iterfind("context/application"):
            self._ParseApplicationElement(parser_mediator, xml_element)


manager.ParsersManager.RegisterParser(GNOMEApplicationStateParser)
