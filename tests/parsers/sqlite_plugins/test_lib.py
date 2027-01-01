"""SQLite database plugin related functions and classes for testing."""

import os

from plaso.containers import events
from plaso.parsers import mediator as parsers_mediator
from plaso.parsers import sqlite

from tests.parsers import test_lib


class TestSQLiteRow:
    """SQLite row for testing, that behaves like sqlite3.Row."""

    def __init__(self, values):
        """Initializes a row.

        Args:
          values (dict[str, object]): values per column name.
        """
        super().__init__()
        self._values = dict(values)

    def __getitem__(self, key):
        """Retrieves a value by column name or index."""
        if isinstance(key, str):
            return self._values[key]
        return list(self._values.values())[key]

    def keys(self):  # pylint: disable=invalid-name
        """Retrieves the column names."""
        return list(self._values.keys())


class TestSQLiteCursor:
    """SQLite cursor for testing."""

    def __init__(self, rows):
        """Initializes a cursor.

        Args:
          rows (list[TestSQLiteRow]): rows of the cursor.
        """
        super().__init__()
        self._rows = iter(rows)

    def __iter__(self):
        """Retrieves an iterator of the remaining rows."""
        return self._rows

    def fetchone(self):  # pylint: disable=invalid-name
        """Retrieves the next row or None if there are no more rows."""
        return next(self._rows, None)


class TestSQLiteDatabase:
    """SQLite database for testing, that returns predefined rows.

    Attributes:
      tables (list[str]): names of the tables.
    """

    def __init__(self, rows=None, tables=None):
        """Initializes a database.

        Args:
          rows (Optional[list[TestSQLiteRow]]): rows returned by every query.
          tables (Optional[list[str]]): names of the tables.
        """
        super().__init__()
        self._rows = rows or []
        self.tables = tables or []

    def Query(self, query):  # pylint: disable=unused-argument
        """Retrieves the predefined rows."""
        return TestSQLiteCursor(self._rows)


class SQLitePluginTestCase(test_lib.ParserTestCase):
    """SQLite database plugin test case."""

    def _AssertDateTimeRowValue(
        self, callback, unsupported_values, expected_date_time_string
    ):
        """Asserts a function only converts supported date and time row values.

        Args:
          callback (function): function of a plugin that retrieves a date and time
              value from a row.
          unsupported_values (tuple[object, ...]): values that are not supported.
          expected_date_time_string (str): ISO 8601 string of the date and time
              value of 600000000.
        """
        for value in unsupported_values:
            row = TestSQLiteRow({"timestamp": value})
            self.assertIsNone(callback(1, row, "timestamp"), value)

        row = TestSQLiteRow({"timestamp": 600000000})
        date_time = callback(1, row, "timestamp")
        self.assertEqual(
            date_time.CopyToDateTimeStringISO8601(), expected_date_time_string
        )

    def _ParseRow(self, callback, values, **kwargs):
        """Parses a single row with a row callback of a plugin.

        Args:
          callback (function): row callback of a plugin.
          values (dict[str, object]): values of the row per column name.
          kwargs (dict[str, object]): additional arguments of the callback.

        Returns:
          FakeStorageWriter: storage writer.
        """
        storage_writer = self._CreateStorageWriter()
        parser_mediator = self._CreateParserMediator(storage_writer)

        callback(parser_mediator, "test query", TestSQLiteRow(values), **kwargs)

        return storage_writer

    def _OpenDatabaseFile(self, path_segments, wal_path_segments=None):
        """Opens a SQLite database file.

        Args:
          path_segments (list[str]): path segments inside the test data directory.
          wal_path_segments (list[str]): path segments inside the test data
              directory of the SQLite WAL file.

        Returns:
          tuple: containing:
              file_entry (dfvfs.FileEntry): file entry of the SQLite database file.
              SQLiteDatabase: SQLite database file.

        Raises:
          SkipTest: if the path inside the test data directory does not exist and
              the test should be skipped.
        """
        file_entry = self._GetTestFileEntry(path_segments)

        wal_file_entry = None
        if wal_path_segments:
            wal_file_entry = self._GetTestFileEntry(wal_path_segments)

        database = sqlite.SQLiteDatabase(file_entry.name)
        file_object = file_entry.GetFileObject()

        if not wal_file_entry:
            database.Open(file_object)
        else:
            wal_file_object = wal_file_entry.GetFileObject()

            # Seek file_object to 0 so we can re-open the database with WAL file.
            file_object.seek(0, os.SEEK_SET)
            database.Open(file_object, wal_file_object=wal_file_object)

        return file_entry, database

    def _ParseDatabaseFileWithPlugin(
        self, path_segments, plugin, wal_path_segments=None
    ):
        """Parses a file as a SQLite database with a specific plugin.

        This method will first test if a SQLite database contains the required
        tables and columns using plugin.CheckRequiredTablesAndColumns() and then
        extracts events using plugin.Process().

        Args:
          path_segments (list[str]): path segments inside the test data directory.
          plugin (SQLitePlugin): SQLite database plugin.
          wal_path_segments (list[str]): path segments inside the test data
              directory of the SQLite WAL file.

        Returns:
          FakeStorageWriter: storage writer.

        Raises:
          SkipTest: if the path inside the test data directory does not exist and
              the test should be skipped.
        """
        parser_mediator = parsers_mediator.ParserMediator()

        storage_writer = self._CreateStorageWriter()
        parser_mediator.SetStorageWriter(storage_writer)

        file_entry, database = self._OpenDatabaseFile(
            path_segments, wal_path_segments=wal_path_segments
        )
        parser_mediator.SetFileEntry(file_entry)

        if file_entry:
            event_data_stream = events.EventDataStream()
            event_data_stream.path_spec = file_entry.path_spec

            parser_mediator.ProduceEventDataStream(event_data_stream)

        # AppendToParserChain needs to be run after SetFileEntry.
        parser_mediator.AppendToParserChain("sqlite")

        required_tables_and_column_exist = plugin.CheckRequiredTablesAndColumns(
            database
        )
        self.assertTrue(required_tables_and_column_exist)

        try:
            cache = sqlite.SQLiteCache()

            plugin.UpdateChainAndProcess(
                parser_mediator, cache=cache, database=database
            )
        finally:
            database.Close()

        return storage_writer
