#!/usr/bin/env python3
"""Tests for the Android WebView plugin."""

import unittest

from plaso.parsers.sqlite_plugins import android_webview

from tests.parsers.sqlite_plugins import test_lib


class AndroidWebView(test_lib.SQLitePluginTestCase):
    """Tests for the AndroidWebView database plugin."""

    def testProcess(self):
        """Test the Process function on a WebView SQLite file."""
        plugin = android_webview.AndroidWebViewPlugin()
        storage_writer = self._ParseDatabaseFileWithPlugin(
            ["android", "webview.db"], plugin
        )

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 8)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "cookie_name": "SC",
            "data": (
                "CC=:CCY=:LC=en-us:LIM=:TM=1362495731:TS=1362495680:TZ=:VAT=:VER="
            ),
            "data_type": "android:webview:cookie",
            "expiration_time": "2014-03-05T15:04:44.000+00:00",
            "hostname": "skype.com",
            "path": "/",
            "secure": False,
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testParseRowWithNonStringDomain(self):
        """Tests the ParseRow function with a domain that is not a string."""
        plugin = android_webview.AndroidWebViewPlugin()
        values = {
            "_id": 1,
            "domain": 5,
            "expires": 0,
            "name": "n",
            "path": "/p",
            "secure": 1,
            "value": "v",
        }

        storage_writer = self._ParseRow(plugin.ParseCookieRow, values)

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.assertEqual(event_data.hostname, "")
        self.assertEqual(event_data.url, "https:///p")


if __name__ == "__main__":
    unittest.main()
