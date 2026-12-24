"""Text parser plugin for MySQL 8.0 and later error log files.

Error log entries are written by the traditional error log sink, for example:

2026-12-24T22:08:43.770307Z 0 [System] [MY-010116] [Server] starting as process 1

Where a message can consist of multiple lines. The format of MySQL 5.7 and earlier
and of MariaDB, which have no error code and subsystem, is not supported.

Also see:
  https://dev.mysql.com/doc/refman/8.0/en/error-log-format.html
"""

import pyparsing

from dfdatetime import time_elements as dfdatetime_time_elements

from plaso.containers import events
from plaso.lib import errors
from plaso.parsers import text_parser
from plaso.parsers.text_plugins import interface


class MySQLErrorLogEventData(events.EventData):
    """MySQL error log event data.

    Attributes:
      error_code (str): error code, such as "MY-010116".
      message_body (str): message body.
      recorded_time (dfdatetime.DateTimeValues): date and time the log entry
          was recorded.
      severity (str): severity, such as "ERROR", "Note", "System" or "Warning".
      subsystem (str): name of the subsystem that produced the message, such as
          "InnoDB" or "Server".
      thread_identifier (int): identifier of the MySQL thread that produced
          the message.
    """

    DATA_TYPE = "mysql:error_log:entry"

    def __init__(self):
        """Initializes event data."""
        super().__init__(data_type=self.DATA_TYPE)
        self.error_code = None
        self.message_body = None
        self.recorded_time = None
        self.severity = None
        self.subsystem = None
        self.thread_identifier = None


