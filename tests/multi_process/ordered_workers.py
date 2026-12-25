#!/usr/bin/env python3
"""Tests for the pool of worker processes."""

import os
import time
import unittest

from plaso.multi_process import ordered_workers

from tests import test_lib as shared_test_lib


@unittest.skipUnless(
    ordered_workers.OrderedWorkerPool.IsSupported(), "worker pool not supported"
)
class OrderedWorkerPoolTest(shared_test_lib.BaseTestCase):
    """Tests for the pool of worker processes."""

    # pylint: disable=protected-access

    def _ProcessWorkItem(self, work_item):
        """Processes a work item in a worker process.

        Args:
          work_item (tuple[int, int, float]): number, number of results and delay in
              seconds.

        Yields:
          tuple[int, int]: work item number and result number.

        Raises:
          ValueError: if the work item number is not supported.
        """
        number, number_of_results, delay = work_item
        if number < 0:
            raise ValueError("Unsupported work item number")

        time.sleep(delay)

        for result_number in range(number_of_results):
            yield number, result_number

    def _RunWorkItems(self, work_items, number_of_workers=3):
        """Runs work items.

        Args:
          work_items (list[tuple[int, int, float]]): work items.
          number_of_workers (Optional[int]): number of worker processes.

        Returns:
          list[tuple[int, int]]: results.
        """
        test_pool = ordered_workers.OrderedWorkerPool(
            number_of_workers, self._ProcessWorkItem, lambda: None
        )
        test_pool.Start()
        try:
            return list(test_pool.ProcessWorkItems(work_items))
        finally:
            test_pool.Stop()

    def testProcessWorkItems(self):
        """Tests the ProcessWorkItems function."""
        # Test without work items.
        self.assertEqual(self._RunWorkItems([]), [])

        # Test that results are in order when the first work item is the slowest and
        # when there are more results than can be buffered.
        work_items = [(0, 20, 0.2)]
        work_items.extend((number, number % 13, 0.0) for number in range(1, 30))

        expected_results = [
            (number, result_number)
            for number, number_of_results, _ in work_items
            for result_number in range(number_of_results)
        ]
        self.assertEqual(self._RunWorkItems(work_items), expected_results)
        self.assertEqual(
            self._RunWorkItems(work_items, number_of_workers=1), expected_results
        )

    def testProcessWorkItemsWithError(self):
        """Tests the ProcessWorkItems function with an error in a worker process."""
        with self.assertRaisesRegex(RuntimeError, "Unsupported work item number"):
            self._RunWorkItems([(0, 1, 0.0), (-1, 1, 0.0), (1, 1, 0.0)])

    def testProcessWorkItemsWithStoppedWorker(self):
        """Tests the ProcessWorkItems function with a worker process that stops."""
        test_pool = ordered_workers.OrderedWorkerPool(
            1, lambda _: os._exit(1), lambda: None
        )
        test_pool.Start()
        try:
            with self.assertRaisesRegex(RuntimeError, "stopped unexpectedly"):
                list(test_pool.ProcessWorkItems([1]))
        finally:
            test_pool.Stop()

        self.assertEqual(test_pool._processes, {})


if __name__ == "__main__":
    unittest.main()
