#!/usr/bin/env python3
"""Tests for the NetworkMiner fileinfos parser."""

import unittest

from plaso.parsers import networkminer

from tests.parsers import test_lib


class NetworkMinerUnitTest(test_lib.ParserTestCase):
    """Tests for the NetworkMiner fileinfos parser."""

    def testParse(self):
        """Tests the Parse function."""
        parser = networkminer.NetworkMinerParser()
        storage_writer = self._ParseFile(["networkminer.pcap.FileInfos.csv"], parser)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 4)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "networkminer:fileinfos:file",
            "destination_ip": "192.168.151.130",
            "destination_port": "TCP 48304",
            "file_details": "travelocity.com/",
            "file_md5": "abdb151dfd5775c05b47c0f4ea1cd3d7",
            "file_size": 98500,
            "file_path": "D:\\case-export\\AssembledFiles\\index.html",
            "filename": "index.html",
            "source_ip": "111.123.124.11",
            "source_port": "TCP 80",
            "written_time": "2007-12-17T04:32:30.399052+00:00",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testParseFileSize(self):
        """Tests the _ParseFileSize function."""
        # pylint: disable=protected-access
        parser = networkminer.NetworkMinerParser()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        for file_size_string, expected_file_size in (
            ("137 B", 137),
            ("98 500 B", 98500),
            ("1 234 567 B", 1234567),
            ("98500", 98500),
            ("", None),
            (None, None),
        ):
            file_size = parser._ParseFileSize(parser_mediator, 1, file_size_string)
            self.assertEqual(file_size, expected_file_size)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        # Test with an unsupported file size.
        file_size = parser._ParseFileSize(parser_mediator, 1, "98.5 kB")
        self.assertIsNone(file_size)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 1)


if __name__ == "__main__":
    unittest.main()
