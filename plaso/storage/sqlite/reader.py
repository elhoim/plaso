"""SQLite-based storage reader."""

from plaso.storage import reader
from plaso.storage.sqlite import sqlite_file


class SQLiteStorageReader(reader.StorageReader):
    """SQLite-based storage reader."""

    SUPPORTS_EVENT_SELECTION = True

    def __init__(self, path):
        """Initializes a storage reader.

        Args:
          path (str): path to the input SQLite database.
        """
        super().__init__()
        self._path = path
        self._store = sqlite_file.SQLiteStorageFile()
        self._store.Open(path=path)

    def GetSortedEvents(self, time_range=None, selection=None):
        """Retrieves the events in increasing chronological order.

        Args:
          time_range (Optional[TimeRange]): time range used to filter events that fall
              in a specific period.
          selection (Optional[EventSelection]): selection of the events to retrieve.

        Returns:
          generator(EventObject): event generator.
        """
        return self._store.GetSortedEvents(time_range=time_range, selection=selection)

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
