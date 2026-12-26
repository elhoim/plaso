#!/usr/bin/env python3
"""Tests for the Windows XML EventLog (EVTX) parser."""

import struct
import unittest
import zlib

from plaso.containers import tasks
from plaso.parsers import winevtx

from tests.parsers import test_lib


class WinEvtxParserTest(test_lib.ParserTestCase):
    """Tests for the Windows XML EventLog (EVTX) parser."""

    def testParse(self):
        """Tests the Parse function."""
        parser = winevtx.WinEvtxParser()
        storage_writer = self._ParseFile(["evtx", "System.evtx"], parser)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 5009)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_xml_string = (
            '<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/'
            'event">\n'
            "  <System>\n"
            '    <Provider Name="Service Control Manager" '
            'Guid="{555908d1-a6d7-4695-8e1e-26931d2012f4}" '
            'EventSourceName="Service Control Manager"/>\n'
            '    <EventID Qualifiers="16384">7036</EventID>\n'
            "    <Version>0</Version>\n"
            "    <Level>4</Level>\n"
            "    <Task>0</Task>\n"
            "    <Opcode>0</Opcode>\n"
            "    <Keywords>0x8080000000000000</Keywords>\n"
            '    <TimeCreated SystemTime="2010-11-21T03:55:59.626427100Z"/>\n'
            "    <EventRecordID>1</EventRecordID>\n"
            "    <Correlation/>\n"
            '    <Execution ProcessID="492" ThreadID="1188"/>\n'
            "    <Channel>System</Channel>\n"
            "    <Computer>37L4247F27-26</Computer>\n"
            "    <Security/>\n"
            "  </System>\n"
            "  <EventData>\n"
            '    <Data Name="param1">Windows Event Log</Data>\n'
            '    <Data Name="param2">stopped</Data>\n'
            "    <Binary>6500760065006E0074006C006F0067002F0031000000</Binary>\n"
            "  </EventData>\n"
            "</Event>\n"
        )

        expected_event_values = {
            "creation_time": "2010-11-21T03:55:59.6264271+00:00",
            "data_type": "windows:evtx:record",
            "event_identifier": 7036,
            "event_level": 4,
            "event_version": 0,
            "hostname": "37L4247F27-26",
            "message_identifier": 1073748860,
            "provider_identifier": "{555908d1-a6d7-4695-8e1e-26931d2012f4}",
            "record_number": 1,
            "source_name": "Service Control Manager",
            "strings": [
                "Windows Event Log",
                "stopped",
                "6500760065006E0074006C006F0067002F0031000000",
            ],
            "written_time": "2010-11-21T03:55:59.6264271+00:00",
            "xml_string": expected_xml_string,
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 0)
        self.CheckEventData(event_data, expected_event_values)

    def testParseTruncated(self):
        """Tests the Parse function on a truncated file."""
        parser = winevtx.WinEvtxParser()
        # Be aware of System2.evtx file, it was manually shortened so it probably
        # contains invalid log at the end.
        storage_writer = self._ParseFile(["evtx", "System2.evtx"], parser)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 194)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        expected_event_values = {
            "data_type": "windows:evtx:record",
            "creation_time": "2015-08-09T09:15:48.4341250+00:00",
            "event_identifier": 4624,
            "message_identifier": 4624,
            "record_number": 179,
            "written_time": "2015-08-09T09:15:48.4341250+00:00",
        }

        event_data = storage_writer.GetAttributeContainerByIndex("event_data", 178)
        self.CheckEventData(event_data, expected_event_values)

    def testParseWithItemRange(self):
        """Tests the Parse function with ranges of event records."""
        test_file_path = self._GetTestFilePath(["evtx", "System.evtx"])
        self._SkipIfPathNotExists(test_file_path)

        with open(test_file_path, "rb") as file_object:
            data = bytearray(file_object.read())

        # Reduce the number of chunks in the file header, so that the event records
        # of the other chunks are recovered.
        struct.pack_into("<H", data, 42, 20)
        struct.pack_into("<I", data, 124, zlib.crc32(data[:120]))

        file_object = self._CreateFileObject("System.evtx", bytes(data))
        parser = winevtx.WinEvtxParser()

        results = []
        for item_ranges in (
            [None],
            [
                tasks.FileItemRange(first_item=first_item, end_item=first_item + 701)
                for first_item in range(0, 5009, 701)
            ],
        ):
            event_values = []
            for item_range in item_ranges:
                storage_writer = self._CreateStorageWriter()
                parser_mediator = self._CreateParserMediator(storage_writer)
                parser_mediator.SetItemRange(item_range)
                parser.Parse(parser_mediator, file_object)

                event_values.extend(
                    (
                        event_data.offset,
                        event_data.record_number,
                        getattr(event_data, "_recovered"),
                    )
                    for event_data in storage_writer.GetAttributeContainers(
                        "event_data"
                    )
                )
            results.append(event_values)

        number_of_recovered_records = sum(
            is_recovered for _, _, is_recovered in results[0]
        )
        self.assertGreater(len(results[0]), number_of_recovered_records)
        self.assertGreater(number_of_recovered_records, 701)
        self.assertEqual(results[1], results[0])


if __name__ == "__main__":
    unittest.main()
