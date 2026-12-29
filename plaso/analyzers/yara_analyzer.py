"""Analyzer that matches Yara rules."""

import yara  # pylint: disable=import-error

from plaso.analyzers import interface
from plaso.analyzers import logger
from plaso.analyzers import manager
from plaso.containers import analyzer_result
from plaso.lib import definitions

_YaraError = getattr(yara, "Error", getattr(yara, "YaraError", Exception))
_YaraTimeoutError = getattr(
    yara, "TimeoutError", getattr(yara, "YaraTimeoutError", Exception)
)


class YaraAnalyzer(interface.BaseAnalyzer):
    """Analyzer that matches Yara rules."""

    # pylint: disable=no-member

    NAME = "yara"
    DESCRIPTION = "Matches Yara rules over input data."

    PROCESSING_STATUS_HINT = definitions.STATUS_INDICATOR_YARA_SCAN

    INCREMENTAL_ANALYZER = False

    _ATTRIBUTE_NAME = "yara_match"

    # External variables, with their default values, that rules can use.
    _EXTERNAL_VARIABLES = {"filename": ""}

    _MATCH_TIMEOUT = 60

    def __init__(self):
        """Initializes the Yara analyzer."""
        super().__init__()
        self._matches = []
        self._rules = None

    def Analyze(self, data):
        """Analyzes a block of data, attempting to match Yara rules to it.

        Args:
          data(bytes): a block of data.
        """
        if not self._rules:
            return

        # Yara requires that external variables can be encoded as UTF-8.
        filename = (self._filename or "").encode("utf-8", errors="backslashreplace")

        try:
            # Note that Yara ignores external variables the rules do not use.
            matches = self._rules.match(
                data=data,
                externals={"filename": filename.decode("utf-8")},
                timeout=self._MATCH_TIMEOUT,
            )
            existing_rules = {match.rule for match in self._matches}
            for match in matches:
                if match.rule not in existing_rules:
                    existing_rules.add(match.rule)
                    self._matches.append(match)

        except _YaraTimeoutError:
            logger.error(
                f"Could not process file within timeout: {self._MATCH_TIMEOUT:d}"
            )

        except _YaraError as exception:
            logger.error(f"Error processing file with Yara: {exception!s}.")

    @classmethod
    def CompileRules(cls, rules_string):
        """Compiles Yara rules.

        The external variables are only defined if the rules do not compile without
        them, since a rule with the same name as an external variable is an error.

        Args:
          rules_string (str): Yara rule definitions.

        Returns:
          yara.Rules: compiled Yara rules.

        Raises:
          yara.Error: if the rules cannot be compiled.
        """
        try:
            return yara.compile(source=rules_string)
        except _YaraError:
            return yara.compile(source=rules_string, externals=cls._EXTERNAL_VARIABLES)

    def GetResults(self):
        """Retrieves results of the most recent analysis.

        Returns:
          list[AnalyzerResult]: results.
        """
        result = analyzer_result.AnalyzerResult()
        result.analyzer_name = self.NAME
        result.attribute_name = self._ATTRIBUTE_NAME
        result.attribute_value = [match.rule for match in self._matches]
        return [result]

    def Reset(self):
        """Resets the internal state of the analyzer."""
        self._filename = None
        self._matches = []

    def SetRules(self, rules_string):
        """Sets the rules that the Yara analyzer will use.

        Args:
          rules_string(str): Yara rule definitions
        """
        self._rules = self.CompileRules(rules_string)


manager.AnalyzersManager.RegisterAnalyzer(YaraAnalyzer)
