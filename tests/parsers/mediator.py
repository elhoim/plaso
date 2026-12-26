#!/usr/bin/env python3
"""Tests for the parsers mediator."""

import os
import unittest

from dfdatetime import time_elements as dfdatetime_time_elements

from dfvfs.lib import definitions as dfvfs_definitions
from dfvfs.path import factory as path_spec_factory
from dfvfs.resolver import resolver as path_spec_resolver

from plaso.containers import event_sources
from plaso.containers import events
from plaso.containers import tasks
from plaso.engine import timeliner
from plaso.lib import definitions
from plaso.parsers import mediator
from plaso.storage.fake import writer as fake_writer
from plaso.storage.sqlite import writer as sqlite_writer

from tests import test_lib as shared_test_lib
from tests.parsers import test_lib


class ParsersMediatorTest(test_lib.ParserTestCase):
    """Tests for the parsers mediator."""

    # pylint: disable=protected-access

    def testAppendToParserChain(self):
        """Tests the AppendToParserChain function."""
        parser_mediator = mediator.ParserMediator()

        parser_mediator.AppendToParserChain("parser")
        self.assertEqual(parser_mediator.GetParserChain(), "parser")

        parser_mediator.AppendToParserChain("plugin")
        self.assertEqual(parser_mediator.GetParserChain(), "parser/plugin")

    def testClearParserChain(self):
        """Tests the ClearParserChain function."""
        parser_mediator = mediator.ParserMediator()

        parser_mediator.AppendToParserChain("parser")
        parser_mediator.AppendToParserChain("plugin")
        self.assertEqual(parser_mediator.GetParserChain(), "parser/plugin")

        parser_mediator.ClearParserChain()
        self.assertEqual(parser_mediator.GetParserChain(), "")

        parser_mediator.AppendToParserChain("other")
        self.assertEqual(parser_mediator.GetParserChain(), "other")

    def testGetCodePage(self):
        """Tests the GetCodePage function."""
        parser_mediator = mediator.ParserMediator()

        code_page = parser_mediator.GetCodePage()
        self.assertEqual(code_page, "cp1252")

        parser_mediator.SetPreferredCodepage("UTF-8")
        code_page = parser_mediator.GetCodePage()
        self.assertEqual(code_page, "utf-8")

        parser_mediator.SetPreferredCodepage(None)
        code_page = parser_mediator.GetCodePage()
        self.assertEqual(code_page, "cp1252")

    def testGetDisplayName(self):
        """Tests the GetDisplayName function."""
        parser_mediator = mediator.ParserMediator()

        storage_writer = fake_writer.FakeStorageWriter()
        parser_mediator.SetStorageWriter(storage_writer)

        with self.assertRaises(ValueError):
            parser_mediator.GetDisplayName(file_entry=None)

        test_file_path = self._GetTestFilePath(["syslog.gz"])
        self._SkipIfPathNotExists(test_file_path)

        os_path_spec = path_spec_factory.Factory.NewPathSpec(
            dfvfs_definitions.TYPE_INDICATOR_OS, location=test_file_path
        )
        file_entry = path_spec_resolver.Resolver.OpenFileEntry(os_path_spec)

        display_name = parser_mediator.GetDisplayName(file_entry=file_entry)

        self.assertEqual(display_name, f"OS:{test_file_path:s}")

        gzip_path_spec = path_spec_factory.Factory.NewPathSpec(
            dfvfs_definitions.TYPE_INDICATOR_GZIP, parent=os_path_spec
        )
        file_entry = path_spec_resolver.Resolver.OpenFileEntry(gzip_path_spec)

        display_name = parser_mediator.GetDisplayName(file_entry=file_entry)

        self.assertEqual(display_name, f"GZIP:{test_file_path:s}")

        test_file_path = self._GetTestFilePath(["vsstest.qcow2"])
        self._SkipIfPathNotExists(test_file_path)

        os_path_spec = path_spec_factory.Factory.NewPathSpec(
            dfvfs_definitions.TYPE_INDICATOR_OS, location=test_file_path
        )
        qcow_path_spec = path_spec_factory.Factory.NewPathSpec(
            dfvfs_definitions.TYPE_INDICATOR_QCOW, parent=os_path_spec
        )
        vshadow_path_spec = path_spec_factory.Factory.NewPathSpec(
            dfvfs_definitions.TYPE_INDICATOR_VSHADOW,
            location="/vss2",
            store_index=1,
            parent=qcow_path_spec,
        )
        tsk_path_spec = path_spec_factory.Factory.NewPathSpec(
            dfvfs_definitions.TYPE_INDICATOR_TSK,
            inode=35,
            location="/syslog.gz",
            parent=vshadow_path_spec,
        )

        file_entry = path_spec_resolver.Resolver.OpenFileEntry(tsk_path_spec)

        display_name = parser_mediator.GetDisplayName(file_entry=file_entry)

        self.assertEqual(display_name, "VSS2:TSK:/syslog.gz")

        # TODO: add test with relative path.

    def testGetDisplayNameForPathSpec(self):
        """Tests the GetDisplayNameForPathSpec function."""
        parser_mediator = mediator.ParserMediator()

        storage_writer = fake_writer.FakeStorageWriter()
        parser_mediator.SetStorageWriter(storage_writer)

        test_file_path = self._GetTestFilePath(["syslog.gz"])
        self._SkipIfPathNotExists(test_file_path)

        os_path_spec = path_spec_factory.Factory.NewPathSpec(
            dfvfs_definitions.TYPE_INDICATOR_OS, location=test_file_path
        )

        display_name = parser_mediator.GetDisplayNameForPathSpec(os_path_spec)
        self.assertEqual(display_name, f"OS:{test_file_path:s}")

    def testGetFileEntry(self):
        """Tests the GetFileEntry function."""
        parser_mediator = mediator.ParserMediator()

        storage_writer = fake_writer.FakeStorageWriter()
        parser_mediator.SetStorageWriter(storage_writer)

        file_entry = parser_mediator.GetFileEntry()
        self.assertIsNone(file_entry)

    def testGetFilename(self):
        """Tests the GetFilename function."""
        parser_mediator = mediator.ParserMediator()

        storage_writer = fake_writer.FakeStorageWriter()
        parser_mediator.SetStorageWriter(storage_writer)

        filename = parser_mediator.GetFilename()
        self.assertIsNone(filename)

    def testGetLanguageTag(self):
        """Tests the GetLanguageTag function."""
        parser_mediator = mediator.ParserMediator()

        language_tag = parser_mediator.GetLanguageTag()
        self.assertEqual(language_tag, "en-us")

        parser_mediator.SetPreferredLanguage("is-IS")
        language_tag = parser_mediator.GetLanguageTag()
        self.assertEqual(language_tag, "is-is")

        parser_mediator.SetPreferredLanguage(None)
        language_tag = parser_mediator.GetLanguageTag()
        self.assertEqual(language_tag, "en-us")

        with self.assertRaises(ValueError):
            parser_mediator.SetPreferredLanguage("bogus")

    def testGetParserChain(self):
        """Tests the GetParserChain function."""
        parser_mediator = mediator.ParserMediator()

        parser_chain = parser_mediator.GetParserChain()
        self.assertEqual(parser_chain, "")

        parser_mediator.AppendToParserChain("parser")
        parser_mediator.AppendToParserChain("plugin")

        parser_chain = parser_mediator.GetParserChain()
        self.assertEqual(parser_chain, "parser/plugin")

        # Test that the cached parser chain is returned on subsequent calls.
        parser_chain = parser_mediator.GetParserChain()
        self.assertEqual(parser_chain, "parser/plugin")

    def testGetRelativePathForPathSpec(self):
        """Tests the GetRelativePathForPathSpec function."""
        parser_mediator = mediator.ParserMediator()

        test_file_path = self._GetTestFilePath(["syslog.gz"])
        self._SkipIfPathNotExists(test_file_path)

        os_path_spec = path_spec_factory.Factory.NewPathSpec(
            dfvfs_definitions.TYPE_INDICATOR_OS, location=test_file_path
        )

        relative_path = parser_mediator.GetRelativePathForPathSpec(os_path_spec)
        self.assertEqual(relative_path, test_file_path)

        gzip_path_spec = path_spec_factory.Factory.NewPathSpec(
            dfvfs_definitions.TYPE_INDICATOR_GZIP, parent=os_path_spec
        )

        relative_path = parser_mediator.GetRelativePathForPathSpec(gzip_path_spec)
        self.assertEqual(relative_path, test_file_path)

        relative_path = parser_mediator.GetRelativePathForPathSpec(None)
        self.assertIsNone(relative_path)

    def testPopFromParserChain(self):
        """Tests the PopFromParserChain function."""
        parser_mediator = mediator.ParserMediator()

        parser_mediator.AppendToParserChain("parser")
        parser_mediator.AppendToParserChain("plugin")
        self.assertEqual(parser_mediator.GetParserChain(), "parser/plugin")

        parser_mediator.PopFromParserChain()
        self.assertEqual(parser_mediator.GetParserChain(), "parser")

        parser_mediator.PopFromParserChain()
        self.assertEqual(parser_mediator.GetParserChain(), "")

        with self.assertRaises(IndexError):
            parser_mediator.PopFromParserChain()

    def testProduceEventData(self):
        """Tests the ProduceEventData method."""
        parser_mediator = mediator.ParserMediator()

        storage_writer = fake_writer.FakeStorageWriter()
        parser_mediator.SetStorageWriter(storage_writer)

        storage_writer.Open()

        event_data_stream = events.EventDataStream()
        parser_mediator.ProduceEventDataStream(event_data_stream)

        event_data = events.EventData()
        event_data._parser_chain = "test_parser"
        event_data.data_type = "test"

        parser_mediator.ProduceEventData(event_data)

        number_of_event_data = storage_writer.GetNumberOfAttributeContainers(
            "event_data"
        )
        self.assertEqual(number_of_event_data, 1)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "extraction_warning"
        )
        self.assertEqual(number_of_warnings, 0)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "recovery_warning"
        )
        self.assertEqual(number_of_warnings, 0)

    # TODO: add tests for ProduceEventDataStream.

    def testProduceEventSource(self):
        """Tests the ProduceEventSource method."""
        parser_mediator = mediator.ParserMediator()

        test_file_path = self._GetTestFilePath(["syslog.gz"])
        self._SkipIfPathNotExists(test_file_path)

        os_path_spec = path_spec_factory.Factory.NewPathSpec(
            dfvfs_definitions.TYPE_INDICATOR_OS, location=test_file_path
        )
        event_source = event_sources.EventSource(path_spec=os_path_spec)

        with self.assertRaises(RuntimeError):
            parser_mediator.ProduceEventSource(event_source)

        storage_writer = fake_writer.FakeStorageWriter()
        parser_mediator.SetStorageWriter(storage_writer)

        storage_writer.Open()

        try:
            parser_mediator.ProduceEventSource(event_source)

            number_of_event_sources = storage_writer.GetNumberOfAttributeContainers(
                "event_source"
            )
            self.assertEqual(number_of_event_sources, 1)
            self.assertEqual(parser_mediator.number_of_produced_event_sources, 1)

            stored_event_source = storage_writer.GetAttributeContainerByIndex(
                "event_source", 0
            )
            self.assertEqual(stored_event_source.path_spec, os_path_spec)

        finally:
            storage_writer.Close()

    def testProduceWarning(self):
        """Tests the ProduceWarning method."""
        parser_mediator = mediator.ParserMediator()

        storage_writer = fake_writer.FakeStorageWriter()
        parser_mediator.SetStorageWriter(storage_writer)

        storage_writer.Open()

        try:
            parser_mediator.ProduceWarning("test")

            number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
                "extraction_warning"
            )
            self.assertEqual(number_of_warnings, 1)

            number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
                "recovery_warning"
            )
            self.assertEqual(number_of_warnings, 0)

        finally:
            storage_writer.Close()

        storage_writer = fake_writer.FakeStorageWriter()
        parser_mediator.SetStorageWriter(storage_writer)

        storage_writer.Open()

        try:
            parser_mediator.ProduceWarning("test", recovered=True)

            number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
                "extraction_warning"
            )
            self.assertEqual(number_of_warnings, 0)

            number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
                "recovery_warning"
            )
            self.assertEqual(number_of_warnings, 1)

        finally:
            storage_writer.Close()

    def testResetFileEntry(self):
        """Tests the ResetFileEntry function."""
        parser_mediator = mediator.ParserMediator()

        storage_writer = fake_writer.FakeStorageWriter()
        parser_mediator.SetStorageWriter(storage_writer)

        parser_mediator.ResetFileEntry()

    def testSelectItemRange(self):
        """Tests the SelectItemRange function."""
        path_spec = path_spec_factory.Factory.NewPathSpec(
            dfvfs_definitions.TYPE_INDICATOR_FAKE, location="/Security.evtx"
        )
        event_data_stream = events.EventDataStream()
        event_data_stream.path_spec = path_spec

        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)
        parser_mediator.AppendToParserChain("winevtx")
        parser_mediator.ProduceEventDataStream(event_data_stream)

        # By default files are not split.
        self.assertEqual(parser_mediator.SelectItemRange(20000), (0, 20000))

        parser_mediator.SetSplitFiles(True)
        self.assertEqual(parser_mediator.SelectItemRange(9999), (0, 9999))

        number_of_item_ranges = storage_writer.GetNumberOfAttributeContainers(
            "file_item_range"
        )
        self.assertEqual(number_of_item_ranges, 0)

        # Test with a file that is split.
        self.assertEqual(parser_mediator.SelectItemRange(20000), (0, 0))

        item_ranges = list(storage_writer.GetAttributeContainers("file_item_range"))
        self.assertEqual(len(item_ranges), 1)
        self.assertEqual(item_ranges[0].first_item, 0)
        self.assertEqual(item_ranges[0].end_item, 20000)
        self.assertEqual(item_ranges[0].parser_name, "winevtx")
        self.assertEqual(
            item_ranges[0].GetEventDataStreamIdentifier().CopyToString(),
            event_data_stream.GetIdentifier().CopyToString(),
        )

        # Test with a range of items of a file that is split.
        parser_mediator.SetItemRange(
            tasks.FileItemRange(first_item=15000, end_item=20000)
        )
        self.assertEqual(parser_mediator.SelectItemRange(20000), (15000, 20000))

        # Test with a file that has fewer items than when it was split.
        self.assertEqual(parser_mediator.SelectItemRange(17000), (15000, 17000))

        # Test with a data stream other than the default data stream.
        parser_mediator.SetItemRange(None)
        event_data_stream = events.EventDataStream()
        event_data_stream.path_spec = path_spec_factory.Factory.NewPathSpec(
            dfvfs_definitions.TYPE_INDICATOR_NTFS,
            data_stream="stream",
            location="\\Security.evtx",
            parent=path_spec,
        )
        parser_mediator.ProduceEventDataStream(event_data_stream)
        self.assertEqual(parser_mediator.SelectItemRange(20000), (0, 20000))

    def testSetFileEntry(self):
        """Tests the SetFileEntry function."""
        parser_mediator = mediator.ParserMediator()

        storage_writer = fake_writer.FakeStorageWriter()
        parser_mediator.SetStorageWriter(storage_writer)

        parser_mediator.SetFileEntry(None)

    def testSetStorageWriter(self):
        """Tests the SetStorageWriter function."""
        parser_mediator = mediator.ParserMediator()

        storage_writer = fake_writer.FakeStorageWriter()
        parser_mediator.SetStorageWriter(storage_writer)

        parser_mediator.SetStorageWriter(None)

    def testSignalAbort(self):
        """Tests the SignalAbort function."""
        parser_mediator = mediator.ParserMediator()

        storage_writer = fake_writer.FakeStorageWriter()
        parser_mediator.SetStorageWriter(storage_writer)

        parser_mediator.SignalAbort()

    def testTimelineDateLessEventData(self):
        """Tests the TimelineDateLessEventData function."""
        parser_mediator = mediator.ParserMediator()

        storage_writer = fake_writer.FakeStorageWriter()
        storage_writer.Open()
        parser_mediator.SetStorageWriter(storage_writer)
        parser_mediator.SetEventDataTimeliner(
            timeliner.EventDataTimeliner(data_location=shared_test_lib.TEST_DATA_PATH)
        )
        path_spec = path_spec_factory.Factory.NewPathSpec(
            dfvfs_definitions.TYPE_INDICATOR_FAKE, location="/test.log"
        )
        event_data_stream = events.EventDataStream()
        event_data_stream.path_spec = path_spec
        parser_mediator.ProduceEventDataStream(event_data_stream)

        for is_delta, year in ((False, 2010), (True, 0)):
            event_data = events.EventData(data_type="test:fs:stat")
            event_data.access_time = dfdatetime_time_elements.TimeElements(
                is_delta=is_delta, time_elements_tuple=(year, 8, 12, 20, 6, 31)
            )
            parser_mediator.ProduceEventData(event_data)

        # The event of the event data without a year is not generated until the
        # date-less log helper is available.
        number_of_events = storage_writer.GetNumberOfAttributeContainers("event")
        self.assertEqual(number_of_events, 1)

        date_less_log_helper = events.DateLessLogHelper()
        date_less_log_helper.earliest_date = (2012, 3, 30)
        date_less_log_helper.last_relative_date = (0, 0, 0)
        parser_mediator.AddDateLessLogHelper(date_less_log_helper)

        parser_mediator.TimelineDateLessEventData()

        test_events = list(storage_writer.GetAttributeContainers("event"))
        self.assertEqual(len(test_events), 2)
        self.assertEqual(test_events[0].date_time.year, 2010)
        self.assertEqual(test_events[1].date_time.year, 2012)

        # Test that events are not generated again.
        parser_mediator.TimelineDateLessEventData()

        number_of_events = storage_writer.GetNumberOfAttributeContainers("event")
        self.assertEqual(number_of_events, 2)

        number_of_warnings = storage_writer.GetNumberOfAttributeContainers(
            "timelining_warning"
        )
        self.assertEqual(number_of_warnings, 0)

    def testTimelineDateLessEventDataWithReadError(self):
        """Tests the TimelineDateLessEventData function with a read error."""
        parser_mediator = mediator.ParserMediator()
        parser_mediator.SetEventDataTimeliner(
            timeliner.EventDataTimeliner(data_location=shared_test_lib.TEST_DATA_PATH)
        )
        storage_writer = sqlite_writer.SQLiteStorageWriter(
            storage_type=definitions.STORAGE_TYPE_TASK
        )
        with shared_test_lib.TempDirectory() as temp_directory:
            storage_writer.Open(path=os.path.join(temp_directory, "task.plaso"))
            try:
                parser_mediator.SetStorageWriter(storage_writer)

                for location in ("/test1.log", "/test2.log"):
                    event_data_stream = events.EventDataStream()
                    event_data_stream.path_spec = path_spec_factory.Factory.NewPathSpec(
                        dfvfs_definitions.TYPE_INDICATOR_FAKE, location=location
                    )
                    parser_mediator.ProduceEventDataStream(event_data_stream)

                    for seconds in (1, 2, 3):
                        event_data = events.EventData(data_type="test:fs:stat")
                        event_data.access_time = dfdatetime_time_elements.TimeElements(
                            is_delta=True, time_elements_tuple=(0, 8, 12, 0, 0, seconds)
                        )
                        parser_mediator.ProduceEventData(event_data)

                    date_less_log_helper = events.DateLessLogHelper()
                    date_less_log_helper.earliest_date = (2012, 3, 30)
                    date_less_log_helper.last_relative_date = (0, 0, 0)
                    parser_mediator.AddDateLessLogHelper(date_less_log_helper)

                # Corrupt the first event data of the second file and the last.
                storage_writer._store._CommitWriteCache("event_data")
                storage_writer._store._cursor.execute(
                    "UPDATE event_data SET _data = 'corrupt' "
                    "WHERE _identifier IN (4, 6)"
                )
                parser_mediator.TimelineDateLessEventData()

                event_data_identifiers = [
                    event.GetEventDataIdentifier().sequence_number
                    for event in storage_writer.GetAttributeContainers("event")
                ]
                extraction_warnings = list(
                    storage_writer.GetAttributeContainers("extraction_warning")
                )
            finally:
                storage_writer.Close()

        # The events of the other event data are kept.
        self.assertEqual(event_data_identifiers, [1, 2, 3, 5])

        self.assertEqual(len(extraction_warnings), 2)
        for warning in extraction_warnings:
            self.assertTrue(
                warning.message.startswith("unable to read event data to timeline")
            )
            self.assertEqual(warning.path_spec.location, "/test2.log")


if __name__ == "__main__":
    unittest.main()
