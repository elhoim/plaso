"""Parser for mbox files.

Only the headers of the messages are parsed. Note that mbox files, and the messages they
contain, are commonly created from untrusted input, hence that the size of the data that
is kept in memory is limited.

Also see:
  https://www.rfc-editor.org/rfc/rfc4155
  https://www.rfc-editor.org/rfc/rfc5322
"""

import os
import re

from email import errors as email_errors
from email import header as email_header
from email import utils as email_utils

from dfdatetime import time_elements as dfdatetime_time_elements

from plaso.containers import events
from plaso.lib import errors
from plaso.lib import specification
from plaso.parsers import interface
from plaso.parsers import manager


class MboxMessageEventData(events.EventData):
    """Mbox message event data.

    Attributes:
      message_identifier (str): message identifier, as defined by the Message-ID
          header.
      recipients (str): recipients, as defined by the To header.
      sender (str): sender, as defined by the From header.
      sent_time (dfdatetime.DateTimeValues): date and time the message was sent, as
          defined by the Date header.
      subject (str): subject, as defined by the Subject header.
    """

    DATA_TYPE = "mbox:message"

    def __init__(self):
        """Initializes event data."""
        super().__init__(data_type=self.DATA_TYPE)
        self.message_identifier = None
        self.recipients = None
        self.sender = None
        self.sent_time = None
        self.subject = None


# A separator line is formatted as: "From " SENDER " " DATE, for example:
# From alice@example.com Thu Dec 24 10:15:00 2026
# where some implementations add a time zone before the year or text after it.
_SEPARATOR_LINE_EXPRESSION = (
    rb"From (?:[^\r\n]{0,512} )?(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) "
    rb"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) [ 0-3]?[0-9] "
    rb"[0-9]{2}:[0-9]{2}(?::[0-9]{2})?(?: [0-9A-Za-z+-]{1,8}){0,2} [0-9]{4}"
    rb"(?: [^\r\n]{0,64})?\r?\n"
)

# The first header can be preceded by a quoted separator line.
_MESSAGE_START_EXPRESSION = (
    _SEPARATOR_LINE_EXPRESSION
    + rb"(?:>From [^\r\n]{0,512}\r?\n)?[!-9;-~]{1,128}[ \t]{0,8}:"
)


class MboxFileReader:
    """Reads lines and messages from an mbox file-like object."""

    # Maximum size of the start of a message, that is matched by
    # _MESSAGE_START_EXPRESSION.
    MAXIMUM_MESSAGE_START_SIZE = 2048

    _CHUNK_SIZE = 1024 * 1024
    _MAXIMUM_LINE_SIZE = 8192

    # A message is preceded by an empty line.
    _NEXT_MESSAGE_RE = re.compile(rb"\n\r?\n(?=" + _MESSAGE_START_EXPRESSION + rb")")

    def __init__(self, file_object):
        """Initializes an mbox file reader.

        Args:
          file_object (dfvfs.FileIO): file-like object.
        """
        super().__init__()
        self._data = b""
        self._file_object = file_object
        self._position = 0

    def _ReadChunk(self):
        """Reads a chunk of data and discards the data that was already used.

        Returns:
          bool: True if data was read or False if there is no more data.
        """
        chunk = self._file_object.read(self._CHUNK_SIZE)
        if not chunk:
            return False

        # Preserve the end-of-line characters needed to match an empty line.
        start_position = max(0, self._position - 3)
        self._data = b"".join([self._data[start_position:], chunk])
        self._position -= start_position

        return True

    def ReadLine(self):
        """Reads a line.

        Returns:
          bytes: line without end-of-line characters, where a line that exceeds
              the maximum line size is truncated, or None if there is no more data.
        """
        line = b""
        while True:
            end_position = self._data.find(b"\n", self._position)
            has_end_of_line = end_position != -1
            if not has_end_of_line:
                end_position = len(self._data)

            remaining_size = self._MAXIMUM_LINE_SIZE - len(line)
            line += self._data[
                self._position : min(end_position, self._position + remaining_size)
            ]
            self._position = end_position

            if has_end_of_line:
                self._position += 1
                return line.rstrip(b"\r")

            if not self._ReadChunk():
                return line or None

    def SkipToNextMessage(self):
        """Skips to the separator line of the next message.

        Returns:
          bool: True if there is a next message.
        """
        while True:
            match = self._NEXT_MESSAGE_RE.search(self._data, max(0, self._position - 3))
            if match:
                self._position = match.end()
                return True

            self._position = max(
                self._position, len(self._data) - self.MAXIMUM_MESSAGE_START_SIZE
            )
            if not self._ReadChunk():
                return False


