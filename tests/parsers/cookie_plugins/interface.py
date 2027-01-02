#!/usr/bin/env python3
"""Tests for the browser cookie plugin interface."""

import unittest

from plaso.lib import errors
from plaso.parsers.cookie_plugins import ganalytics
from plaso.parsers.cookie_plugins import interface

from tests.parsers import test_lib


class TestCookiePlugin(interface.BaseCookiePlugin):
    """Cookie plugin that records the cookie data.

    Attributes:
      cookie_data (list[str]): cookie data passed to the plugin.
    """

    NAME = "test_cookie"
    DATA_FORMAT = "Test cookie"
    COOKIE_NAME = "test"

    def __init__(self):
        """Initializes a cookie plugin."""
        super().__init__()
        self.cookie_data = []

    def _ParseCookieData(self, parser_mediator, cookie_data=None, url=None, **kwargs):
        """Records the cookie data.

        Args:
          parser_mediator (ParserMediator): mediates interactions between parsers
              and other components, such as storage and dfVFS.
          cookie_data (Optional[str]): cookie data.
          url (Optional[str]): URL or path where the cookie was set.
        """
        self.cookie_data.append(cookie_data)


class BaseCookiePluginTest(test_lib.ParserTestCase):
    """Tests for the browser cookie plugin interface."""

    # pylint: disable=protected-access

    def testProcess(self):
        """Tests the Process function."""
        plugin = TestCookiePlugin()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        for cookie_name, cookie_data in ((None, "data"), ("test", None)):
            with self.assertRaisesRegex(ValueError, "not set"):
                plugin.Process(parser_mediator, cookie_name, cookie_data, "url")

        with self.assertRaisesRegex(errors.WrongPlugin, "does not support: other"):
            plugin.Process(parser_mediator, "other", "data", "url")

        with self.assertRaisesRegex(ValueError, "Unsupported cookie data type: int"):
            plugin.Process(parser_mediator, "test", 1, "url")

        self.assertEqual(plugin.cookie_data, [])

        plugin.Process(parser_mediator, "test", b"value\xff", "url")
        self.assertEqual(plugin.cookie_data, ["value\\xff"])

    def testParseUnsupportedValues(self):
        """Tests the value parse functions with unsupported values."""
        plugin = ganalytics.GoogleAnalyticsUtmaPlugin()

        for value in (None, "", "unsupported"):
            self.assertIsNone(plugin._ParseIntegerValue(value))
            self.assertIsNone(plugin._ParsePosixTime(value))
            self.assertIsNone(plugin._ParsePosixTimeInMilliseconds(value))
            self.assertIsNone(plugin._ParsePosixTimeIn100Nanoseconds(value))


if __name__ == "__main__":
    unittest.main()
