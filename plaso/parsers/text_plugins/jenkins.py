"""Text parser plugin for Jenkins log files.

Jenkins log entries are written by SupportLogFormatter, for example:

2026-12-24 22:08:26.856+0000 [id=33]\tINFO\tjenkins.model.Jenkins#<init>: Starting

Where a message can consist of multiple lines and can be followed by a Java stack
trace.

Also see:
  https://www.jenkins.io/doc/book/system-administration/viewing-logs/
  https://github.com/jenkinsci/lib-support-log-formatter
"""

import pyparsing

from dfdatetime import time_elements as dfdatetime_time_elements

from plaso.containers import events
from plaso.lib import errors
from plaso.parsers import text_parser
from plaso.parsers.text_plugins import interface


class JenkinsLogEventData(events.EventData):
    """Jenkins log event data.

    Attributes:
      level (str): log level, such as "INFO" or "SEVERE".
      message_body (str): message body, including the stack trace if present.
      recorded_time (dfdatetime.DateTimeValues): date and time the log entry
          was recorded.
      source (str): abbreviated name of the class and the name of the method that
          produced the message, such as "hudson.WebAppMain#contextInitialized", or
          the name of the logger.
      thread_identifier (int): identifier of the Java thread that produced
          the message.
    """

    DATA_TYPE = "jenkins:log:entry"

    def __init__(self):
        """Initializes event data."""
        super().__init__(data_type=self.DATA_TYPE)
        self.level = None
        self.message_body = None
        self.recorded_time = None
        self.source = None
        self.thread_identifier = None


class JenkinsLogTextPlugin(interface.TextPlugin):
    """Text parser plugin for Jenkins log files."""

    NAME = "jenkins"
    DATA_FORMAT = "Jenkins log (jenkins.log) file"

    ENCODING = "utf-8"

    _TWO_DIGITS = pyparsing.Word(pyparsing.nums, exact=2).set_parse_action(
        lambda tokens: int(tokens[0], 10)
    )

    _THREE_DIGITS = pyparsing.Word(pyparsing.nums, exact=3).set_parse_action(
        lambda tokens: int(tokens[0], 10)
    )

    _FOUR_DIGITS = pyparsing.Word(pyparsing.nums, exact=4).set_parse_action(
        lambda tokens: int(tokens[0], 10)
    )

    # Date and time values are formatted as: 2026-12-24 22:08:26.856+0000
    _DATE_TIME = pyparsing.Group(
        _FOUR_DIGITS
        + pyparsing.Suppress("-")
        + _TWO_DIGITS
        + pyparsing.Suppress("-")
        + _TWO_DIGITS
        + _TWO_DIGITS
        + pyparsing.Suppress(":")
        + _TWO_DIGITS
        + pyparsing.Suppress(":")
        + _TWO_DIGITS
        + pyparsing.Suppress(".")
        + _THREE_DIGITS
        + pyparsing.Word("+-", exact=1)
        + _TWO_DIGITS
        + _TWO_DIGITS
    ).set_results_name("date_time")

    # If the output of Jenkins is redirected to the log file every start of Jenkins
    # writes the location of the WAR file and web root before the first log entry,
    # see Main.java in https://github.com/jenkinsci/extras-executable-war
    _START_LINE = pyparsing.Regex(r"(?:Running from|webroot): [^\n]*\n")

    # A message continues until the start of the next log entry. Note that
    # the leading white space must be preserved, otherwise the end-of-line of an
    # empty message is skipped and the next log entry considered the message.
    _MESSAGE_BODY = pyparsing.Regex(
        r"[^\n]*(?:\n(?!\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}[+-]\d{4} \[id=|"
        r"Running from: |webroot: )[^\n]*)*\n?"
    ).leave_whitespace()

    _LOG_LINE = (
        _DATE_TIME
        + pyparsing.Suppress("[id=")
        + pyparsing.Word(pyparsing.nums).set_results_name("thread_identifier")
        + pyparsing.Suppress("]\t")
        + pyparsing.Regex(r"[^\t\n]+").set_results_name("level")
        + pyparsing.Suppress("\t").leave_whitespace()
        + pyparsing.Regex(r"[^:\n]+").set_results_name("source")
        + pyparsing.Optional(pyparsing.Suppress(":").leave_whitespace())
        + _MESSAGE_BODY.set_results_name("message_body")
    )

    _LINE_STRUCTURES = [("log_line", _LOG_LINE), ("start_line", _START_LINE)]

    # Preserve tabs since pyparsing replaces them with spaces by default.
    VERIFICATION_GRAMMAR = (
        pyparsing.ZeroOrMore(_START_LINE) + _LOG_LINE
    ).parse_with_tabs()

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
        if key == "start_line":
            return

        time_elements_structure = self._GetValueFromStructure(structure, "date_time")

        event_data = JenkinsLogEventData()
        event_data.level = self._GetValueFromStructure(structure, "level")
        event_data.message_body = self._GetStringValueFromStructure(
            structure, "message_body"
        )
        event_data.recorded_time = self._ParseTimeElements(time_elements_structure)
        event_data.source = self._GetValueFromStructure(structure, "source")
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
            (
                year,
                month,
                day_of_month,
                hours,
                minutes,
                seconds,
                milliseconds,
                time_zone_sign,
                time_zone_hours,
                time_zone_minutes,
            ) = time_elements_structure

            time_zone_offset = (time_zone_hours * 60) + time_zone_minutes
            if time_zone_sign == "-":
                time_zone_offset *= -1

            return dfdatetime_time_elements.TimeElementsInMilliseconds(
                time_elements_tuple=(
                    year,
                    month,
                    day_of_month,
                    hours,
                    minutes,
                    seconds,
                    milliseconds,
                ),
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


text_parser.TextLogParser.RegisterPlugin(JenkinsLogTextPlugin)
