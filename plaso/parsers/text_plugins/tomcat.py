"""Text parser plugin for Apache Tomcat log files.

This is the format of the catalina.out, catalina.<date>.log, localhost.<date>.log,
manager.<date>.log and host-manager.<date>.log files, that are written by Tomcat using
the OneLineFormatter with its default time format. The access log files of Tomcat are
supported by the Apache access log text parser plugin.

Also see:
  https://tomcat.apache.org/tomcat-11.0-doc/logging.html
"""

import re

import pyparsing

from dfdatetime import time_elements as dfdatetime_time_elements

from plaso.containers import events
from plaso.lib import errors
from plaso.parsers import text_parser
from plaso.parsers.text_plugins import interface


class TomcatLogEventData(events.EventData):
    """Apache Tomcat log event data.

    Attributes:
      level (str): severity level of the message, such as "SEVERE", which is in
          the language of the Java virtual machine.
      message_body (str): message body, including the stack trace if available.
      recorded_time (dfdatetime.DateTimeValues): date and time the log entry
          was recorded.
      source_class (str): name of the Java class that logged the message.
      source_method (str): name of the Java method that logged the message.
      thread (str): name of the thread that logged the message.
    """

    DATA_TYPE = "tomcat:log:entry"

    def __init__(self):
        """Initializes event data."""
        super().__init__(data_type=self.DATA_TYPE)
        self.level = None
        self.message_body = None
        self.recorded_time = None
        self.source_class = None
        self.source_method = None
        self.thread = None


