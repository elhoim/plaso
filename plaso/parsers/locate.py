"""Parser for locate database (updatedb) files."""

import os

from dfdatetime import posix_time

from plaso.containers import events
from plaso.lib import definitions
from plaso.lib import dtfabric_helper
from plaso.lib import errors
from plaso.lib import specification
from plaso.parsers import interface
from plaso.parsers import manager


class LocateDatabaseEvent(events.EventData):
    """Linux locate database (updatedb) event data.

    Attributes:
      entries (list[str]): contents of the locate database (updatedb) entry.
      path (str): path of the locate database (updatedb) entry.
      written_time (dfdatetime.DateTimeValues): entry written date and time.
    """

    DATA_TYPE = "linux:locate_database:entry"

    def __init__(self):
        """Initializes event data."""
        super().__init__(data_type=self.DATA_TYPE)
        self.entries = None
        self.path = None
        self.written_time = None


class LocateDatabaseParser(interface.FileObjectParser, dtfabric_helper.DtFabricHelper):
    """Parser for locate database (updatedb) files."""

    NAME = "locate_database"
    DATA_FORMAT = "Locate database file (updatedb)"

    _DEFINITION_FILE = os.path.join(os.path.dirname(__file__), "locate.yaml")

    _DIRECTORY_ENTRY_TYPE_END = 2

    # Size of the fixed-size values that precede the path in a directory header.
    _DIRECTORY_HEADER_FIXED_SIZE = 16

    # Initial number of bytes to read for a directory header or its entries.
    _INITIAL_READ_SIZE = 4096

    def __init__(self):
        """Initializes a locate database (updatedb) file parser."""
        super().__init__()
        self._cstring_map = self._GetDataTypeMap("cstring")
        self._directory_header_map = self._GetDataTypeMap("directory_header")

    def _ParseDirectoryEntry(self, file_object, file_offset):
        """Parses a locate database (updatedb) directory entry.

        Args:
          file_object (dfvfs.FileIO): file-like object to be parsed.
          file_offset (int): offset of the directory entry relative to the start of the
              file.

        Returns:
          tuple[list[str], int]: names of sub directory entries and total number of
              bytes read.

        Raises:
          ParseError: if the directory entries cannot be read.
        """
        # The directory entries are small, hence these are read in bulk. If a directory
        # entry extends beyond the data that was read, more data is read.
        read_size = self._INITIAL_READ_SIZE
        is_last_read = False
        while not is_last_read:
            try:
                file_object.seek(file_offset, os.SEEK_SET)
                data = file_object.read(read_size)
            except OSError as exception:
                raise errors.ParseError(
                    f"Unable to read data at offset: 0x{file_offset:08x} with error: "
                    f"{exception!s}"
                )

            is_last_read = len(data) < read_size
            read_size *= 2

            sub_entry_names = []
            data_offset = 0

            while data_offset < len(data):
                if data[data_offset] == self._DIRECTORY_ENTRY_TYPE_END:
                    return sub_entry_names, data_offset + 1

                end_offset = data.find(b"\x00", data_offset + 1)
                if end_offset == -1:
                    break

                cstring_offset = data_offset + 1
                try:
                    sub_entry_name = data[cstring_offset:end_offset].decode("utf-8")
                except UnicodeDecodeError:
                    # Use dtFabric to raise a ParseError that describes the string.
                    sub_entry_name = self._ReadStructureFromByteStream(
                        data[cstring_offset : end_offset + 1],
                        file_offset + cstring_offset,
                        self._cstring_map,
                    )

                sub_entry_names.append(sub_entry_name)
                data_offset = end_offset + 1

        raise errors.ParseError(
            f"Unable to read data at offset: 0x{file_offset + len(data):08x} "
            f"with error: missing data"
        )

    def _ParseDirectoryHeader(self, file_object, file_offset):
        """Parses a locate database (updatedb) directory header.

        Args:
          file_object (dfvfs.FileIO): file-like object to be parsed.
          file_offset (int): offset of the directory header relative to the start of the
              file.

        Returns:
          tuple[directory_header, int]: directory header and number of bytes read.

        Raises:
          ParseError: if the directory header cannot be read.
        """
        try:
            file_object.seek(file_offset, os.SEEK_SET)
            data = file_object.read(self._INITIAL_READ_SIZE)
        except OSError:
            # Read only the directory header instead.
            data = b""

        data_size = data.find(b"\x00", self._DIRECTORY_HEADER_FIXED_SIZE) + 1
        if not data_size:
            return self._ReadStructureFromFileObject(
                file_object, file_offset, self._directory_header_map
            )

        directory_header = self._ReadStructureFromByteStream(
            data[:data_size], file_offset, self._directory_header_map
        )
        return directory_header, data_size

    @classmethod
    def GetFormatSpecification(cls):
        """Retrieves the format specification.

        Returns:
          FormatSpecification: format specification.
        """
        format_specification = specification.FormatSpecification(cls.NAME)
        format_specification.AddNewSignature(b"\x00mlocate", offset=0)
        return format_specification

    # pylint: disable=unused-argument
    def ParseFileObject(self, parser_mediator, file_object, **kwargs):
        """Parses a locate database (updatedb) file-like object.

        Args:
          parser_mediator (ParserMediator): mediates interactions between parsers and
              other components, such as storage and dfVFS.
          file_object (dfvfs.FileIO): file-like object to be parsed.

        Raises:
          WrongParser: when the file cannot be parsed, this will signal
              the event extractor to apply other parsers.
        """
        locate_database_header_map = self._GetDataTypeMap("locate_database_header")

        try:
            locate_database_header, file_offset = self._ReadStructureFromFileObject(
                file_object, 0, locate_database_header_map
            )
        except (ValueError, errors.ParseError) as exception:
            raise errors.WrongParser(
                f"Unable to parse locate database header with error: {exception!s}"
            )

        # Skip configuration block for now.
        file_offset += locate_database_header.configuration_block_size

        file_size = file_object.get_size()
        while file_offset + 16 < file_size:
            if parser_mediator.abort:
                break

            try:
                directory_header, data_size = self._ParseDirectoryHeader(
                    file_object, file_offset
                )
            except (ValueError, errors.ParseError) as exception:
                parser_mediator.ProduceWarning(
                    f"unable to parse locate directory header at offset: "
                    f"0x{file_offset:08x} with error: {exception!s}"
                )
                return

            file_offset += data_size

            corrupted = False

            timestamp = directory_header.nanoseconds + (
                directory_header.seconds * definitions.NANOSECONDS_PER_SECOND
            )
            try:
                entries, data_size = self._ParseDirectoryEntry(file_object, file_offset)

                file_offset += data_size

            except (ValueError, errors.ParseError) as exception:
                parser_mediator.ProduceWarning(
                    f"unable to parse directory entry at offset: 0x{file_offset:08x} "
                    f"with error: {exception!s}"
                )
                entries = None
                corrupted = True

            event_data = LocateDatabaseEvent()
            event_data.entries = entries or None
            event_data.path = directory_header.path
            event_data.written_time = posix_time.PosixTimeInNanoseconds(
                timestamp=timestamp
            )
            parser_mediator.ProduceEventData(event_data, corrupted=corrupted)

            if corrupted:
                break


manager.ParsersManager.RegisterParser(LocateDatabaseParser)
