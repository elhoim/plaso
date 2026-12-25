"""Merger of serialized event data of a SQLite-based task store."""

import bisect
import zlib

from plaso.containers import events
from plaso.lib import definitions
from plaso.storage import logger


class EventDataStreamNumberSuffix:
    """Suffix of serialized event data that contains the event data stream number.

    The suffix is stored in the last block of the zlib compressed data, without
    compression, so that it can be replaced without having to decompress and compress
    the event data.

    Also see: https://www.rfc-editor.org/rfc/rfc1950 and
    https://www.rfc-editor.org/rfc/rfc1951

    Attributes:
      number (int): sequence number of the event data stream.
      size (int): size of the suffix.
      stored_block (bytes): last DEFLATE block, which contains the suffix.
    """

    _ADLER32_MODULO = 65521

    def __init__(self, event_data_stream_number):
        """Initializes a suffix.

        Args:
          event_data_stream_number (int): sequence number of the event data stream.
        """
        data = f'{event_data_stream_number:d}"}}'.encode("ascii")

        super().__init__()
        self._sum1 = sum(data)
        self._sum2 = sum(
            byte_value * (len(data) - index) for index, byte_value in enumerate(data)
        )
        self.number = event_data_stream_number
        self.size = len(data)
        self.stored_block = b"".join(
            [
                b"\x01",
                self.size.to_bytes(2, "little"),
                (self.size ^ 0xFFFF).to_bytes(2, "little"),
                data,
            ]
        )

    def Replace(self, compressed_data, suffix):
        """Replaces this suffix in compressed event data.

        Args:
          compressed_data (bytes): zlib compressed event data that ends with this
              suffix.
          suffix (EventDataStreamNumberSuffix): replacement suffix.

        Returns:
          bytes: zlib compressed event data that ends with the replacement suffix.
        """
        adler32 = int.from_bytes(compressed_data[-4:], "big")

        # Determine the Adler-32 of the data before the suffix.
        value1 = (adler32 & 0xFFFF) - self._sum1
        value2 = (adler32 >> 16) - self.size * value1 - self._sum2

        # Determine the Adler-32 of the data including the replacement suffix.
        # pylint: disable=protected-access
        value2 += suffix.size * value1 + suffix._sum2
        value1 += suffix._sum1

        adler32 = ((value2 % self._ADLER32_MODULO) << 16) | (
            value1 % self._ADLER32_MODULO
        )
        return b"".join(
            [
                compressed_data[: -4 - len(self.stored_block)],
                suffix.stored_block,
                adler32.to_bytes(4, "big"),
            ]
        )


class IdentifierOffsets:
    """Offsets of the identifiers in the session store relative to the task store.

    The offset changes when attribute containers of another task are added to the
    session store in between batches.
    """

    def __init__(self):
        """Initializes identifier offsets."""
        super().__init__()
        self._first_numbers = []
        self._offsets = []

    def AddOffset(self, first_number, offset):
        """Adds an offset.

        Args:
          first_number (int): first sequence number, in the task store, that the offset
              applies to, which must be larger than that of previously added offsets.
          offset (int): offset.
        """
        if not self._offsets or self._offsets[-1] != offset:
            self._first_numbers.append(first_number)
            self._offsets.append(offset)

    def GetSessionNumber(self, number):
        """Retrieves the sequence number in the session store.

        Args:
          number (int): sequence number in the task store.

        Returns:
          int: sequence number in the session store.
        """
        index = bisect.bisect_right(self._first_numbers, number) - 1
        return number + self._offsets[index]


