"""The storage reader."""

import collections

from plaso.containers import events
from plaso.containers import sessions
from plaso.storage import logger


class StorageReader:
    """Storage reader interface."""

    _CONTAINER_TYPE_SESSION = sessions.Session.CONTAINER_TYPE
    _CONTAINER_TYPE_EVENT_TAG = events.EventTag.CONTAINER_TYPE

    # Value to indicate the storage reader supports selecting events.
    SUPPORTS_EVENT_SELECTION = False

    def __init__(self):
        """Initializes a storage reader."""
        super().__init__()
        self._path = None
        self._serializers_profiler = None
        self._storage_profiler = None
        self._store = None

    @property
    def path(self):
        """str: path of the storage file or None if not available."""
        return self._path

    def __enter__(self):
        """Make usable with "with" statement."""
        return self

    # pylint: disable=unused-argument
    def __exit__(self, exception_type, value, traceback):
        """Make usable with "with" statement."""
        self.Close()

    def Close(self):
        """Closes the storage reader."""
        if self._store:
            try:
                self._store.Close()
            finally:
                self._store = None

    def GetAttributeContainerByIdentifier(self, container_type, identifier):
        """Retrieves a specific type of container with a specific identifier.

        Args:
          container_type (str): container type.
          identifier (AttributeContainerIdentifier): attribute container identifier.

        Returns:
          AttributeContainer: attribute container or None if not available.
        """
        return self._store.GetAttributeContainerByIdentifier(container_type, identifier)

    def GetAttributeContainerByIndex(self, container_type, index):
        """Retrieves a specific attribute container.

        Args:
          container_type (str): attribute container type.
          index (int): attribute container index.

        Returns:
          AttributeContainer: attribute container or None if not available.
        """
        return self._store.GetAttributeContainerByIndex(container_type, index)

    def GetAttributeContainers(self, container_type, filter_expression=None):
        """Retrieves a specific type of attribute containers.

        Args:
          container_type (str): attribute container type.
          filter_expression (Optional[str]): expression to filter the resulting
              attribute containers by.

        Returns:
          generator(AttributeContainers): attribute container generator.
        """
        return self._store.GetAttributeContainers(
            container_type, filter_expression=filter_expression
        )

    def GetDataTypesCounter(self):
        """Retrieves the data types counter.

        Returns:
          collections.Counter: Data types counter.
        """
        if not self.HasAttributeContainers("data_type_count"):
            data_type_dict = {}
        else:
            data_type_dict = {
                data_type_count.name: data_type_count
                for data_type_count in self.GetAttributeContainers("data_type_count")
            }

        return collections.Counter(data_type_dict)

    def GetEventLabelsCounter(self):
        """Retrieves the event labels counter.

        Returns:
          collections.Counter: Data types counter.
        """
        if not self.HasAttributeContainers("event_label_count"):
            event_labels_dict = {}
        else:
            event_labels_dict = {
                event_label_count.label: event_label_count
                for event_label_count in self.GetAttributeContainers(
                    "event_label_count"
                )
            }

        return collections.Counter(event_labels_dict)

    def GetEventTagByEventIdentifier(self, event_identifier):
        """Retrieves the event tag of a specific event.

        Args:
          event_identifier (AttributeContainerIdentifier): event attribute
              container identifier.

        Returns:
          EventTag: event tag or None if the event has no event tag.
        """
        lookup_key = event_identifier.CopyToString()

        event_tags = list(
            self.GetAttributeContainers(
                self._CONTAINER_TYPE_EVENT_TAG,
                filter_expression=f'_event_identifier == "{lookup_key:s}"',
            )
        )
        if not event_tags:
            return None

        if len(event_tags) > 1:
            logger.warning("More than 1 event tag returned.")

        return event_tags[0]

    def GetFormatVersion(self):
        """Retrieves the format version of the underlying storage file.

        Returns:
          int: the format version.
        """
        return self._store.format_version

    def GetNumberOfAttributeContainers(self, container_type):
        """Retrieves the number of a specific type of attribute containers.

        Args:
          container_type (str): attribute container type.

        Returns:
          int: the number of containers of a specified type.
        """
        return self._store.GetNumberOfAttributeContainers(container_type)

    def GetNumberOfEventsInTimeRange(self, time_range):
        """Retrieves the number of events that fall in a specific period.

        Note that this is only supported if SUPPORTS_EVENT_SELECTION is True.

        Args:
          time_range (TimeRange): time range.

        Returns:
          int: number of events.
        """
        return self._store.GetNumberOfEventsInTimeRange(time_range)

    def GetParsersCounter(self):
        """Retrieves the parsers counter.

        Returns:
          collections.Counter: Parsers counter.
        """
        if not self.HasAttributeContainers("parser_count"):
            parser_dict = {}
        else:
            parser_dict = {
                parser_count.name: parser_count
                for parser_count in self.GetAttributeContainers("parser_count")
            }

        return collections.Counter(parser_dict)

    def GetSerializationFormat(self):
        """Retrieves the serialization format of the underlying storage file.

        Returns:
          str: the serialization format.
        """
        return self._store.serialization_format

    def GetSessions(self):
        """Retrieves the sessions.

        Yields:
          Session: session attribute container.
        """
        yield from self.GetAttributeContainers(self._CONTAINER_TYPE_SESSION)

    def GetSortedEvents(self, time_range=None, selection=None):
        """Retrieves the events in increasing chronological order.

        This includes all events written to the storage including those pending
        being flushed (written) to the storage.

        Args:
          time_range (Optional[TimeRange]): time range used to filter events
              that fall in a specific period.
          selection (Optional[EventSelection]): selection of the events to retrieve.
              Note that this is only supported if SUPPORTS_EVENT_SELECTION is True.

        Returns:
          generator(EventObject): event generator.
        """
        if not selection:
            return self._store.GetSortedEvents(time_range=time_range)

        return self._store.GetSortedEvents(time_range=time_range, selection=selection)

    def HasAttributeContainers(self, container_type):
        """Determines if a store contains a specific type of attribute container.

        Args:
          container_type (str): attribute container type.

        Returns:
          bool: True if the store contains the specified type of attribute
              containers.
        """
        return self._store.HasAttributeContainers(container_type)

    # pylint: disable=unused-argument
    def PrefetchAttributeContainers(self, container_type, identifiers):
        """Reads specific attribute containers into the read cache.

        Prefetching is an optimization, storage readers that do not support it
        ignore the request.

        Args:
          container_type (str): attribute container type.
          identifiers (list[AttributeContainerIdentifier]): attribute container
              identifiers.
        """
        return

    def SelectContextOfEvents(self, selection, number_of_events):
        """Selects events and those before and after them in chronological order.

        Note that this is only supported if SUPPORTS_EVENT_SELECTION is True.

        Args:
          selection (EventSelection): event selection.
          number_of_events (int): number of events to select before and after every
              event of the event selection.

        Returns:
          EventSelection: event selection with the events selected by themselves.
        """
        return self._store.SelectContextOfEvents(selection, number_of_events)

    def SelectEventData(self, event_filters, first_index=0, number_of_indexes=None):
        """Selects the event data of which events can match at least one filter.

        Note that this is only supported if SUPPORTS_EVENT_SELECTION is True.

        Args:
          event_filters (list[EventObjectFilter|Filter]): event filters.
          first_index (Optional[int]): index of the first event data to check.
          number_of_indexes (Optional[int]): number of event data indexes to check or
              None to check up to the last event data.

        Returns:
          bytearray: value per event data index, starting with the first index, which
              is 0 if no event of the event data matches one of the event filters.
        """
        return self._store.SelectEventData(
            event_filters, first_index=first_index, number_of_indexes=number_of_indexes
        )

    def SelectTaggedEvents(self, event_filters):
        """Selects the events with an event tag that can match at least one filter.

        Note that this is only supported if SUPPORTS_EVENT_SELECTION is True.

        Args:
          event_filters (list[EventObjectFilter|Filter]): event filters.

        Returns:
          bytearray: value per event index, which is 0 if the event has no event tag
              with labels that can match one of the event filters.
        """
        return self._store.SelectTaggedEvents(event_filters)

    def SetSerializersProfiler(self, serializers_profiler):
        """Sets the serializers profiler.

        Args:
          serializers_profiler (SerializersProfiler): serializers profiler.
        """
        self._serializers_profiler = serializers_profiler
        if self._store:
            self._store.SetSerializersProfiler(serializers_profiler)

    def SetStorageProfiler(self, storage_profiler):
        """Sets the storage profiler.

        Args:
          storage_profiler (StorageProfiler): storage profiler.
        """
        self._storage_profiler = storage_profiler
        if self._store:
            self._store.SetStorageProfiler(storage_profiler)
