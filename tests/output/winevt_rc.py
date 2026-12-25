#!/usr/bin/env python3
"""Tests for the Windows Event Log resources database reader."""

import unittest

from plaso.output import winevt_rc

from tests import test_lib as shared_test_lib


class WinevtResourcesHelperTest(shared_test_lib.BaseTestCase):
    """Tests for the Windows EventLog resources helper."""

    # pylint: disable=protected-access

    def testGetMessageStringsOfMessageTable(self):
        """Tests the _GetMessageStringsOfMessageTable function."""
        database_path = self._GetTestFilePath(["winevt-rc.db"])
        self._SkipIfPathNotExists(database_path)

        test_helper = winevt_rc.WinevtResourcesHelper(
            None, shared_test_lib.TEST_DATA_PATH, 0x00000409
        )
        database_reader = test_helper._GetWinevtRcDatabaseReader()

        expected_message_string = database_reader.GetAttributeContainerByIndex(
            "winevtrc_message_string", 1000
        )
        message_table_identifier = (
            expected_message_string.GetMessageTableIdentifier().CopyToString()
        )

        # Test that the result is the same with a query and with the indexes.
        for number_of_queries in (0, test_helper._MAXIMUM_MESSAGE_STRING_QUERIES):
            test_helper._number_of_message_string_queries["winevtrc_message_string"] = (
                number_of_queries
            )

            message_strings = test_helper._GetMessageStringsOfMessageTable(
                database_reader,
                "winevtrc_message_string",
                message_table_identifier,
                expected_message_string.message_identifier,
            )
            self.assertEqual(
                [message_string.text for message_string in message_strings],
                [expected_message_string.text],
            )

            message_strings = test_helper._GetMessageStringsOfMessageTable(
                database_reader, "winevtrc_message_string", "bogus", 1
            )
            self.assertEqual(message_strings, [])

        # Test that the indexes are kept per attribute container type.
        self.assertEqual(
            list(test_helper._message_string_indexes), ["winevtrc_message_string"]
        )

    def testGetWinevtRcDatabaseMessageString(self):
        """Tests the _GetWinevtRcDatabaseMessageString function."""
        database_path = self._GetTestFilePath(["winevt-rc.db"])
        self._SkipIfPathNotExists(database_path)

        test_helper = winevt_rc.WinevtResourcesHelper(
            None, shared_test_lib.TEST_DATA_PATH, 0x00000409
        )
        message_string = test_helper._GetWinevtRcDatabaseMessageString(
            "{15a7a4f8-0072-4eab-abad-f98a4d666aed}",
            "Microsoft-Windows-Dhcp-Client",
            0xB00003ED,
            None,
        )
        expected_message_string = (
            "Your computer has detected that the IP address {0:s} for the Network "
            "Card with network address {2:s} is already in use on the network. "
            "Your computer will automatically attempt to obtain a different "
            "address."
        )
        self.assertEqual(message_string, expected_message_string)

    def testGetWinevtRcDatabaseParameterMessageString(self):
        """Tests the _GetWinevtRcDatabaseParameterMessageString function."""
        database_path = self._GetTestFilePath(["winevt-rc.db"])
        self._SkipIfPathNotExists(database_path)

        test_helper = winevt_rc.WinevtResourcesHelper(
            None, shared_test_lib.TEST_DATA_PATH, 0x00000409
        )
        message_string = test_helper._GetWinevtRcDatabaseParameterMessageString(
            "{15a7a4f8-0072-4eab-abad-f98a4d666aed}",
            "Microsoft-Windows-Dhcp-Client",
            0x00001712,
        )
        self.assertEqual(message_string, "No network adapters are available.")

    def testGetMessageString(self):
        """Tests the GetMessageString function."""
        database_path = self._GetTestFilePath(["winevt-rc.db"])
        self._SkipIfPathNotExists(database_path)

        test_helper = winevt_rc.WinevtResourcesHelper(
            None, shared_test_lib.TEST_DATA_PATH, 0x00000409
        )
        message_string = test_helper.GetMessageString(
            "{15a7a4f8-0072-4eab-abad-f98a4d666aed}",
            "Microsoft-Windows-Dhcp-Client",
            0xB00003ED,
            None,
        )
        self.assertIsNotNone(message_string)
        self.assertEqual(len(test_helper._missing_message_strings_cache), 0)

        # Test that a lookup without a message string is cached.
        for _ in range(2):
            message_string = test_helper.GetMessageString(
                "{15a7a4f8-0072-4eab-abad-f98a4d666aed}",
                "Microsoft-Windows-Dhcp-Client",
                0xFFFFFFFF,
                None,
            )
            self.assertIsNone(message_string)

        self.assertEqual(len(test_helper._missing_message_strings_cache), 1)

    def testGetParameterString(self):
        """Tests the GetParameterString function."""
        database_path = self._GetTestFilePath(["winevt-rc.db"])
        self._SkipIfPathNotExists(database_path)

        test_helper = winevt_rc.WinevtResourcesHelper(
            None, shared_test_lib.TEST_DATA_PATH, 0x00000409
        )
        message_string = test_helper.GetParameterString(
            "{15a7a4f8-0072-4eab-abad-f98a4d666aed}",
            "Microsoft-Windows-Dhcp-Client",
            0x00001712,
        )
        self.assertEqual(message_string, "No network adapters are available.")
        self.assertEqual(len(test_helper._missing_message_strings_cache), 0)

        # Test that a lookup without a parameter string is cached.
        for _ in range(2):
            message_string = test_helper.GetParameterString(
                "{15a7a4f8-0072-4eab-abad-f98a4d666aed}",
                "Microsoft-Windows-Dhcp-Client",
                0xFFFFFFFF,
            )
            self.assertIsNone(message_string)

        self.assertEqual(len(test_helper._missing_message_strings_cache), 1)

        # Test that a missing parameter string does not affect a message string
        # lookup with the same identifier.
        test_helper.GetMessageString(
            "{15a7a4f8-0072-4eab-abad-f98a4d666aed}",
            "Microsoft-Windows-Dhcp-Client",
            0xFFFFFFFF,
            None,
        )
        self.assertEqual(len(test_helper._missing_message_strings_cache), 2)


if __name__ == "__main__":
    unittest.main()
