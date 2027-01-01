"""Storage event selection object."""


class EventSelection:
    """Selection of the events that need to be read from a storage.

    An event is selected if its event data, its timestamp description or the event
    itself is selected.

    Attributes:
      event_data (bytes): value per event data index, which is 0 if the event data is
          not selected.
      events (bytes): value per event index, which is 0 if the event is not selected
          by itself, or None if no events are selected by themselves.
      timestamp_descriptions (set[str]): descriptions of the meaning of the timestamp
          of the events that are selected regardless of their event data.
    """

    def __init__(self, event_data, events=None, timestamp_descriptions=None):
        """Initializes an event selection.

        Args:
          event_data (bytes): value per event data index, which is 0 if the event data
              is not selected.
          events (Optional[bytes]): value per event index, which is 0 if the event is
              not selected by itself.
          timestamp_descriptions (Optional[set[str]]): descriptions of the meaning of
              the timestamp of the events that are selected regardless of their event
              data.
        """
        super().__init__()
        self.event_data = event_data
        self.events = events
        self.timestamp_descriptions = timestamp_descriptions or set()