class MboxParser(interface.FileObjectParser):
    """Parser for mbox files."""

    NAME = "mbox"
    DATA_FORMAT = "mbox mailbox file"

    _MESSAGE_START_RE = re.compile(_MESSAGE_START_EXPRESSION)

    _HEADER_NAME_RE = re.compile(rb"([!-9;-~]{1,128})[ \t]{0,8}:")

    _SUPPORTED_HEADERS = frozenset([b"date", b"from", b"message-id", b"subject", b"to"])

    # Values that exceed the maximum size are truncated.
    _MAXIMUM_HEADER_VALUE_SIZE = 8192

    _MAXIMUM_TIME_ZONE_OFFSET = 14 * 60

    def _DecodeHeaderValue(self, value):
        """Decodes a header value.

        Args:
          value (bytes): header value.

        Returns:
          str: header value, where encoded words, as defined by RFC 2047, are decoded
              if supported, or None if not available.
        """
        if not value:
            return None

        string = value.decode("utf-8", errors="backslashreplace").strip()

        if "=?" in string:
            try:
                string = str(
                    email_header.make_header(email_header.decode_header(string))
                )
            except (LookupError, ValueError, email_errors.MessageError):
                pass

            # Decoded values can contain surrogates, which cannot be encoded in UTF-8.
            string = string.encode("utf-8", errors="backslashreplace").decode("utf-8")

        return string or None

    def _ParseDateHeader(self, string):
        """Parses the value of a Date header.

        Args:
          string (str): value of the Date header.

        Returns:
          dfdatetime.TimeElements: date and time value.

        Raises:
          ParseError: if the value cannot be parsed.
        """
        try:
            datetime_object = email_utils.parsedate_to_datetime(string)
        except (IndexError, OverflowError, TypeError, ValueError):
            raise errors.ParseError("unsupported date and time string")

        time_zone_offset = datetime_object.utcoffset()
        if time_zone_offset is not None:
            time_zone_offset = int(time_zone_offset.total_seconds() // 60)
            if abs(time_zone_offset) > self._MAXIMUM_TIME_ZONE_OFFSET:
                raise errors.ParseError("time zone offset value out of bounds")

        elif "-0000" in string:
            # Defined by RFC 5322 as UTC without information about the local time zone.
            time_zone_offset = 0

        date_time = dfdatetime_time_elements.TimeElements(
            time_elements_tuple=datetime_object.timetuple()[:6],
            time_zone_offset=time_zone_offset,
        )
        if time_zone_offset is None:
            # The time zone is missing or not supported.
            date_time.is_local_time = True

        return date_time

    def _ParseMessage(self, parser_mediator, file_reader):
        """Parses a message.

        Args:
          parser_mediator (ParserMediator): mediates interactions between parsers
              and other components, such as storage and dfVFS.
          file_reader (MboxFileReader): mbox file reader.
        """
        headers = self._ReadHeaders(file_reader)

        event_data = MboxMessageEventData()
        event_data.message_identifier = self._DecodeHeaderValue(
            headers.get(b"message-id")
        )
        event_data.recipients = self._DecodeHeaderValue(headers.get(b"to"))
        event_data.sender = self._DecodeHeaderValue(headers.get(b"from"))
        event_data.subject = self._DecodeHeaderValue(headers.get(b"subject"))

        date_string = self._DecodeHeaderValue(headers.get(b"date"))
        if date_string:
            date_string = date_string[:128]
            try:
                event_data.sent_time = self._ParseDateHeader(date_string)
            except errors.ParseError as exception:
                parser_mediator.ProduceWarning(
                    f'unable to parse date header: "{date_string:s}" with error: '
                    f"{exception!s}"
                )

        parser_mediator.ProduceEventData(event_data)

    def _ReadHeaders(self, file_reader):
        """Reads the headers of a message.

        Args:
          file_reader (MboxFileReader): mbox file reader.

        Returns:
          dict[bytes, bytes]: values of the supported headers per name in lower case,
              where the first value is used if a header occurs more than once.
        """
        headers = {}
        header_name = None

        # Read the separator line.
        file_reader.ReadLine()

        line = file_reader.ReadLine()
        if line and line.startswith(b">From "):
            line = file_reader.ReadLine()

        while line:
            if line[0] in b" \t":
                # Unfold a header value that consists of multiple lines.
                value = b" " + line.strip()

            else:
                match = self._HEADER_NAME_RE.match(line)
                if not match:
                    break

                header_name = match.group(1).lower()
                if header_name in headers or header_name not in self._SUPPORTED_HEADERS:
                    header_name = None

                value = line[match.end() :].strip()

            if header_name:
                value = headers.get(header_name, b"") + value
                headers[header_name] = value[: self._MAXIMUM_HEADER_VALUE_SIZE]

            line = file_reader.ReadLine()

        return headers

    @classmethod
    def GetFormatSpecification(cls):
        """Retrieves the format specification.

        Returns:
          FormatSpecification: format specification.
        """
        format_specification = specification.FormatSpecification(cls.NAME)
        format_specification.AddNewSignature(b"From ", offset=0)
        return format_specification

    def ParseFileObject(self, parser_mediator, file_object):
        """Parses an mbox file-like object.

        Args:
          parser_mediator (ParserMediator): mediates interactions between parsers and
              other components, such as storage and dfVFS.
          file_object (dfvfs.FileIO): file-like object.

        Raises:
          WrongParser: when the file cannot be parsed.
        """
        file_object.seek(0, os.SEEK_SET)

        data = file_object.read(MboxFileReader.MAXIMUM_MESSAGE_START_SIZE)
        if not self._MESSAGE_START_RE.match(data):
            raise errors.WrongParser("Not an mbox file.")

        file_object.seek(0, os.SEEK_SET)

        file_reader = MboxFileReader(file_object)

        has_message = True
        while has_message and not parser_mediator.abort:
            self._ParseMessage(parser_mediator, file_reader)

            has_message = file_reader.SkipToNextMessage()


manager.ParsersManager.RegisterParser(MboxParser)
