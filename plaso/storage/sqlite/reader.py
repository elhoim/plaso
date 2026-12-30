"""SQLite-based storage reader."""

from plaso.storage import reader
from plaso.storage.sqlite import sqlite_file


class SQLiteStorageReader(reader.StorageReader):
    """SQLite-based storage reader."""

    SUPPORTS_EVENT_INDEXES = True

    def __init__(self, path):
        """Initializes a storage reader.

        Args:
          path (str): path to the input SQLite database.
        """
        super().__init__()
        self._path = path
        self._store = sqlite_file.SQLiteStorageFile()
        self._store.Open(path=path)

    def Copy(self):
        """Creates a storage reader of the same storage file.

        A connection to a SQLite database should not be used after a fork, hence
        a forked process needs its own storage reader.

        Returns:
          SQLiteStorageReader: storage reader.
        """
        return SQLiteStorageReader(self._path)

    def GetEventsByIndexes(self, indexes):
        """Retrieves specific events.

        Args:
          indexes (list[int]): event indexes.

        Returns:
          list[EventObject]: events in the order of the indexes.
        """
        return self._store.GetEventsByIndexes(indexes)

    def GetSortedEventIndexes(self, time_range=None):
        """Retrieves the event indexes in increasing chronological order.

        Args:
          time_range (Optional[TimeRange]): time range used to filter events that
              fall in a specific period.

        Returns:
          generator(tuple[int, int]): generator of the index and timestamp of the
              events.
        """
        return self._store.GetSortedEventIndexes(time_range=time_range)

    def PrefetchAttributeContainers(self, container_type, identifiers):
        """Reads specific attribute containers into the read cache.

        Args:
          container_type (str): attribute container type.
          identifiers (list[AttributeContainerIdentifier]): attribute container
              identifiers.
        """
        indexes = [
            identifier.sequence_number - 1
            for identifier in identifiers
            if identifier and identifier.sequence_number is not None
        ]
        self._store.PrefetchAttributeContainers(container_type, indexes)