class TomcatLogTextPlugin(interface.TextPlugin):
    """Text parser plugin for Apache Tomcat log files."""

    NAME = "tomcat"
    DATA_FORMAT = "Apache Tomcat log (catalina.out, catalina.log, localhost.log) file"

    ENCODING = "utf-8"

    # The month name is always in English.
    _MONTH_DICT = {
        "Jan": 1,
        "Feb": 2,
        "Mar": 3,
        "Apr": 4,
        "May": 5,
        "Jun": 6,
        "Jul": 7,
        "Aug": 8,
        "Sep": 9,
        "Oct": 10,
        "Nov": 11,
        "Dec": 12,
    }

    _TWO_DIGITS = pyparsing.Word(pyparsing.nums, exact=2).set_parse_action(
        lambda tokens: int(tokens[0], 10)
    )

    _THREE_DIGITS = pyparsing.Word(pyparsing.nums, exact=3).set_parse_action(
        lambda tokens: int(tokens[0], 10)
    )

    _FOUR_DIGITS = pyparsing.Word(pyparsing.nums, exact=4).set_parse_action(
        lambda tokens: int(tokens[0], 10)
    )

    _THREE_LETTERS = pyparsing.Word(pyparsing.alphas, exact=3)

    # Date and time values are formatted as: 24-Dec-2026 22:16:49.302
    _DATE_TIME = pyparsing.Group(
        _TWO_DIGITS
        + pyparsing.Suppress("-")
        + _THREE_LETTERS
        + pyparsing.Suppress("-")
        + _FOUR_DIGITS
        + _TWO_DIGITS
        + pyparsing.Suppress(":")
        + _TWO_DIGITS
        + pyparsing.Suppress(":")
        + _TWO_DIGITS
        + pyparsing.Suppress(".")
        + _THREE_DIGITS
    ).set_results_name("date_time")

    # Lines up to the next line that starts with a date and time value. Messages
    # can consist of multiple lines, that are not necessarily indented.
    _REMAINING_LINES = (
        r"[^\n]*(?:\n(?!\d{2}-[A-Z][a-z]{2}-\d{4} \d{2}:\d{2}:\d{2}\.\d{3} )[^\n]*)*"
    )

    # The level is a localized string, such as "INFO", "INFORMATION" or "情報".
    _LEVEL = pyparsing.Regex(r"[^\s\[\]]+")

    # The thread name can contain brackets, for example:
    # [ContainerBackgroundProcessor[StandardEngine[Catalina]]]
    _THREAD = (
        pyparsing.Suppress("[")
        + pyparsing.Regex(r"[^\n]*?(?=\] )").set_results_name("thread")
        + pyparsing.Suppress("]")
    )

    _LOG_LINE = (
        _DATE_TIME
        + _LEVEL.set_results_name("level")
        + _THREAD
        + pyparsing.Regex(r"[^\s.]+\.\S+").set_results_name("source")
        + pyparsing.Regex(_REMAINING_LINES)
        .leave_whitespace()
        .set_results_name("message_body")
        + pyparsing.Suppress(pyparsing.LineEnd())
    )

    _LINE_STRUCTURES = [("log_line", _LOG_LINE)]

    VERIFICATION_GRAMMAR = _LOG_LINE

    # The Java launcher writes these lines to catalina.out before Tomcat starts, for
    # example: "NOTE: Picked up JDK_JAVA_OPTIONS:  --add-opens=java.base/..."
    _JAVA_OPTIONS_LINES_RE = re.compile(
        r"(?:(?:NOTE: )?Picked up [A-Z_]+_OPTIONS: [^\n]*\n)*"
    )

    _CONTINUATION_LINES_RE = re.compile(
        r"(?!\d{2}-[A-Z][a-z]{2}-\d{4} \d{2}:\d{2}:\d{2}\.\d{3} )" + _REMAINING_LINES
    )

    def _ParseHeader(self, parser_mediator, text_reader):
        """Parses a text-log file header.

        Args:
          parser_mediator (ParserMediator): mediates interactions between parsers
              and other components, such as storage and dfVFS.
          text_reader (EncodedTextReader): text reader.
        """
        match = self._JAVA_OPTIONS_LINES_RE.match(text_reader.lines)
        if match.end() > 0:
            text_reader.SkipAhead(match.end())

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
        if key == "continuation_lines":
            raise errors.ParseError("lines without a date and time")

        time_elements_structure = self._GetValueFromStructure(structure, "date_time")

        source = self._GetValueFromStructure(structure, "source")
        source_class, _, source_method = source.rpartition(".")

        event_data = TomcatLogEventData()
        event_data.level = self._GetValueFromStructure(structure, "level")
        event_data.message_body = self._GetStringValueFromStructure(
            structure, "message_body"
        )
        event_data.recorded_time = self._ParseTimeElements(time_elements_structure)
        event_data.source_class = source_class
        event_data.source_method = source_method
        event_data.thread = self._GetStringValueFromStructure(structure, "thread")

        parser_mediator.ProduceEventData(event_data)

    def _ParseString(self, string):
        """Parses a string for known grammar.

        Args:
          string (str): string.

        Returns:
          tuple[str, pyparsing.ParseResults, int, int]: key, parsed tokens, start
              and end offset.

        Raises:
          ParseError: when the string cannot be parsed by the grammar.
        """
        # The remainder of a message that is larger than the lines buffer, such as
        # the output of a web application in catalina.out, is handled as a single
        # structure so that the log lines that follow are parsed.
        match = self._CONTINUATION_LINES_RE.match(string)
        if match and match.end() > 0:
            return "continuation_lines", match.group(), 0, match.end()

        return super()._ParseString(string)

    def _ParseTimeElements(self, time_elements_structure):
        """Parses date and time elements of a log line.

        Args:
          time_elements_structure (pyparsing.ParseResults): date and time elements
              of a log line.

        Returns:
          dfdatetime.TimeElementsInMilliseconds: date and time value.

        Raises:
          ParseError: if a valid date and time value cannot be derived from
              the time elements.
        """
        try:
            (
                day_of_month,
                month_string,
                year,
                hours,
                minutes,
                seconds,
                milliseconds,
            ) = time_elements_structure

            month = self._MONTH_DICT.get(month_string, 0)

            date_time = dfdatetime_time_elements.TimeElementsInMilliseconds(
                time_elements_tuple=(
                    year,
                    month,
                    day_of_month,
                    hours,
                    minutes,
                    seconds,
                    milliseconds,
                )
            )
            date_time.is_local_time = True

            return date_time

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
        match = self._JAVA_OPTIONS_LINES_RE.match(text_reader.lines)

        try:
            structure = self._VerifyString(text_reader.lines[match.end() :])
        except errors.ParseError:
            return False

        time_elements_structure = self._GetValueFromStructure(structure, "date_time")

        try:
            self._ParseTimeElements(time_elements_structure)
        except errors.ParseError:
            return False

        return True


text_parser.TextLogParser.RegisterPlugin(TomcatLogTextPlugin)
