"""Pool of worker processes that returns results in the order of the work items."""

import collections
import multiprocessing
import signal
import sys
import traceback

from multiprocessing import connection as multiprocessing_connection


class OrderedWorkerPool:
    """Pool of forked worker processes that returns results in order.

    The worker processes are forked, so that they can use the state of the main process,
    such as an opened output module, without serializing it. Results of work items that
    are not next in order are only buffered up to a maximum, after which the worker
    process has to wait.
    """

    # Maximum number of results to buffer per work item that is not next in order.
    _MAXIMUM_BUFFERED_RESULTS = 4

    # Maximum number of work items, per worker process, that are in progress or
    # have buffered results.
    _MAXIMUM_WORK_ITEMS_PER_WORKER = 3

    _PROCESS_JOIN_TIMEOUT = 5.0

    def __init__(self, number_of_workers, process_function, start_function):
        """Initializes an ordered worker pool.

        Args:
          number_of_workers (int): number of worker processes.
          process_function (function): function that is called in a worker process
              with a work item and that yields results.
          start_function (function): function that is called once in every worker
              process, before processing work items.
        """
        super().__init__()
        self._connections = []
        self._number_of_workers = number_of_workers
        self._process_function = process_function
        self._processes = {}
        self._start_function = start_function

    @classmethod
    def IsSupported(cls):
        """Determines if the pool is supported on the current platform.

        Returns:
          bool: True if the pool is supported.
        """
        # Note that fork is available but not considered safe on MacOS.
        return sys.platform.startswith("linux")

    def _ProcessWorkItems(self, connection):
        """Processes work items, this is the main function of a worker process.

        Args:
          connection (multiprocessing.Connection): connection to the main process.
        """
        # An interrupt is handled by the main process.
        signal.signal(signal.SIGINT, signal.SIG_IGN)

        # Close the connections inherited from the main process, otherwise other
        # worker processes will not notice when the main process has stopped.
        for parent_connection in self._connections:
            parent_connection.close()

        try:
            self._start_function()

            while True:
                work_item = connection.recv()
                for result in self._process_function(work_item):
                    connection.send((result, False, None))

                connection.send((None, True, None))

        except (BrokenPipeError, ConnectionResetError, EOFError):
            # The main process has stopped.
            pass

        # All exceptions need to be passed to the main process.
        except Exception:  # pylint: disable=broad-except
            error = traceback.format_exc()

            try:
                connection.send((None, True, error))
            except (BrokenPipeError, ConnectionResetError):
                # The main process has stopped.
                pass

    def _RaiseWorkerError(self, connection):
        """Raises an error for a worker process that has failed or stopped.

        Args:
          connection (multiprocessing.Connection): connection to the worker process.

        Raises:
          RuntimeError: always, with the error of the worker process if available.
        """
        error = None

        # Note that a connection reset is reported before results that were sent by
        # the worker process, hence try to read the error a second time.
        for _ in range(2):
            try:
                _, _, error = connection.recv()
                break
            except EOFError:
                break
            except OSError:
                continue

        if error:
            raise RuntimeError(f"Worker process failed with error: {error:s}")

        process = self._processes[connection]
        process.join(timeout=self._PROCESS_JOIN_TIMEOUT)

        raise RuntimeError(
            f"Worker process: {process.name:s} (PID: {process.pid:d}) stopped "
            f"unexpectedly with exit code: {process.exitcode!s}."
        )

    def _StartWorkerProcess(self, process_name):
        """Starts a worker process.

        Args:
          process_name (str): name of the process.

        Raises:
          OSError: if the worker process cannot be started.
        """
        # Note that fork is no longer the default start method as of Python 3.14.
        multiprocessing_context = multiprocessing.get_context("fork")

        connection, worker_connection = multiprocessing_context.Pipe()
        self._connections.append(connection)

        try:
            process = multiprocessing_context.Process(
                args=(worker_connection,),
                daemon=True,
                name=process_name,
                target=self._ProcessWorkItems,
            )
            process.start()
        finally:
            worker_connection.close()

        self._processes[connection] = process

    def ProcessWorkItems(self, work_items):
        """Processes work items.

        Args:
          work_items (iterator[object]): work items, which cannot be None.

        Yields:
          object: results in the order of the work items.

        Raises:
          RuntimeError: if a work item could not be processed.
        """
        # Results and completion status per work item, in order of the work items.
        pending_work_items = collections.deque()
        maximum_work_items = (
            self._MAXIMUM_WORK_ITEMS_PER_WORKER * self._number_of_workers
        )
        idle_connections = list(self._connections)
        busy_connections = {}

        work_items = iter(work_items)
        has_work_items = True

        while has_work_items or pending_work_items:
            while (
                has_work_items
                and idle_connections
                and len(pending_work_items) < maximum_work_items
            ):
                work_item = next(work_items, None)
                if work_item is None:
                    has_work_items = False
                    break

                connection = idle_connections.pop()
                try:
                    connection.send(work_item)
                except (BrokenPipeError, ConnectionResetError):
                    # Note that a broken pipe error must not be passed to the caller,
                    # since it also indicates that stdout was closed.
                    self._RaiseWorkerError(connection)

                pending_work_item = {"is_complete": False, "results": []}
                busy_connections[connection] = pending_work_item
                pending_work_items.append(pending_work_item)

            if not pending_work_items:
                break

            next_work_item = pending_work_items[0]
            if next_work_item["results"] or next_work_item["is_complete"]:
                results = next_work_item["results"]
                next_work_item["results"] = []
                if next_work_item["is_complete"]:
                    pending_work_items.popleft()

                yield from results
                continue

            # Note that the next work item never has buffered results here, hence
            # there always is a connection to wait for.
            for connection in multiprocessing_connection.wait(
                [
                    connection
                    for connection, work_item in busy_connections.items()
                    if len(work_item["results"]) < self._MAXIMUM_BUFFERED_RESULTS
                ]
            ):
                try:
                    result, is_complete, error = connection.recv()
                except (EOFError, OSError):
                    # Note that an OSError is also raised if the worker process stopped
                    # while it was sending a result.
                    self._RaiseWorkerError(connection)

                if error:
                    raise RuntimeError(f"Worker process failed with error: {error:s}")

                if is_complete:
                    work_item = busy_connections.pop(connection)
                    work_item["is_complete"] = True
                    idle_connections.append(connection)
                else:
                    busy_connections[connection]["results"].append(result)

    def Start(self):
        """Starts the worker processes.

        Raises:
          OSError: if a worker process cannot be started, in which case the worker
              processes that were started are stopped.
        """
        is_started = False
        try:
            for worker_number in range(self._number_of_workers):
                self._StartWorkerProcess(f"Worker_{worker_number:02d}")

            is_started = True

        finally:
            if not is_started:
                self.Stop()

    def Stop(self):
        """Stops the worker processes."""
        for connection in self._connections:
            connection.close()

        for process in self._processes.values():
            process.terminate()

        for process in self._processes.values():
            process.join(timeout=self._PROCESS_JOIN_TIMEOUT)
            if process.is_alive():
                process.kill()
                process.join()

        self._connections = []
        self._processes = {}