class MySQLErrorLogTextPlugin(interface.TextPlugin):
    """Text parser plugin for MySQL 8.0 and later error log files."""

    NAME = "mysql_error"
    DATA_FORMAT = "MySQL error log (error.log) file"

    ENCODING = "utf-8"

    _TWO_DIGITS = pyparsing.Word(pyparsing.nums, exact=2).set_parse_action(
        lambda tokens: int(tokens[0], 10)
    )

    _FOUR_DIGITS = pyparsing.Word(pyparsing.nums, exact=4).set_parse_action(
        lambda tokens: int(tokens[0], 10)
    )

    _SIX_DIGITS = pyparsing.Word(pyparsing.nums, exact=6).set_parse_action(
        lambda tokens: int(tokens[0], 10)
    )

    _DATE_TIME = (
        _FOUR_DIGITS
        + pyparsing.Suppress("-")
        + _TWO_DIGITS
        + pyparsing.Suppress("-")
        + _TWO_DIGITS
        + pyparsing.Suppress("T")
        + _TWO_DIGITS
        + pyparsing.Suppress(":")
        + _TWO_DIGITS
        + pyparsing.Suppress(":")
        + _TWO_DIGITS
    )

    # The log_timestamps system variable determines if date and time values are
    # written in UTC or in local time with a time zone offset, for example:
    # 2026-12-24T22:08:43.770307Z or 2026-12-24T23:08:43.770307+01:00
    _DATE_TIME_WITH_FRACTION = pyparsing.Group(
        _DATE_TIME
        + pyparsing.Suppress(".")
        + _SIX_DIGITS
        + (
            pyparsing.Suppress("Z")
            | (
                pyparsing.Word("+-", exact=1)
                + _TWO_DIGITS
                + pyparsing.Suppress(":")
                + _TWO_DIGITS
            )
        )
    ).set_results_name("date_time")

    # A message continues until the start of the next log entry. Note that
    # the leading white space must be preserved, otherwise the end-of-line of an
    # empty message is skipped and the next log entry considered the message.
    _MESSAGE_BODY = (
        pyparsing.Regex(
            r"[^\n]*(?:\n(?!\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[.Z])[^\n]*)*\n?"
        )
        .leave_whitespace()
        .set_results_name("message_body")
    )

    _LOG_LINE = (
        _DATE_TIME_WITH_FRACTION
        + pyparsing.Word(pyparsing.nums).set_results_name("thread_identifier")
        + pyparsing.Suppress("[")
        + pyparsing.Word(pyparsing.alphas).set_results_name("severity")
        + pyparsing.Suppress("]")
        + pyparsing.Suppress("[")
        + pyparsing.Regex(r"MY-[0-9]+").set_results_name("error_code")
        + pyparsing.Suppress("]")
        + pyparsing.Suppress("[")
        + pyparsing.Regex(r"[^\]\n]*").set_results_name("subsystem")
        + pyparsing.Suppress("]")
        + _MESSAGE_BODY
    )

    # If not run as root mysqld_safe also writes to the error log, see log_generic
    # in scripts/mysqld_safe.sh, for example:
    # 2026-12-24T22:48:21.946111Z mysqld_safe Starting mysqld daemon
    _MYSQLD_SAFE_LINE = (
        _DATE_TIME_WITH_FRACTION
        + pyparsing.FollowedBy(pyparsing.Literal("mysqld_safe "))
        + _MESSAGE_BODY
    )

    # The signal handler writes a different format when the server crashes, see
    # print_fatal_signal in sql/signal_handler.cc, for example:
    # 2026-12-24T22:09:29Z UTC - mysqld got signal 11 ;
    _SIGNAL_LINE = (
        pyparsing.Group(_DATE_TIME + pyparsing.Suppress("Z UTC -")).set_results_name(
            "date_time"
        )
        + _MESSAGE_BODY
    )

    _LINE_STRUCTURES = [
        ("log_line", _LOG_LINE),
        ("mysqld_safe_line", _MYSQLD_SAFE_LINE),
        ("signal_line", _SIGNAL_LINE),
    ]

    # Note that MySQL 5.7 and earlier have the same mysqld_safe lines, hence these
    # are not sufficient to identify the format.
    VERIFICATION_GRAMMAR = (
        pyparsing.Suppress(pyparsing.ZeroOrMore(_MYSQLD_SAFE_LINE)) + _LOG_LINE
    )

    def _ParseRecord(self, parser_mediator, key, structure):
        """Parses a pyparsing structure.

        Args:
          parser_mediator (ParserMediator): mediates interactions between parsers
              and other components, such as storage and dfVFS.
          key (str): name of the parsed structure.
          structure (pyparsing.ParseResults): tokens from a parsed log line.

        Raises:
          ParseError: if the structure cannot be parsed.
        """
        time_elements_structure = self._GetValueFromStructure(structure, "date_time")

        event_data = MySQLErrorLogEventData()
        event_data.error_code = self._GetValueFromStructure(structure, "error_code")
        event_data.message_body = self._GetStringValueFromStructure(
            structure, "message_body"
        )
        event_data.recorded_time = self._ParseTimeElements(time_elements_structure)
        event_data.severity = self._GetValueFromStructure(structure, "severity")
        event_data.subsystem = self._GetStringValueFromStructure(structure, "subsystem")
        event_data.thread_identifier = self._GetDecimalValueFromStructure(
            structure, "thread_identifier"
        )

        parser_mediator.ProduceEventData(event_data)

    def _ParseTimeElements(self, time_elements_structure):
        """Parses date and time elements of a log line.

        Args:
          time_elements_structure (pyparsing.ParseResults): date and time elements
              of a log line.

        Returns:
          dfdatetime.TimeElements: date and time value.

        Raises:
          ParseError: if a valid date and time value cannot be derived from
              the time elements.
        """
        try:
            if len(time_elements_structure) == 6:
                return dfdatetime_time_elements.TimeElements(
                    time_elements_tuple=tuple(time_elements_structure),
                    time_zone_offset=0,
                )

            time_zone_offset = 0
            if len(time_elements_structure) > 7:
                time_zone_sign, time_zone_hours, time_zone_minutes = (
                    time_elements_structure[7:]
                )
                time_zone_offset = (time_zone_hours * 60) + time_zone_minutes
                if time_zone_sign == "-":
                    time_zone_offset *= -1

            return dfdatetime_time_elements.TimeElementsInMicroseconds(
                time_elements_tuple=tuple(time_elements_structure[:7]),
                time_zone_offset=time_zone_offset,
            )

        except (IndexError, TypeError, ValueError) as exception:
            raise errors.ParseError(
                f"Unable to parse time elements with error: {exception!s}"
            )

    def CheckRequiredFormat(self, parser_mediator, text_reader):
        """Check if the log record has the minimal structure required by the plugin.

        Args:
          parser_mediator (ParserMediator): mediates interactions between parsers
              and other components, such as storage and dfVFS.
          text_reader (EncodedTextReader): text reader.

        Returns:
          bool: True if this is the correct plugin, False otherwise.
        """
        try:
            structure = self._VerifyString(text_reader.lines)
        except errors.ParseError:
            return False

        time_elements_structure = self._GetValueFromStructure(structure, "date_time")

        try:
            self._ParseTimeElements(time_elements_structure)
        except errors.ParseError:
            return False

        return True


text_parser.TextLogParser.RegisterPlugin(MySQLErrorLogTextPlugin)
