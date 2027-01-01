#!/usr/bin/env python3
"""Tests for the selection of events that can match event filters."""

import os
import unittest

from plaso.containers import events
from plaso.filters import event_filter
from plaso.lib import definitions
from plaso.multi_process import event_selector
from plaso.storage import factory as storage_factory
from plaso.storage import time_range
from plaso.storage.fake import writer as fake_writer
from plaso.storage.sqlite import reader as sqlite_reader

from tests import test_lib as shared_test_lib


class TestEventSelector(event_selector.EventSelector):
    """Event selector with small work items for testing."""

    _EVENT_DATA_PER_WORK_ITEM = 7


class TestExitEventSelector(TestEventSelector):
    """Event selector of which the worker processes exit for testing."""

    @classmethod
    def _SelectEventData(cls, first_index, number_of_indexes):
        """Exits the worker process.

        Args:
          first_index (int): index of the first event data to check.
          number_of_indexes (int): number of event data indexes to check.
        """
        os._exit(1)  # pylint: disable=protected-access


class TestInitializeErrorEventSelector(TestEventSelector):
    """Event selector of which the worker processes fail to initialize for testing."""

    @classmethod
    def _InitializeWorker(cls, path, event_filters):
        """Raises an error in the worker process.

        Args:
          path (str): path of the storage file.
          event_filters (list[EventObjectFilter|Filter]): event filters.

        Raises:
          OSError: always.
        """
        raise OSError("Unable to open storage file.")


