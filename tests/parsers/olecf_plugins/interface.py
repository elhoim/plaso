#!/usr/bin/env python3
"""Tests for the OLE compound file plugin interface."""

import unittest

from plaso.parsers.olecf_plugins import default

from tests.parsers.olecf_plugins import test_lib


class OLECFPluginTest(test_lib.OLECFPluginTestCase):
    """Tests for the OLE compound file plugin interface."""

    # pylint: disable=protected-access

    def testGetTimes(self):
        """Tests the _GetCreationTime and _GetModificationTime functions."""
        plugin = default.DefaultOLECFPlugin()
        olecf_item = self._CreateFakeItem(
            creation_time=0x01D0000000000000, modification_time=0x01D1000000000000
        )

        date_time = plugin._GetCreationTime(olecf_item)
        self.assertEqual(date_time.timestamp, 0x01D0000000000000)

        date_time = plugin._GetModificationTime(olecf_item)
        self.assertEqual(date_time.timestamp, 0x01D1000000000000)

        for unset_time in (0, 0xFFFFFFFFFFFFFFFF):
            olecf_item = self._CreateFakeItem(
                creation_time=unset_time, modification_time=unset_time
            )
            self.assertIsNone(plugin._GetCreationTime(olecf_item))
            self.assertIsNone(plugin._GetModificationTime(olecf_item))

        self.assertIsNone(plugin._GetCreationTime(None))
        self.assertIsNone(plugin._GetModificationTime(None))

    def testGetTimesWithReadError(self):
        """Tests the time functions with an item that cannot be read."""

        def _RaiseOSError():
            """Raises OSError."""
            raise OSError("read failed")

        plugin = default.DefaultOLECFPlugin()
        olecf_item = self._CreateFakeItem()
        olecf_item.get_creation_time_as_integer = _RaiseOSError
        olecf_item.get_modification_time_as_integer = _RaiseOSError

        with self.assertLogs("parsers", level="WARNING") as log_context:
            self.assertIsNone(plugin._GetCreationTime(olecf_item))
            self.assertIsNone(plugin._GetModificationTime(olecf_item))

        self.assertEqual(len(log_context.output), 2)
        self.assertIn("creation time with error: read failed", log_context.output[0])
        self.assertIn(
            "modification time with error: read failed", log_context.output[1]
        )


if __name__ == "__main__":
    unittest.main()
