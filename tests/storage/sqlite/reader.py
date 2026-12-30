#!/usr/bin/env python3
"""Tests for the SQLite-based storage reader."""

import unittest

from acstore.containers import interface as containers_interface

from plaso.containers import events
from plaso.storage.sqlite import reader

from tests.storage import test_lib


class SQLiteStorageReaderTest(test_lib.StorageTestCase):
    """Tests for the SQLite-based storage reader."""

    def testInitialization(self):
        """Tests the __init__ function."""
        test_path = self._GetTestFilePath(["pinfo_test.plaso"])
        test_reader = reader.SQLiteStorageReader(test_path)
        self.assertIsNotNone(test_reader)

    def testCopy(self):
        """Tests the Copy function."""
        test_path = self._GetTestFilePath(["pinfo_test.plaso"])
        test_reader = reader.SQLiteStorageReader(test_path)

        try:
            expected_number_of_events = test_reader.GetNumberOfAttributeContainers(
                "event"
            )
            test_reader_copy = test_reader.Copy()
        finally:
            test_reader.Close()

        # The copy must remain usable after the original is closed.
        try:
            number_of_events = test_reader_copy.GetNumberOfAttributeContainers("event")
        finally:
            test_reader_copy.Close()

        self.assertGreater(number_of_events, 0)
        self.assertEqual(number_of_events, expected_number_of_events)

    def testGetEventsByIndexes(self):
        """Tests the GetSortedEventIndexes and GetEventsByIndexes functions."""
        test_path = self._GetTestFilePath(["pinfo_test.plaso"])
        test_reader = reader.SQLiteStorageReader(test_path)

        try:
            expected_events = list(test_reader.GetSortedEvents())
            self.assertGreater(len(expected_events), 1)

            event_indexes = list(test_reader.GetSortedEventIndexes())
            self.assertEqual(
                [timestamp for _, timestamp in event_indexes],
                [event.timestamp for event in expected_events],
            )

            test_events = test_reader.GetEventsByIndexes(
                [event_index for event_index, _ in event_indexes]
            )
            self.assertEqual(
                [event.GetIdentifier().CopyToString() for event in test_events],
                [event.GetIdentifier().CopyToString() for event in expected_events],
            )
            self.assertEqual(
                [event.timestamp_desc for event in test_events],
                [event.timestamp_desc for event in expected_events],
            )

        finally:
            test_reader.Close()

    def testPrefetchAttributeContainers(self):
        """Tests the PrefetchAttributeContainers function."""
        test_path = self._GetTestFilePath(["pinfo_test.plaso"])
        test_identifier = containers_interface.AttributeContainerIdentifier(
            name=events.EventData.CONTAINER_TYPE, sequence_number=1
        )

        test_reader = reader.SQLiteStorageReader(test_path)

        try:
            expected_container = test_reader.GetAttributeContainerByIdentifier(
                events.EventData.CONTAINER_TYPE, test_identifier
            )
            self.assertIsNotNone(expected_container)

        finally:
            test_reader.Close()

        test_reader = reader.SQLiteStorageReader(test_path)

        try:
            test_reader.PrefetchAttributeContainers(
                events.EventData.CONTAINER_TYPE, [test_identifier]
            )

            container = test_reader.GetAttributeContainerByIdentifier(
                events.EventData.CONTAINER_TYPE, test_identifier
            )
            self.assertIsNotNone(container)
            identifier = container.GetIdentifier()
            self.assertEqual(identifier.CopyToString(), test_identifier.CopyToString())
            self.assertEqual(container.CopyToDict(), expected_container.CopyToDict())

        finally:
            test_reader.Close()


if __name__ == "__main__":
    unittest.main()