class EventSelectorTest(shared_test_lib.BaseTestCase):
    """Tests for the event selector."""

    # pylint: disable=protected-access

    def _CreateStorageFile(self, path):
        """Creates a storage file for testing.

        Args:
          path (str): path of the storage file.
        """
        storage_file = storage_factory.StorageFactory.CreateStorageFile(
            definitions.DEFAULT_STORAGE_FORMAT
        )
        storage_file.Open(path=path, read_only=False)

        try:
            for index in range(50):
                event_data = events.EventData(data_type=f"test:event{index % 5:d}")
                event_data.offset = index
                storage_file.AddAttributeContainer(event_data)

                event = events.EventObject()
                event.timestamp = index + 1
                event.SetEventDataIdentifier(event_data.GetIdentifier())
                storage_file.AddAttributeContainer(event)
        finally:
            storage_file.Close()

    def testInitializeWorkerAndSelectEventData(self):
        """Tests the _InitializeWorker and _SelectEventData functions."""
        test_filter = event_filter.EventObjectFilter()
        test_filter.CompileFilter('data_type is "test:event3"')

        with shared_test_lib.TempDirectory() as temp_directory:
            test_path = os.path.join(temp_directory, "storage.plaso")
            self._CreateStorageFile(test_path)

            TestEventSelector._InitializeWorker(test_path, [test_filter])

            try:
                selection = TestEventSelector._SelectEventData(2, 10)
            finally:
                TestEventSelector._worker_storage_reader.Close()

        self.assertEqual(selection, bytearray([0, 1, 0, 0, 0, 0, 1, 0, 0, 0]))

    def testSelect(self):
        """Tests the Select function."""
        test_filter1 = event_filter.EventObjectFilter()
        test_filter1.CompileFilter('data_type is "test:event3" and offset is 23')

        test_filter2 = event_filter.EventObjectFilter()
        test_filter2.CompileFilter('data_type is "test:event1"')

        with shared_test_lib.TempDirectory() as temp_directory:
            test_path = os.path.join(temp_directory, "storage.plaso")
            self._CreateStorageFile(test_path)

            storage_reader = sqlite_reader.SQLiteStorageReader(test_path)

            try:
                for number_of_processes in (None, 1, 3):
                    selector = TestEventSelector(
                        [test_filter1, test_filter2],
                        number_of_processes=number_of_processes,
                    )
                    selection = selector.Select(storage_reader)

                    self.assertEqual(len(selection.event_data), 50)
                    self.assertEqual(selection.timestamp_descriptions, set())

                    indexes = [
                        index
                        for index, value in enumerate(selection.event_data)
                        if value
                    ]
                    self.assertEqual(
                        indexes,
                        [1, 6, 11, 16, 21, 23, 26, 31, 36, 41, 46],
                    )

                # Test with an event filter that does not depend on the event data.
                test_filter3 = event_filter.EventObjectFilter()
                test_filter3.CompileFilter('timestamp_desc is "Creation Time"')

                selector = TestEventSelector([test_filter3])
                selection = selector.Select(storage_reader)
                self.assertEqual(selection.event_data, bytearray(50))
                self.assertEqual(selection.timestamp_descriptions, {"Creation Time"})

                self.assertIsNone(selection.events)

                # Test with an event filter that depends on the event tag.
                test_filter5 = event_filter.EventObjectFilter()
                test_filter5.CompileFilter('tag contains "label"')

                selector = TestEventSelector([test_filter5])
                selection = selector.Select(storage_reader)
                self.assertEqual(selection.event_data, bytearray(50))
                self.assertEqual(selection.events, bytearray(50))

                # Test with an event filter that depends on the event data or on the
                # timestamp description.
                test_filter6 = event_filter.EventObjectFilter()
                test_filter6.CompileFilter(
                    'data_type is "test:a" or timestamp_desc is "Downloaded Time"'
                )
                selector = TestEventSelector([test_filter6])
                selection = selector.Select(storage_reader)
                self.assertIsNotNone(selection)
                self.assertEqual(selection.timestamp_descriptions, {"Downloaded Time"})

                # Test with an event filter that can match any event.
                test_filter4 = event_filter.EventObjectFilter()
                test_filter4.CompileFilter('data_type is not "test:event1"')

                selector = TestEventSelector([test_filter1, test_filter4])
                self.assertIsNone(selector.Select(storage_reader))

            finally:
                storage_reader.Close()

        # Test with a storage reader that does not support selecting events.
        storage_writer = fake_writer.FakeStorageWriter()
        selector = TestEventSelector([test_filter1])
        self.assertIsNone(selector.Select(storage_writer))

    def testSelectWithBrokenWorkers(self):
        """Tests the Select function with worker processes that exit or fail."""
        test_filter = event_filter.EventObjectFilter()
        test_filter.CompileFilter('data_type is "test:event3"')

        with shared_test_lib.TempDirectory() as temp_directory:
            test_path = os.path.join(temp_directory, "storage.plaso")
            self._CreateStorageFile(test_path)

            storage_reader = sqlite_reader.SQLiteStorageReader(test_path)

            try:
                for selector_class in (
                    TestExitEventSelector,
                    TestInitializeErrorEventSelector,
                ):
                    selector = selector_class([test_filter], number_of_processes=3)

                    with self.assertLogs(logger="multi_process", level="WARNING"):
                        selection = selector.Select(storage_reader)

                    self.assertEqual(
                        selection.event_data, bytearray([0, 0, 0, 1, 0] * 10)
                    )

            finally:
                storage_reader.Close()

    def testSelectWithTimeRange(self):
        """Tests the Select function with a time range."""
        test_filter = event_filter.EventObjectFilter()
        test_filter.CompileFilter('data_type is "test:event3"')

        with shared_test_lib.TempDirectory() as temp_directory:
            test_path = os.path.join(temp_directory, "storage.plaso")
            self._CreateStorageFile(test_path)

            storage_reader = sqlite_reader.SQLiteStorageReader(test_path)

            try:
                selector = TestEventSelector([test_filter], number_of_processes=1)

                # Test with a time range with a few events.
                selection = selector.Select(
                    storage_reader, time_range=time_range.TimeRange(1, 4)
                )
                self.assertIsNone(selection)

                # Test with a time range with many events.
                selection = selector.Select(
                    storage_reader, time_range=time_range.TimeRange(1, 5)
                )
                self.assertIsNotNone(selection)

            finally:
                storage_reader.Close()


if __name__ == "__main__":
    unittest.main()
