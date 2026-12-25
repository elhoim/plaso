#!/usr/bin/env python3
"""Tests for the merger of serialized event data of a SQLite-based task store."""

import os
import sqlite3
import unittest
import zlib

from plaso.containers import events
from plaso.lib import definitions
from plaso.storage.sqlite import event_data_merger
from plaso.storage.sqlite import sqlite_file

from tests import test_lib as shared_test_lib
from tests.containers import test_lib as containers_test_lib
from tests.storage import test_lib


class EventDataStreamNumberSuffixTest(shared_test_lib.BaseTestCase):
    """Tests for the event data stream number suffix."""

    # pylint: disable=protected-access

    def testReplace(self):
        """Tests the Replace function."""
        test_store = sqlite_file.SQLiteStorageFile(
            storage_type=definitions.STORAGE_TYPE_TASK
        )
        for prefix in (b'{"number": "', b'{"values": "' + b"\xff" * 70000):
            for number, session_number in ((1, 1), (9, 10), (123456, 7), (0, 65535)):
                data = b"".join([prefix, f'{number:d}"}}'.encode("ascii")])
                compressed_data = test_store._CompressEventData(data, number)
                self.assertEqual(zlib.decompress(compressed_data), data)

                suffix = event_data_merger.EventDataStreamNumberSuffix(number)
                session_suffix = event_data_merger.EventDataStreamNumberSuffix(
                    session_number
                )
                # Note that zlib.decompress() validates the Adler-32.
                compressed_data = suffix.Replace(compressed_data, session_suffix)
                self.assertEqual(
                    zlib.decompress(compressed_data),
                    b"".join([prefix, f'{session_number:d}"}}'.encode("ascii")]),
                )


class IdentifierOffsetsTest(shared_test_lib.BaseTestCase):
    """Tests for the identifier offsets."""

    def testGetSessionNumber(self):
        """Tests the GetSessionNumber function."""
        test_offsets = event_data_merger.IdentifierOffsets()
        test_offsets.AddOffset(1, 10)
        test_offsets.AddOffset(3, 10)
        test_offsets.AddOffset(5, 20)

        self.assertEqual(test_offsets.GetSessionNumber(1), 11)
        self.assertEqual(test_offsets.GetSessionNumber(4), 14)
        self.assertEqual(test_offsets.GetSessionNumber(5), 25)
        self.assertEqual(test_offsets.GetSessionNumber(6), 26)


