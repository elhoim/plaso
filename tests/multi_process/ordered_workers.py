#!/usr/bin/env python3
"""Tests for the pool of worker processes."""

import contextlib
import multiprocessing
import os
import signal
import unittest

from multiprocessing import connection as multiprocessing_connection

from plaso.multi_process import ordered_workers

from tests import test_lib as shared_test_lib


class _FailingStartWorkerPool(ordered_workers.OrderedWorkerPool):
    """Worker pool of which the second worker process cannot be started.

    Attributes:
      started_processes (list[multiprocessing.Process]): processes that were started.
    """

    def __init__(self):
        """Initializes a worker pool."""
        super().__init__(3, None, lambda: None)
        self.started_processes = []

    def _StartWorkerProcess(self, process_name):
        """Starts a worker process.

        Args:
          process_name (str): name of the process.

        Raises:
          OSError: if a worker process was already started.
        """
        if self._processes:
            self.started_processes.extend(self._processes.values())
            raise OSError("Unable to fork")

        super()._StartWorkerProcess(process_name)


class _IncompleteResultWorkerPool(ordered_workers.OrderedWorkerPool):
    """Worker pool of which the worker processes stop while sending a result."""

    def _ProcessWorkItems(self, connection):
        """Processes work items, this is the main function of a worker process.

        Args:
          connection (multiprocessing.Connection): connection to the main process.
        """
        connection.recv()

        # Write the size of a message of 256 bytes, but only a single byte of data.
        os.write(connection.fileno(), b"\x00\x00\x01\x00\x80")
        os._exit(3)  # pylint: disable=protected-access


class _TestConnectionWaiter:
    """Replacement of multiprocessing.connection that records the calls of wait.

    Attributes:
      numbers_of_connections (list[int]): number of connections per call of wait.
    """

    def __init__(self, event):
        """Initializes a connection waiter.

        Args:
          event (multiprocessing.Event): event that is set when there is only a single
              connection to wait for.
        """
        super().__init__()
        self._event = event
        self.numbers_of_connections = []

    # This method replaces multiprocessing.connection.wait hence its name does not
    # follow the style guide.
    def wait(self, connections):  # pylint: disable=invalid-name
        """Waits until a connection is ready.

        Args:
          connections (list[multiprocessing.Connection]): connections.

        Returns:
          list[multiprocessing.Connection]: connections that are ready.
        """
        self.numbers_of_connections.append(len(connections))
        if len(connections) == 1:
            self._event.set()

        return multiprocessing_connection.wait(connections)


