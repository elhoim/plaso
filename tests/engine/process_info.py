#!/usr/bin/env python3
"""Tests the process information."""

import os
import unittest

from plaso.engine import process_info


class _TestMemoryInfo:
    """Memory information that only provides the resident set size."""

    rss = 1024


class _TestProcess:
    """Process that only provides the resident set size."""

    def memory_info(self):  # pylint: disable=invalid-name
        """Retrieves the memory information.

        Returns:
          _TestMemoryInfo: memory information.
        """
        return _TestMemoryInfo()


class ProcessInfoTest(unittest.TestCase):
    """Tests the process information."""

    # pylint: disable=protected-access

    def testInitialization(self):
        """Tests the __init__ function."""
        pid = os.getpid()
        process_information = process_info.ProcessInfo(pid)
        self.assertIsNotNone(process_information)

        with self.assertRaises(OSError):
            process_info.ProcessInfo(-1)

    def testGetUsedMemory(self):
        """Tests the GetUsedMemory function."""
        pid = os.getpid()
        process_information = process_info.ProcessInfo(pid)

        used_memory = process_information.GetUsedMemory()
        self.assertIsNotNone(used_memory)

    def testGetUsedMemoryWithoutDataAndSharedMemory(self):
        """Tests GetUsedMemory on a platform without data and shared memory."""
        process_information = process_info.ProcessInfo(os.getpid())
        process_information._process = _TestProcess()

        self.assertEqual(process_information.GetUsedMemory(), 1024)


if __name__ == "__main__":
    unittest.main()
