"""Selection of events that can match event filters."""

import multiprocessing
import signal

from concurrent import futures
from concurrent.futures import process as futures_process

from plaso.containers import events
from plaso.multi_process import logger
from plaso.storage import event_selection
from plaso.storage import factory as storage_factory


class EventSelector:
    """Selects events that can match event filters.

    The event data of a large storage file is checked by multiple processes, that each
    have their own storage reader.
    """

    _CONTAINER_TYPE_EVENT_DATA = events.EventData.CONTAINER_TYPE

    # Number of event data that is checked by a worker process at once.
    _EVENT_DATA_PER_WORK_ITEM = 16 * 1024

    # Number of event data that is checked in the time it takes to read an event.
    _EVENT_DATA_PER_EVENT = 10

    _MAXIMUM_NUMBER_OF_PROCESSES = 7

    # Values that are only set in a worker process.
    _worker_event_filters = None
    _worker_storage_reader = None

    def __init__(self, event_filters, number_of_processes=None):
        """Initializes an event selector.

        Args:
          event_filters (list[EventObjectFilter|Filter]): event filters.
          number_of_processes (Optional[int]): number of worker processes or None
              to determine the number based on the available CPUs.
        """
        if number_of_processes is None:
            number_of_processes = min(
                multiprocessing.cpu_count() - 1, self._MAXIMUM_NUMBER_OF_PROCESSES
            )
        super().__init__()
        self._event_filters = [
            alternative
            for event_filter in event_filters
            for alternative in event_filter.GetAlternatives()
        ]
        self._number_of_processes = number_of_processes

    @classmethod
    def _InitializeWorker(cls, path, event_filters):
        """Initializes a worker process.

        Args:
          path (str): path of the storage file.
          event_filters (list[EventObjectFilter|Filter]): event filters.
        """
        # The main process handles the abort.
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGTERM, signal.SIG_DFL)

        cls._worker_event_filters = event_filters
        cls._worker_storage_reader = (
            storage_factory.StorageFactory.CreateStorageReaderForFile(path)
        )

    def _SelectEventDataOfStorage(self, storage_reader, event_filters):
        """Selects the event data of which events can match one of the event filters.

        Args:
          storage_reader (StorageReader): storage reader.
          event_filters (list[EventObjectFilter|Filter]): event filters.

        Returns:
          bytearray: value per event data index, which is 0 if no event of the event
              data matches one of the event filters.
        """
        number_of_event_data = storage_reader.GetNumberOfAttributeContainers(
            self._CONTAINER_TYPE_EVENT_DATA
        )
        if not event_filters:
            return bytearray(number_of_event_data)

        work_items = [
            (
                first_index,
                min(self._EVENT_DATA_PER_WORK_ITEM, number_of_event_data - first_index),
            )
            for first_index in range(
                0, number_of_event_data, self._EVENT_DATA_PER_WORK_ITEM
            )
        ]
        number_of_processes = min(self._number_of_processes, len(work_items))
        if not storage_reader.path or number_of_processes < 2:
            return storage_reader.SelectEventData(event_filters)

        # Note that a process pool executor, in contrast to a multiprocessing pool, does
        # not wait forever if a worker process is killed or fails to initialize.
        try:
            with futures.ProcessPoolExecutor(
                max_workers=number_of_processes,
                initializer=self._InitializeWorker,
                initargs=(storage_reader.path, event_filters),
            ) as executor:
                selections = list(
                    executor.map(self._SelectEventData, *zip(*work_items))
                )

        except (OSError, futures_process.BrokenProcessPool) as exception:
            logger.warning(
                f"Unable to select events with multiple processes with error: "
                f"{exception!s}, continuing with a single process."
            )
            return storage_reader.SelectEventData(event_filters)

        return bytearray().join(selections)

    @classmethod
    def _SelectEventData(cls, first_index, number_of_indexes):
        """Selects event data, this function is called in a worker process.

        Args:
          first_index (int): index of the first event data to check.
          number_of_indexes (int): number of event data indexes to check.

        Returns:
          bytearray: value per event data index, which is 0 if no event of the event
              data matches one of the event filters.
        """
        return cls._worker_storage_reader.SelectEventData(
            cls._worker_event_filters,
            first_index=first_index,
            number_of_indexes=number_of_indexes,
        )

    def Select(self, storage_reader, time_range=None):
        """Selects the events that can match at least one of the event filters.

        Args:
          storage_reader (StorageReader): storage reader.
          time_range (Optional[TimeRange]): time range of the events that are read.

        Returns:
          EventSelection: event selection or None if the storage reader does not
              support selecting events, if any event can match or if reading the
              events in the time range is faster than selecting them.
        """
        if not storage_reader.SUPPORTS_EVENT_SELECTION:
            return None

        if time_range:
            number_of_events = storage_reader.GetNumberOfEventsInTimeRange(time_range)
            number_of_event_data = storage_reader.GetNumberOfAttributeContainers(
                self._CONTAINER_TYPE_EVENT_DATA
            )
            number_of_processes = max(self._number_of_processes, 1)
            if (
                number_of_events * self._EVENT_DATA_PER_EVENT * number_of_processes
                < number_of_event_data
            ):
                return None

        event_data_filters = []
        event_tag_filters = []
        timestamp_descriptions = set()

        for event_filter in self._event_filters:
            # Determine if the event filter depends on the event data, otherwise if it
            # depends on the timestamp description or the event tag.
            filter_timestamp_descriptions = event_filter.GetTimestampDescriptions()

            if not event_filter.CanMatch("", b"{}"):
                event_data_filters.append(event_filter)
            elif filter_timestamp_descriptions is not None:
                timestamp_descriptions.update(filter_timestamp_descriptions)
            elif not event_filter.CanMatchLabels(None):
                event_tag_filters.append(event_filter)
            else:
                return None

        selected_event_data = self._SelectEventDataOfStorage(
            storage_reader, event_data_filters
        )
        selected_events = None
        if event_tag_filters:
            selected_events = storage_reader.SelectTaggedEvents(event_tag_filters)

        return event_selection.EventSelection(
            selected_event_data,
            events=selected_events,
            timestamp_descriptions=timestamp_descriptions,
        )
