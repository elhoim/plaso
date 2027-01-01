"""Storage event selection object."""


class EventSelection:
    """Selection of the events that need to be read from a storage.

    An event is selected if its event data or its timestamp description is selected.

    Attributes:
      event_data (bytes): value per event data index, which is 0 if the event data is
          not selected.
      timestamp_descriptions (set[str]): descriptions of the meaning of the timestamp
          of the events that are selected regardless of their event data.
    """

    def __init__(self, event_data, timestamp_descriptions=None):
        """Initializes an event selection.

        Args:
          event_data (bytes): value per event data index, which is 0 if the event data
              is not selected.
          timestamp_descriptions (Optional[set[str]]): descriptions of the meaning of
              the timestamp of the events that are selected regardless of their event
              data.
        """
        super().__init__()
        self.event_data = event_data
        self.timestamp_descriptions = timestamp_descriptions or set()
