#!/usr/bin/env python3
"""Tests for the storage factory."""

import unittest

try:
    from plaso.storage.redis import writer as redis_writer
except ModuleNotFoundError:
    redis_writer = None

from plaso.lib import definitions
from plaso.storage import factory
from plaso.storage.sqlite import reader as sqlite_reader
from plaso.storage.sqlite import writer as sqlite_writer

from tests.storage import test_lib


class StorageFactoryTest(test_lib.StorageTestCase):
    """Tests for the storage factory."""

    def testCreateStorageReaderForFile(self):
        """Test the CreateStorageReaderForFile function."""
        test_file_path = self._GetTestFilePath(["psort_test.plaso"])
        self._SkipIfPathNotExists(test_file_path)

        storage_reader = factory.StorageFactory.CreateStorageReaderForFile(
            test_file_path
        )
        self.assertIsInstance(storage_reader, sqlite_reader.SQLiteStorageReader)

    def testCreateStorageWriterForFile(self):
        """Test the CreateStorageWriterForFile function."""
        test_file_path = self._GetTestFilePath(["psort_test.plaso"])
        self._SkipIfPathNotExists(test_file_path)

        storage_reader = factory.StorageFactory.CreateStorageWriterForFile(
            test_file_path
        )
        self.assertIsInstance(storage_reader, sqlite_writer.SQLiteStorageWriter)

    def testCreateStorageWriter(self):
        """Test the CreateStorageWriter function."""
        storage_writer = factory.StorageFactory.CreateStorageWriter(
            definitions.STORAGE_FORMAT_SQLITE
        )
        self.assertIsInstance(storage_writer, sqlite_writer.SQLiteStorageWriter)

        storage_writer = factory.StorageFactory.CreateStorageWriter("bogus")
        self.assertIsNone(storage_writer)

    @unittest.skipIf(redis_writer is None, "missing redis support")
    def testCreateStorageWriterWithRedis(self):
        """Test the CreateStorageWriter function with the Redis storage format."""
        storage_writer = factory.StorageFactory.CreateStorageWriter(
            definitions.STORAGE_FORMAT_REDIS
        )
        self.assertIsInstance(storage_writer, redis_writer.RedisStorageWriter)

    @unittest.skipIf(redis_writer is None, "missing redis support")
    def testCreateTaskStorageWriterWithRedis(self):
        """Test the CreateTaskStorageWriter function with the Redis storage format."""
        storage_writer = factory.StorageFactory.CreateTaskStorageWriter(
            definitions.STORAGE_FORMAT_REDIS
        )
        self.assertIsInstance(storage_writer, redis_writer.RedisStorageWriter)


if __name__ == "__main__":
    unittest.main()