@unittest.skipUnless(
    ordered_workers.OrderedWorkerPool.IsSupported(), "worker pool not supported"
)
class OrderedWorkerPoolTest(shared_test_lib.BaseTestCase):
    """Tests for the pool of worker processes."""

    # pylint: disable=protected-access

    # Number of seconds after which a test that waits on another process fails.
    _EVENT_TIMEOUT = 60

    def _ProcessWorkItem(self, work_item):
        """Processes a work item in a worker process.

        Args:
          work_item (tuple[int, int]): number of the work item and number of results.

        Yields:
          tuple[int, int]: work item number and result number.

        Raises:
          ValueError: if the work item number is not supported.
        """
        number, number_of_results = work_item
        if number < 0:
            raise ValueError("Unsupported work item number")

        for result_number in range(number_of_results):
            yield number, result_number

    def _RunWorkItems(self, test_pool, work_items):
        """Runs work items.

        Args:
          test_pool (OrderedWorkerPool): worker pool.
          work_items (list[object]): work items.

        Returns:
          list[object]: results.
        """
        test_pool.Start()
        processes = list(test_pool._processes.values())
        try:
            return list(test_pool.ProcessWorkItems(work_items))
        finally:
            test_pool.Stop()

            self.assertFalse(any(process.is_alive() for process in processes))
            self.assertEqual(test_pool._processes, {})

    def testProcessWorkItems(self):
        """Tests the ProcessWorkItems function."""
        work_items = [(number, number % 13) for number in range(30)]
        expected_results = [
            (number, result_number)
            for number, number_of_results in work_items
            for result_number in range(number_of_results)
        ]
        for number_of_workers in (1, 3):
            test_pool = ordered_workers.OrderedWorkerPool(
                number_of_workers, self._ProcessWorkItem, lambda: None
            )
            self.assertEqual(
                self._RunWorkItems(test_pool, work_items), expected_results
            )

        # Test without work items.
        test_pool = ordered_workers.OrderedWorkerPool(
            2, self._ProcessWorkItem, lambda: None
        )
        self.assertEqual(self._RunWorkItems(test_pool, []), [])

    def testProcessWorkItemsWithDelayedFirstItem(self):
        """Tests the ProcessWorkItems function with a slow first work item."""
        has_result = multiprocessing.get_context("fork").Event()

        def _ProcessWorkItem(number):
            """Processes a work item, the first item waits on a result of the second.

            Args:
              number (int): number of the work item.

            Yields:
              tuple[int, int]: work item number and result number.
            """
            if number == 0:
                yield number, has_result.wait(self._EVENT_TIMEOUT)
                return

            # Return more results than can be buffered.
            for result_number in range(20):
                yield number, result_number
                has_result.set()

        test_pool = ordered_workers.OrderedWorkerPool(2, _ProcessWorkItem, lambda: None)
        expected_results = [(0, True)]
        expected_results.extend((1, result_number) for result_number in range(20))

        self.assertEqual(self._RunWorkItems(test_pool, [0, 1]), expected_results)

    def testProcessWorkItemsWithLimits(self):
        """Tests the limits of the ProcessWorkItems function on what is buffered."""

        def _GetFirstResult(work_items, number_of_results):
            """Retrieves the first result, for which the first work item has to wait.

            The first work item is released when the main process no longer accepts
            results of the other worker process.

            Args:
              work_items (iterator[int]): numbers of the work items.
              number_of_results (int): number of results of the other work items.

            Returns:
              tuple[object, list[int]]: first result and number of connections of
                  every time the main process waited on the worker processes.
            """
            is_released = multiprocessing.get_context("fork").Event()

            def _ProcessWorkItem(number):
                """Processes a work item.

                Args:
                  number (int): number of the work item.

                Yields:
                  tuple[int, int]: work item number and result number.
                """
                if number == 0:
                    yield number, is_released.wait(self._EVENT_TIMEOUT)
                    return

                for result_number in range(number_of_results):
                    yield number, result_number

            test_pool = ordered_workers.OrderedWorkerPool(
                2, _ProcessWorkItem, lambda: None
            )
            connection_waiter = _TestConnectionWaiter(is_released)
            original_connection = ordered_workers.multiprocessing_connection
            ordered_workers.multiprocessing_connection = connection_waiter

            try:
                test_pool.Start()
                first_result = next(test_pool.ProcessWorkItems(work_items))
            finally:
                test_pool.Stop()
                ordered_workers.multiprocessing_connection = original_connection

            return first_result, connection_waiter.numbers_of_connections

        # Test that at most 3 work items per worker process are read.
        work_items = iter(range(50))
        first_result, _ = _GetFirstResult(work_items, 0)
        self.assertEqual(first_result, (0, True))
        self.assertEqual(next(work_items, None), 6)

        # Test that at most 4 results of the second work item are buffered.
        first_result, numbers_of_connections = _GetFirstResult(iter([0, 1]), 20)
        self.assertEqual(first_result, (0, True))
        self.assertEqual(numbers_of_connections, [2, 2, 2, 2, 1])

    def testProcessWorkItemsWithError(self):
        """Tests the ProcessWorkItems function with an error in a worker process."""
        test_pool = ordered_workers.OrderedWorkerPool(
            3, self._ProcessWorkItem, lambda: None
        )
        with self.assertRaisesRegex(RuntimeError, "Unsupported work item number"):
            self._RunWorkItems(test_pool, [(0, 1), (-1, 1), (1, 1)])

    def testProcessWorkItemsWithIncompleteResult(self):
        """Tests the ProcessWorkItems function with an incomplete result."""
        test_pool = _IncompleteResultWorkerPool(1, self._ProcessWorkItem, lambda: None)

        with self.assertRaisesRegex(RuntimeError, "exit code: 3"):
            self._RunWorkItems(test_pool, [(0, 1)])

    def testProcessWorkItemsWithKilledWorker(self):
        """Tests the ProcessWorkItems function with killed worker processes."""

        def _KillProcess(_):
            """Kills the worker process after the first result.

            Yields:
              int: result.
            """
            yield 1
            os.kill(os.getpid(), signal.SIGKILL)

        # Test with a worker process that is killed while it is busy.
        test_pool = ordered_workers.OrderedWorkerPool(2, _KillProcess, lambda: None)
        with self.assertRaisesRegex(RuntimeError, "exit code: -9"):
            self._RunWorkItems(test_pool, [1, 2, 3])

        # Test with a worker process that is killed while it is idle.
        test_pool = ordered_workers.OrderedWorkerPool(
            2, self._ProcessWorkItem, lambda: None
        )
        test_pool.Start()
        processes = list(test_pool._processes.values())
        try:
            os.kill(processes[0].pid, signal.SIGKILL)
            processes[0].join()

            with self.assertRaisesRegex(RuntimeError, "exit code: -9"):
                list(test_pool.ProcessWorkItems([(0, 1)] * 10))
        finally:
            test_pool.Stop()

    def testProcessWorkItemsWithStartError(self):
        """Tests the ProcessWorkItems function with an error in the start function."""

        def _RaiseError():
            """Raises an error.

            Raises:
              OSError: always.
            """
            raise OSError("Unable to open")

        # Test with worker processes that can still be starting.
        test_pool = ordered_workers.OrderedWorkerPool(
            2, self._ProcessWorkItem, _RaiseError
        )
        with self.assertRaisesRegex(RuntimeError, "Unable to open"):
            self._RunWorkItems(test_pool, [(0, 1)] * 10)

        # Test with worker processes that have stopped.
        test_pool = ordered_workers.OrderedWorkerPool(
            2, self._ProcessWorkItem, _RaiseError
        )
        test_pool.Start()
        try:
            for process in test_pool._processes.values():
                process.join()

            with self.assertRaisesRegex(RuntimeError, "Unable to open"):
                list(test_pool.ProcessWorkItems([(0, 1)] * 10))
        finally:
            test_pool.Stop()

    def testProcessWorkItemsWithKilledMainProcess(self):
        """Tests that worker processes stop when the main process is killed."""
        multiprocessing_context = multiprocessing.get_context("fork")

        # The write end of the pipe is inherited by the worker processes, hence the
        # end of the file is only reached when all of them have stopped.
        read_connection, write_connection = multiprocessing_context.Pipe(duplex=False)

        def _RunMainProcess():
            """Starts worker processes and kills the process that started them."""
            test_pool = ordered_workers.OrderedWorkerPool(
                2, self._ProcessWorkItem, lambda: write_connection.send(os.getpid())
            )
            test_pool.Start()
            os.kill(os.getpid(), signal.SIGKILL)

        process = multiprocessing_context.Process(target=_RunMainProcess)
        process.start()
        write_connection.close()

        process_identifiers = []
        has_stopped = False
        try:
            process.join()

            while not has_stopped and read_connection.poll(self._EVENT_TIMEOUT):
                try:
                    process_identifiers.append(read_connection.recv())
                except EOFError:
                    has_stopped = True
        finally:
            read_connection.close()

            if not has_stopped:
                for process_identifier in process_identifiers:
                    with contextlib.suppress(ProcessLookupError):
                        os.kill(process_identifier, signal.SIGKILL)

        self.assertEqual(process.exitcode, -signal.SIGKILL)
        self.assertEqual(len(process_identifiers), 2)
        self.assertTrue(has_stopped)

    def testStartWithError(self):
        """Tests the Start function when a worker process cannot be started."""
        test_pool = _FailingStartWorkerPool()

        with self.assertRaisesRegex(OSError, "Unable to fork"):
            test_pool.Start()

        self.assertEqual(len(test_pool.started_processes), 1)
        self.assertFalse(test_pool.started_processes[0].is_alive())
        self.assertEqual(test_pool._connections, [])
        self.assertEqual(test_pool._processes, {})


if __name__ == "__main__":
    unittest.main()
