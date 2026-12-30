"""Task attribute container definition."""

import time
import uuid

from acstore.containers import interface
from acstore.containers import manager

from plaso.lib import definitions


class FileItemRange(interface.AttributeContainer):
    """File item range attribute container.

    A range of items of a file, such as the event records of a Windows XML EventLog
    (EVTX) file, that is processed by a separate task. File item ranges are not stored
    in the session store.

    Attributes:
      event_data_stream (EventDataStream): event data stream of the file, which is only
          set for a file item range of a task.
      end_item (int): index of the item after the last item.
      first_item (int): index of the first item.
      parser_name (str): name of the parser to parse the items.
    """

    CONTAINER_TYPE = "file_item_range"

    SCHEMA = {
        "_event_data_stream_identifier": "AttributeContainerIdentifier",
        "end_item": "int",
        "first_item": "int",
        "parser_name": "str",
    }

    _SERIALIZABLE_PROTECTED_ATTRIBUTES = ["_event_data_stream_identifier"]

    def __init__(self, first_item=None, end_item=None, parser_name=None):
        """Initializes a file item range attribute container.

        Args:
          first_item (Optional[int]): index of the first item.
          end_item (Optional[int]): index of the item after the last item.
          parser_name (Optional[str]): name of the parser to parse the items.
        """
        super().__init__()
        self._event_data_stream_identifier = None
        self.end_item = end_item
        self.event_data_stream = None
        self.first_item = first_item
        self.parser_name = parser_name

    def GetEventDataStreamIdentifier(self):
        """Retrieves the identifier of the associated event data stream.

        Returns:
          AttributeContainerIdentifier: event data stream identifier or None when
              not set.
        """
        return self._event_data_stream_identifier

    def SetEventDataStreamIdentifier(self, event_data_stream_identifier):
        """Sets the identifier of the associated event data stream.

        Args:
          event_data_stream_identifier (AttributeContainerIdentifier): event data
              stream identifier.
        """
        self._event_data_stream_identifier = event_data_stream_identifier


class Task(interface.AttributeContainer):
    """Task attribute container.

    A task describes a piece of work for a multi processing worker process
    for example a task to process a path specification or to analyze an event.

    Attributes:
      aborted (bool): True if the task was aborted.
      completion_time (int): time that the task was completed. Contains the
          number of micro seconds since January 1, 1970, 00:00:00 UTC.
      file_entry_type (str): dfVFS type of the file entry the path specification
          is referencing.
      has_retry (bool): deprecated, no longer set. Retained so that task
          containers written by older versions can still be deserialized.
      identifier (str): unique identifier of the task.
      item_range (FileItemRange): range of items of the file to process, where None
          represents that the path specifications are processed as a whole.
      last_processing_time (int): the last time the task was marked as being
          processed as number of milliseconds since January 1, 1970, 00:00:00 UTC.
      local_directory_path_specs (list[dfvfs.PathSpec]): path specifications of
          sub directories that were processed locally by the worker as part of
          the task.
      merge_priority (int): priority used for the task storage file merge, where
          a lower value indicates a higher priority to merge.
      number_of_retries (int): number of retry tasks that were created for the original
          task before this one, where 0 indicates the original task.
      path_specs (list[dfvfs.PathSpec]): path specifications to process.
      session_identifier (str): the identifier of the session the task is part of.
      start_time (int): time that the task was started. Contains the number
          of micro seconds since January 1, 1970, 00:00:00 UTC.
      storage_file_size (int): size of the storage file in bytes.
      storage_format (str): the format the task results are to be stored in.
    """

    CONTAINER_TYPE = "task"

    SCHEMA = {
        "aborted": "bool",
        "completion_time": "int",
        "file_entry_type": "str",
        "has_retry": "bool",
        "identifier": "str",
        "last_processing_time": "int",
        "local_directory_path_specs": "List[dfvfs.PathSpec]",
        "merge_priority": "int",
        "number_of_retries": "int",
        "path_specs": "List[dfvfs.PathSpec]",
        "session_identifier": "str",
        "start_time": "int",
        "storage_file_size": "int",
        "storage_format": "str",
    }

    def __init__(self, session_identifier=None):
        """Initializes a task attribute container.

        Args:
          session_identifier (Optional[str]): identifier of the session the task
              is part of.
        """
        super().__init__()
        self.aborted = False
        self.completion_time = None
        self.file_entry_type = None
        self.has_retry = False
        self.identifier = uuid.uuid4().hex
        self.item_range = None
        self.last_processing_time = None
        self.local_directory_path_specs = []
        self.merge_priority = None
        self.number_of_retries = 0
        self.path_specs = []
        self.session_identifier = session_identifier
        self.start_time = int(time.time() * definitions.MICROSECONDS_PER_SECOND)
        self.storage_file_size = None
        self.storage_format = None

    # This method is necessary for heap sort.
    def __lt__(self, other):
        """Compares if the task attribute container is less than the other.

        Args:
          other (Task): task attribute container to compare to.

        Returns:
          bool: True if the task attribute container is less than the other.
        """
        return self.identifier < other.identifier

    def CreateRetryTask(self):
        """Creates a new task to retry a previously abandoned task.

        The retry task will have a new identifier but most of the attributes
        will be a copy of the previously abandoned task.

        Returns:
          Task: a task to retry a previously abandoned task.
        """
        retry_task = Task(session_identifier=self.session_identifier)
        retry_task.file_entry_type = self.file_entry_type
        retry_task.item_range = self.item_range
        retry_task.merge_priority = self.merge_priority
        retry_task.path_specs = list(self.path_specs)
        retry_task.number_of_retries = self.number_of_retries + 1
        retry_task.storage_file_size = self.storage_file_size
        retry_task.storage_format = self.storage_format

        return retry_task

    def CreateRetryTasks(self):
        """Creates new tasks to retry a previously abandoned task.

        A task that processes multiple path specifications is split into one
        retry task per path specification, so that a path specification that
        causes the worker to fail does not cause the other path specifications
        of the task to fail as well.

        Returns:
          list[Task]: tasks to retry a previously abandoned task.
        """
        if len(self.path_specs) < 2:
            return [self.CreateRetryTask()]

        retry_tasks = []
        for path_spec in self.path_specs:
            retry_task = self.CreateRetryTask()
            retry_task.path_specs = [path_spec]
            retry_tasks.append(retry_task)

        return retry_tasks

    def UpdateProcessingTime(self):
        """Updates the processing time to now."""
        self.last_processing_time = int(
            time.time() * definitions.MICROSECONDS_PER_SECOND
        )


manager.AttributeContainersManager.RegisterAttributeContainers([FileItemRange, Task])