class SQLiteEventDataMergerTest(test_lib.StorageTestCase):
    """Tests for the SQLite event data merger."""

    # pylint: disable=protected-access

    def _AddTestEvents(self, test_store):
        """Adds test events, with an event tag, to a store.

        Args:
          test_store (SQLiteStorageFile): store.
        """
        event_identifier = None
        for (
            event,
            event_data,
            event_data_stream,
        ) in containers_test_lib.CreateEventsFromValues(self._TEST_EVENTS):
            test_store.AddAttributeContainer(event_data_stream)

            event_data.SetEventDataStreamIdentifier(event_data_stream.GetIdentifier())
            test_store.AddAttributeContainer(event_data)

            event.SetEventDataIdentifier(event_data.GetIdentifier())
            test_store.AddAttributeContainer(event)

            event_identifier = event.GetIdentifier()

        # Add event data without an event data stream.
        event_data = events.EventData(data_type="test:event_data")
        test_store.AddAttributeContainer(event_data)

        event_tag = events.EventTag()
        event_tag.SetEventIdentifier(event_identifier)
        event_tag.AddLabel("recovered")
        test_store.AddAttributeContainer(event_tag)

    def _MergeTestStores(
        self,
        path,
        compression_format,
        event_data_stream_numbers,
        task_store_query=None,
    ):
        """Merges a task store into a session store that already contains events.

        Args:
          path (str): path of the directory to create the stores in.
          compression_format (str): compression format of the session store.
          event_data_stream_numbers (dict[int, int]): sequence numbers of the event
              data streams in the session store per sequence number in the task store.
          task_store_query (Optional[str]): query to change the task store before it
              is merged.

        Returns:
          tuple[SQLiteStorageFile, SQLiteEventDataMerger]: session store and event
              data merger.

        Raises:
          OSError: if the task store cannot be merged.
        """
        task_store = sqlite_file.SQLiteStorageFile(
            storage_type=definitions.STORAGE_TYPE_TASK
        )
        task_store_path = os.path.join(path, "task.plaso")
        task_store.Open(path=task_store_path, read_only=False)
        self._AddTestEvents(task_store)
        task_store.Close()

        if task_store_query:
            connection = sqlite3.connect(task_store_path)
            connection.execute(task_store_query)
            connection.commit()
            connection.close()

        task_store = sqlite_file.SQLiteStorageFile()
        task_store.Open(path=task_store_path)

        session_store = sqlite_file.SQLiteStorageFile()
        session_store.compression_format = compression_format
        session_store.Open(path=os.path.join(path, "session.plaso"), read_only=False)
        self._AddTestEvents(session_store)

        for _ in event_data_stream_numbers:
            session_store.AddAttributeContainer(events.EventDataStream())

        test_merger = event_data_merger.SQLiteEventDataMerger(
            task_store, session_store, event_data_stream_numbers
        )
        try:
            while test_merger.MergeBatch():
                pass
        finally:
            task_store.Close()

        return session_store, test_merger

    def testMergeBatch(self):
        """Tests the MergeBatch function."""
        event_data_stream_numbers = {1: 5, 2: 6, 3: 7, 4: 8}

        for compression_format in definitions.COMPRESSION_FORMATS:
            with shared_test_lib.TempDirectory() as temp_directory:
                session_store, test_merger = self._MergeTestStores(
                    temp_directory, compression_format, event_data_stream_numbers
                )
                try:
                    self.assertTrue(test_merger.fully_merged)
                    self.assertEqual(test_merger.number_of_event_data, 5)
                    self.assertEqual(test_merger.number_of_events, 4)

                    # Test that containers can be added after the merge.
                    event_data = events.EventData(data_type="test:event_data")
                    session_store.AddAttributeContainer(event_data)
                    self.assertEqual(event_data.GetIdentifier().sequence_number, 11)

                    event_data_containers = list(
                        session_store.GetAttributeContainers("event_data")
                    )
                    event_containers = list(
                        session_store.GetAttributeContainers("event")
                    )
                    event_tags = list(session_store.GetAttributeContainers("event_tag"))

                finally:
                    session_store.Close()

            self.assertEqual(len(event_data_containers), 11)
            self.assertEqual(len(event_containers), 8)
            self.assertEqual(len(event_tags), 2)

            for index in range(4):
                event_data = event_data_containers[index]
                merged_event_data = event_data_containers[index + 5]
                self.assertEqual(
                    merged_event_data.GetAttributeValuesString(),
                    event_data.GetAttributeValuesString(),
                )
                identifier = merged_event_data.GetEventDataStreamIdentifier()
                self.assertEqual(identifier.sequence_number, index + 5)

                event = event_containers[index]
                merged_event = event_containers[index + 4]
                self.assertEqual(merged_event.timestamp, event.timestamp)

                identifier = merged_event.GetEventDataIdentifier()
                self.assertEqual(identifier.name, "event_data")
                self.assertEqual(identifier.sequence_number, index + 6)

            self.assertIsNone(event_data_containers[9].GetEventDataStreamIdentifier())

            identifier = event_tags[1].GetEventIdentifier()
            self.assertEqual(identifier.CopyToString(), "event.8")
            self.assertEqual(event_tags[1].labels, ["recovered"])

    def testMergeBatchInterleaved(self):
        """Tests the MergeBatch function with 2 task stores at the same time."""
        with shared_test_lib.TempDirectory() as temp_directory:
            task_store = sqlite_file.SQLiteStorageFile(
                storage_type=definitions.STORAGE_TYPE_TASK
            )
            task_store_path = os.path.join(temp_directory, "task.plaso")
            task_store.Open(path=task_store_path, read_only=False)
            self._AddTestEvents(task_store)
            task_store.Close()

            task_store = sqlite_file.SQLiteStorageFile()
            task_store.Open(path=task_store_path)

            session_store = sqlite_file.SQLiteStorageFile()
            session_store.Open(
                path=os.path.join(temp_directory, "session.plaso"), read_only=False
            )
            try:
                test_mergers = []
                for _ in range(2):
                    event_data_stream_numbers = {}
                    for number in range(1, 5):
                        event_data_stream = events.EventDataStream()
                        session_store.AddAttributeContainer(event_data_stream)
                        event_data_stream_numbers[number] = (
                            event_data_stream.GetIdentifier().sequence_number
                        )

                    test_merger = event_data_merger.SQLiteEventDataMerger(
                        task_store, session_store, event_data_stream_numbers
                    )
                    setattr(test_merger, "_NUMBER_OF_ROWS_PER_BATCH", 2)
                    test_mergers.append(test_merger)

                while sum(merger.MergeBatch() for merger in test_mergers):
                    pass

                merged_values = []
                for event in session_store.GetAttributeContainers("event"):
                    event_data = session_store.GetAttributeContainerByIdentifier(
                        "event_data", event.GetEventDataIdentifier()
                    )
                    merged_values.append(
                        (event.timestamp, event_data.GetAttributeValuesString())
                    )

                task_values = []
                for event in task_store.GetAttributeContainers("event"):
                    event_data = task_store.GetAttributeContainerByIdentifier(
                        "event_data", event.GetEventDataIdentifier()
                    )
                    task_values.append(
                        (event.timestamp, event_data.GetAttributeValuesString())
                    )

                tagged_events = [
                    session_store.GetAttributeContainerByIdentifier(
                        "event", event_tag.GetEventIdentifier()
                    )
                    for event_tag in session_store.GetAttributeContainers("event_tag")
                ]

            finally:
                session_store.Close()
                task_store.Close()

        self.assertEqual(sorted(merged_values), sorted(task_values * 2))
        self.assertEqual(len(tagged_events), 2)
        self.assertEqual(tagged_events[0].timestamp, task_values[-1][0])
        self.assertEqual(tagged_events[1].timestamp, task_values[-1][0])

    def testMergeBatchWithMissingEventDataStream(self):
        """Tests the MergeBatch function with a missing event data stream."""
        with shared_test_lib.TempDirectory() as temp_directory:
            session_store, test_merger = self._MergeTestStores(
                temp_directory, definitions.COMPRESSION_FORMAT_ZLIB, {1: 5, 2: 6, 3: 7}
            )
            session_store.Close()

        self.assertFalse(test_merger.fully_merged)
        self.assertEqual(test_merger.number_of_event_data, 4)
        self.assertEqual(test_merger.number_of_events, 3)

    def testMergeBatchWithMissingReferences(self):
        """Tests the MergeBatch function with references that do not exist."""
        for query, number_of_events in (
            ("UPDATE event SET _event_data_identifier = 'event_data.99'", 0),
            (
                "UPDATE event SET _event_data_identifier = NULL WHERE _identifier = 1",
                3,
            ),
            ("UPDATE event_tag SET _event_identifier = 'event.0'", 4),
        ):
            with shared_test_lib.TempDirectory() as temp_directory:
                session_store, test_merger = self._MergeTestStores(
                    temp_directory,
                    definitions.COMPRESSION_FORMAT_ZLIB,
                    {1: 5, 2: 6, 3: 7, 4: 8},
                    task_store_query=query,
                )
                number_of_event_tags = session_store.GetNumberOfAttributeContainers(
                    "event_tag"
                )
                session_store.Close()

            self.assertFalse(test_merger.fully_merged)
            self.assertEqual(test_merger.number_of_event_data, 5)
            self.assertEqual(test_merger.number_of_events, number_of_events)
            self.assertEqual(number_of_event_tags, 2 if number_of_events == 3 else 1)

    def testMergeBatchWithSequenceNumberMismatch(self):
        """Tests the MergeBatch function with a mismatch in sequence numbers."""
        for query in (
            "UPDATE metadata SET value = '6' WHERE key = 'last_event_data_number'",
            "DELETE FROM metadata WHERE key = 'last_event_number'",
            "DELETE FROM event_data WHERE _identifier = 2",
            "INSERT INTO event_data_stream (md5_hash) VALUES (NULL)",
        ):
            with shared_test_lib.TempDirectory() as temp_directory:
                with self.assertRaises(OSError):
                    self._MergeTestStores(
                        temp_directory,
                        definitions.COMPRESSION_FORMAT_ZLIB,
                        {1: 5, 2: 6, 3: 7, 4: 8},
                        task_store_query=query,
                    )


if __name__ == "__main__":
    unittest.main()
