"""Classes to assist in merging attribute containers of tasks."""

from plaso.containers import analysis_results
from plaso.containers import artifacts
from plaso.containers import counts
from plaso.containers import event_sources
from plaso.containers import events
from plaso.containers import reports
from plaso.containers import tasks
from plaso.containers import warnings


class BaseTaskMergeHelper:
    """Interface of helper for merging task related attribute containers.

    Attributes:
      task_identifier (str): identifier of the task that is merged.
    """

    _CONTAINER_TYPES = ()

    def __init__(self, task_storage_reader, task_identifier):
        """Initialize a helper for merging task related attribute containers.

        Args:
          task_storage_reader (StorageReader): task storage reader.
          task_identifier (str): identifier of the task that is merged.
        """
        super().__init__()
        self._container_identifier_mappings = {}
        self._generator = self._GetAttributeContainers(task_storage_reader)
        self._task_storage_reader = task_storage_reader

        self.fully_merged = False
        self.task_identifier = task_identifier

    def _GetAttributeContainers(self, task_storage_reader):
        """Retrieves attribute containers to merge.

        Args:
          task_storage_reader (StorageReader): task storage reader.

        Yields:
          AttributeContainer: attribute container.
        """
        for container_type in self._CONTAINER_TYPES:
            yield from task_storage_reader.GetAttributeContainers(container_type)

        self.fully_merged = True

    def Close(self):
        """Closes the task storage reader."""
        self._task_storage_reader.Close()
        self._task_storage_reader = None

    def GetAttributeContainer(self):
        """Retrieves an attribute container to merge.

        Returns:
          AttributeContainer: attribute container or None if not available.
        """
        try:
            container = next(self._generator)
        except StopIteration:
            container = None

        return container

    def GetAttributeContainerIdentifier(self, lookup_key):
        """Retrieves an attribute container.

        Args:
          lookup_key (str): lookup key that identifies the attribute container.

        Returns:
          AttributeContainerIdentifier: attribute container identifier that maps
              to the lookup key or None if not available.
        """
        return self._container_identifier_mappings.get(lookup_key)

    def SetAttributeContainerIdentifier(self, lookup_key, identifier):
        """Sets an attribute container.

        Args:
          lookup_key (str): lookup key that identifies the attribute container.
          identifier (AttributeContainerIdentifier): attribute container identifier.
        """
        self._container_identifier_mappings[lookup_key] = identifier


class AnalysisTaskMergeHelper(BaseTaskMergeHelper):
    """Assists in merging attribute containers of an analysis task."""

    # Container types produced by the analysis worker processes that need to be
    # merged. Note that some container types reference other container types and
    # therefore container types that are referenced, must be defined before
    # container types that reference them.

    _CONTAINER_TYPES = (
        events.EventTag.CONTAINER_TYPE,
        reports.AnalysisReport.CONTAINER_TYPE,
        warnings.AnalysisWarning.CONTAINER_TYPE,
        analysis_results.BrowserSearchAnalysisResult.CONTAINER_TYPE,
        analysis_results.ChromeExtensionAnalysisResult.CONTAINER_TYPE,
    )


class ExtractionTaskMergeHelper(BaseTaskMergeHelper):
    """Assists in merging attribute containers of an extraction task."""

    # Container types produced by the extraction worker processes that need to be
    # merged. Note that some container types reference other container types and
    # therefore container types that are referenced, must be defined before
    # container types that reference them.

    _CONTAINER_TYPES = (
        event_sources.EventSource.CONTAINER_TYPE,
        events.EventDataStream.CONTAINER_TYPE,
        # The date-less log helper is needed to generate event from the event
        # data by the timeliner and therefore needs to be merged before event
        # data containers.
        events.DateLessLogHelper.CONTAINER_TYPE,
        events.EventData.CONTAINER_TYPE,
        warnings.ExtractionWarning.CONTAINER_TYPE,
        warnings.RecoveryWarning.CONTAINER_TYPE,
        artifacts.WindowsEventLogMessageFileArtifact.CONTAINER_TYPE,
        artifacts.WindowsEventLogMessageTableArtifact.CONTAINER_TYPE,
        artifacts.WindowsEventLogMessageStringArtifact.CONTAINER_TYPE,
        artifacts.WindowsWevtTemplateEvent.CONTAINER_TYPE,
    )


class TimelinedExtractionTaskMergeHelper(ExtractionTaskMergeHelper):
    """Assists in merging attribute containers of a timelined extraction task.

    The extraction worker process already generated the events of the event data. Event
    data, events and event tags are merged by the event data merger.

    Attributes:
      event_data_merger (EventDataMerger): event data merger or None if not set.
    """

    _CONTAINER_TYPES = (
        event_sources.EventSource.CONTAINER_TYPE,
        events.EventDataStream.CONTAINER_TYPE,
        events.DateLessLogHelper.CONTAINER_TYPE,
        tasks.FileItemRange.CONTAINER_TYPE,
        warnings.ExtractionWarning.CONTAINER_TYPE,
        warnings.RecoveryWarning.CONTAINER_TYPE,
        warnings.TimeliningWarning.CONTAINER_TYPE,
        artifacts.WindowsEventLogMessageFileArtifact.CONTAINER_TYPE,
        artifacts.WindowsEventLogMessageTableArtifact.CONTAINER_TYPE,
        artifacts.WindowsEventLogMessageStringArtifact.CONTAINER_TYPE,
        artifacts.WindowsWevtTemplateEvent.CONTAINER_TYPE,
    )

    _EVENT_COUNT_CONTAINER_TYPES = (
        counts.DataTypeCount.CONTAINER_TYPE,
        counts.EventLabelCount.CONTAINER_TYPE,
        counts.ParserCount.CONTAINER_TYPE,
    )

    def __init__(self, task_storage_reader, task_identifier):
        """Initialize a helper for merging task related attribute containers.

        Args:
          task_storage_reader (StorageReader): task storage reader.
          task_identifier (str): identifier of the task that is merged.
        """
        super().__init__(task_storage_reader, task_identifier)
        self.event_data_merger = None

    def CreateEventDataMerger(self, storage_writer):
        """Creates the event data merger.

        This method needs to be called after the event data streams were merged.

        Args:
          storage_writer (StorageWriter): storage writer to merge into.
        """
        event_data_stream_numbers = {}
        for lookup_key, identifier in self._container_identifier_mappings.items():
            container_type, _, sequence_number = lookup_key.partition(".")
            if container_type == events.EventDataStream.CONTAINER_TYPE:
                sequence_number = int(sequence_number, 10)
                event_data_stream_numbers[sequence_number] = identifier.sequence_number

        self.event_data_merger = storage_writer.CreateEventDataMerger(
            self._task_storage_reader, event_data_stream_numbers
        )

    def GetEventCounts(self):
        """Retrieves the event counts of the task.

        Yields:
          AttributeContainer: data type, event label or parser count.
        """
        for container_type in self._EVENT_COUNT_CONTAINER_TYPES:
            yield from self._task_storage_reader.GetAttributeContainers(container_type)
