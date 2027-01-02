#!/usr/bin/env python3
"""Tests for the NetworkMiner fileinfos parser."""

import unittest

from plaso.parsers import networkminer

from tests.parsers import test_lib


class NetworkMinerUnitTest(test_lib.ParserTestCase):
    """Tests for the NetworkMiner fileinfos parser."""

    def _CreateRow(self, timestamp):
        """Creates a row of a fileinfos file.

        Args:
          timestamp (str): value of the timestamp column.

        Returns:
          dict[str, str]: fields of the row.
        """
        parser = networkminer.NetworkMinerParser()
        row = dict.fromkeys(parser.COLUMNS, "value")
        row["timestamp"] = timestamp
        return row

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
            "file_size": "98 500 B",
            "file_path": "D:\\case-export\\AssembledFiles\\index.html",
            "filename": "index.html",
            "source_ip": "111.123.124.11",
            "source_port": "TCP 80",
            "written_time": "2007-12-17T04:32:30.399052+00:00",
        }
        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testParseRowWithUnsupportedTimestamp(self):
        """Tests the ParseRow function with an unsupported timestamp."""
        parser = networkminer.NetworkMinerParser()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        parser.ParseRow(parser_mediator, 3, self._CreateRow("yesterday"))

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.assertIsNone(event_data.written_time)
        self.assertEqual(event_data.filename, "value")
        warning = storage_writer.GetAttributeContainerByIndex("extraction_warning", 0)
        self.assertEqual(
            warning.message, "unsupported timestamp value: 'yesterday' in row: 3"
        )

    def testVerifyRow(self):
        """Tests the VerifyRow function."""
        parser = networkminer.NetworkMinerParser()
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        for row, expected_result in (
            ({"timestamp": "Timestamp"}, False),
            (self._CreateRow("Timestamp"), True),
            (self._CreateRow("2007-12-17T04:32:30.399052"), True),
            (self._CreateRow("yesterday"), False),
            (self._CreateRow(None), False),
        ):
            result = parser.VerifyRow(parser_mediator, row)

            self.assertEqual(result, expected_result)


if __name__ == "__main__":
    unittest.main()
