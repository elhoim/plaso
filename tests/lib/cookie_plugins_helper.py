#!/usr/bin/env python3
"""Tests for the cookie plugins helper mix-in."""

import unittest

# The parsers are imported first to prevent a circular import.
from plaso import parsers  # pylint: disable=unused-import
from plaso.lib import cookie_plugins_helper

from tests import test_lib as shared_test_lib


class _TestParserMediator:
    """Parser mediator that records extraction warnings.

    Attributes:
      abort (bool): True if parsing should be aborted.
      warnings (list[str]): extraction warnings.
    """

    def __init__(self):
        """Initializes a parser mediator."""
        super().__init__()
        self.abort = False
        self.warnings = []

    def ProduceWarning(self, message):
        """Records an extraction warning.

        Args:
          message (str): message.
        """
        self.warnings.append(message)


class _TestCookiePlugin:
    """Cookie plugin that records the cookies it processes."""

    COOKIE_NAME = "name"
    NAME = "test_cookie"

    def __init__(self, error=None):
        """Initializes a cookie plugin.

        Args:
          error (Optional[Exception]): exception raised when processing.
        """
        super().__init__()
        self._error = error
        self.cookies = []

    def UpdateChainAndProcess(self, unused_parser_mediator, **kwargs):
        """Records the cookie or raises the configured error.

        Args:
          kwargs (dict[str, object]): cookie values.

        Raises:
          Exception: the configured error, if set.
        """
        if self._error:
            raise self._error

        self.cookies.append(kwargs)


class CookiePluginsHelperTest(shared_test_lib.BaseTestCase):
    """Tests for the cookie plugins helper mix-in."""

    # pylint: disable=protected-access

    def testParseCookie(self):
        """Tests the _ParseCookie function."""
        failing_plugin = _TestCookiePlugin(error=ValueError("bad cookie"))
        test_plugin = _TestCookiePlugin()

        test_helper = cookie_plugins_helper.CookiePluginsHelper()
        test_helper._cookie_plugins = [failing_plugin, test_plugin]

        parser_mediator = _TestParserMediator()
        test_helper._ParseCookie(parser_mediator, "name", b"data", "url")

        self.assertEqual(
            parser_mediator.warnings,
            ["plugin: test_cookie unable to parse cookie with error: bad cookie"],
        )
        self.assertEqual(
            test_plugin.cookies,
            [{"cookie_data": b"data", "cookie_name": "name", "url": "url"}],
        )

    def testParseCookieWithAbort(self):
        """Tests that _ParseCookie stops when the parser is aborted."""
        test_plugin = _TestCookiePlugin()

        test_helper = cookie_plugins_helper.CookiePluginsHelper()
        test_helper._cookie_plugins = [test_plugin]

        parser_mediator = _TestParserMediator()
        parser_mediator.abort = True
        test_helper._ParseCookie(parser_mediator, "name", b"data", "url")

        self.assertEqual(test_plugin.cookies, [])


if __name__ == "__main__":
    unittest.main()