class SQLiteEventDataMerger:
    """Merges serialized event data, events and event tags of a task store.

    The attribute containers are copied without deserializing them. Only
    the identifiers, that are specific to the store, are changed.

    Attributes:
      fully_merged (bool): True if all event data, events and event tags are merged and
          none were skipped.
      number_of_event_data (int): number of event data that were merged.
      number_of_events (int): number of events that were merged.
    """

    _CONTAINER_TYPE_EVENT = events.EventObject.CONTAINER_TYPE
    _CONTAINER_TYPE_EVENT_DATA = events.EventData.CONTAINER_TYPE
    _CONTAINER_TYPE_EVENT_TAG = events.EventTag.CONTAINER_TYPE

    _NUMBER_OF_ROWS_PER_BATCH = 500

    def __init__(self, task_store, session_store, event_data_stream_numbers):
        """Initializes an event data merger.

        Args:
          task_store (SQLiteStorageFile): task store.
          session_store (SQLiteStorageFile): session store.
          event_data_stream_numbers (dict[int, int]): sequence numbers of the event
              data streams in the session store per sequence number in the task store.
        """
        super().__init__()
        self._event_data_offsets = IdentifierOffsets()
        self._event_data_stream_numbers = event_data_stream_numbers
        self._event_offsets = IdentifierOffsets()
        self._generator = self._MergeBatches()
        self._has_skipped = False
        self._session_store = session_store
        self._skipped_event_data = set()
        self._skipped_events = set()
        self._suffixes = {}
        self._task_store = task_store

        self.fully_merged = False
        self.number_of_event_data = 0
        self.number_of_events = 0

    def _GetOffset(self, container_type, rows):
        """Retrieves the offset of the identifiers of a batch in the session store.

        Args:
          container_type (str): attribute container type.
          rows (list[tuple[object]]): batch of attribute containers, where the first
              value is the identifier.

        Returns:
          int: offset.
        """
        number_of_containers = self._session_store.GetNumberOfAttributeContainers(
            container_type
        )
        return number_of_containers + 1 - rows[0][0]

    def _GetReferencedNumber(self, identifier, last_number):
        """Retrieves the sequence number of an attribute container that is referred to.

        Args:
          identifier (str): identifier in the task store.
          last_number (int): last sequence number in the task store.

        Returns:
          int: sequence number in the task store or None if there is no such attribute
              container.
        """
        try:
            number = int((identifier or "").rpartition(".")[2], 10)
        except ValueError:
            return None

        if not 0 < number <= last_number:
            return None

        return number

    def _GetSuffixes(self, event_data_stream_number):
        """Retrieves the suffixes to replace an event data stream number.

        Args:
          event_data_stream_number (int): sequence number of the event data stream
              in the task store.

        Returns:
          tuple[EventDataStreamNumberSuffix, EventDataStreamNumberSuffix]: suffix in
              the task and session store or None if the event data stream is missing.
        """
        suffixes = self._suffixes.get(event_data_stream_number)
        if not suffixes:
            session_number = self._event_data_stream_numbers.get(
                event_data_stream_number
            )
            if session_number is None:
                return None

            suffixes = (
                EventDataStreamNumberSuffix(event_data_stream_number),
                EventDataStreamNumberSuffix(session_number),
            )
            self._suffixes[event_data_stream_number] = suffixes

        return suffixes

    def _MergeBatches(self):
        """Merges batches of attribute containers.

        Yields:
          int: number of attribute containers of the batch.

        Raises:
          OSError: when there is an error querying a store or when the identifiers of
              the task store cannot be trusted.
        """
        self._task_store.CheckSequenceNumbers()

        for rows in self._task_store.GetSerializedAttributeContainers(
            self._CONTAINER_TYPE_EVENT_DATA,
            ["_identifier", "_data", "_event_data_stream_number"],
            self._NUMBER_OF_ROWS_PER_BATCH,
        ):
            self._MergeEventData(rows)
            yield len(rows)

        for rows in self._task_store.GetSerializedAttributeContainers(
            self._CONTAINER_TYPE_EVENT,
            [
                "_identifier",
                "_event_data_identifier",
                "date_time",
                "timestamp",
                "timestamp_desc",
            ],
            self._NUMBER_OF_ROWS_PER_BATCH,
        ):
            self._MergeEvents(rows)
            yield len(rows)

        for rows in self._task_store.GetSerializedAttributeContainers(
            self._CONTAINER_TYPE_EVENT_TAG,
            ["_identifier", "_event_identifier", "labels"],
            self._NUMBER_OF_ROWS_PER_BATCH,
        ):
            self._MergeEventTags(rows)
            yield len(rows)

        self.fully_merged = not self._has_skipped

    def _MergeEventData(self, rows):
        """Merges event data.

        Args:
          rows (list[tuple[object]]): identifier, data and event data stream number.
        """
        offset = self._GetOffset(self._CONTAINER_TYPE_EVENT_DATA, rows)
        self._event_data_offsets.AddOffset(rows[0][0], offset)

        store_compressed = (
            self._session_store.compression_format
            == definitions.COMPRESSION_FORMAT_ZLIB
        )
        session_rows = []
        for identifier, data, event_data_stream_number in rows:
            if event_data_stream_number is not None:
                suffixes = self._GetSuffixes(event_data_stream_number)
                if not suffixes:
                    # TODO: store this as a merge warning so this is preserved in the
                    # storage file.
                    logger.error(
                        f"Unable to merge event_data attribute container: "
                        f"event_data.{identifier:d} since corresponding event data "
                        f"stream: event_data_stream.{event_data_stream_number:d} "
                        f"could not be found."
                    )
                    self._has_skipped = True
                    self._skipped_event_data.add(identifier)
                    continue

                data = suffixes[0].Replace(data, suffixes[1])

            if not store_compressed:
                data = zlib.decompress(data)

            session_rows.append((identifier + offset, data))

        self._session_store.AddSerializedAttributeContainers(
            self._CONTAINER_TYPE_EVENT_DATA, ["_identifier", "_data"], session_rows
        )
        self.number_of_event_data += len(session_rows)

    def _MergeEvents(self, rows):
        """Merges events.

        Args:
          rows (list[tuple[object]]): identifier, event data identifier and the other
              values of the events.
        """
        offset = self._GetOffset(self._CONTAINER_TYPE_EVENT, rows)
        self._event_offsets.AddOffset(rows[0][0], offset)

        last_event_data_number = self._task_store.GetNumberOfAttributeContainers(
            self._CONTAINER_TYPE_EVENT_DATA
        )
        session_rows = []
        for identifier, event_data_identifier, *values in rows:
            event_data_number = self._GetReferencedNumber(
                event_data_identifier, last_event_data_number
            )
            if (
                event_data_number is None
                or event_data_number in self._skipped_event_data
            ):
                self._has_skipped = True
                self._skipped_events.add(identifier)
                continue

            event_data_number = self._event_data_offsets.GetSessionNumber(
                event_data_number
            )
            session_rows.append(
                (
                    identifier + offset,
                    f"{self._CONTAINER_TYPE_EVENT_DATA:s}.{event_data_number:d}",
                    *values,
                )
            )

        self._session_store.AddSerializedAttributeContainers(
            self._CONTAINER_TYPE_EVENT,
            [
                "_identifier",
                "_event_data_identifier",
                "date_time",
                "timestamp",
                "timestamp_desc",
            ],
            session_rows,
        )
        self.number_of_events += len(session_rows)

    def _MergeEventTags(self, rows):
        """Merges event tags.

        Args:
          rows (list[tuple[object]]): identifier, event identifier and labels.
        """
        offset = self._GetOffset(self._CONTAINER_TYPE_EVENT_TAG, rows)

        last_event_number = self._task_store.GetNumberOfAttributeContainers(
            self._CONTAINER_TYPE_EVENT
        )
        session_rows = []
        for identifier, event_identifier, labels in rows:
            event_number = self._GetReferencedNumber(
                event_identifier, last_event_number
            )
            if event_number is None or event_number in self._skipped_events:
                self._has_skipped = True
                continue

            event_number = self._event_offsets.GetSessionNumber(event_number)
            session_rows.append(
                (
                    identifier + offset,
                    f"{self._CONTAINER_TYPE_EVENT:s}.{event_number:d}",
                    labels,
                )
            )

        self._session_store.AddSerializedAttributeContainers(
            self._CONTAINER_TYPE_EVENT_TAG,
            ["_identifier", "_event_identifier", "labels"],
            session_rows,
        )

    def MergeBatch(self):
        """Merges a batch of attribute containers.

        Returns:
          int: number of attribute containers of the batch, where 0 represents there
              are no more attribute containers to merge.

        Raises:
          OSError: when there is an error querying a store or when the identifiers of
              the task store cannot be trusted.
        """
        return next(self._generator, 0)
