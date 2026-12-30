#!/usr/bin/env python3
"""Tests for the tasks attribute containers."""

import unittest
import uuid

from plaso.containers import events
from plaso.containers import tasks

from tests import test_lib as shared_test_lib


class FileItemRangeTest(shared_test_lib.BaseTestCase):
    """Tests for the file item range attribute container."""

    def testGetAttributeNames(self):
        """Tests the GetAttributeNames function."""
        attribute_container = tasks.FileItemRange()

        expected_attribute_names = [
            "_event_data_stream_identifier",
            "end_item",
            "event_data_stream",
            "first_item",
            "parser_name",
        ]

        attribute_names = sorted(attribute_container.GetAttributeNames())

        self.assertEqual(attribute_names, expected_attribute_names)

    def testGetEventDataStreamIdentifier(self):
        """Tests the GetEventDataStreamIdentifier function."""
        attribute_container = tasks.FileItemRange()

        identifier = attribute_container.GetEventDataStreamIdentifier()
        self.assertIsNone(identifier)

    def testSetEventDataStreamIdentifier(self):
        """Tests the SetEventDataStreamIdentifier function."""
        attribute_container = tasks.FileItemRange()

        event_data_stream_identifier = events.EventDataStream().GetIdentifier()
        attribute_container.SetEventDataStreamIdentifier(event_data_stream_identifier)

        identifier = attribute_container.GetEventDataStreamIdentifier()
        self.assertIs(identifier, event_data_stream_identifier)


class TaskTest(shared_test_lib.BaseTestCase):
    """Tests for the task attribute container."""

    def testGetAttributeNames(self):
        """Tests the GetAttributeNames function."""
        session_identifier = f"{uuid.uuid4().hex:s}"
        attribute_container = tasks.Task(session_identifier=session_identifier)

        self.assertIsNotNone(attribute_container.identifier)
        self.assertIsNotNone(attribute_container.start_time)
        self.assertIsNone(attribute_container.completion_time)

        expected_attribute_names = [
            "aborted",
            "completion_time",
            "file_entry_type",
            "has_retry",
            "identifier",
            "item_range",
            "last_processing_time",
            "local_directory_path_specs",
            "merge_priority",
            "number_of_retries",
            "path_specs",
            "session_identifier",
            "start_time",
            "storage_file_size",
            "storage_format",
        ]

        attribute_names = sorted(attribute_container.GetAttributeNames())

        self.assertEqual(attribute_names, expected_attribute_names)

    def testCreateRetryTask(self):
        """Tests the CreateRetryTask function."""
        session_identifier = f"{uuid.uuid4().hex:s}"
        task = tasks.Task(session_identifier=session_identifier)
        task.item_range = tasks.FileItemRange(first_item=5, end_item=10)
        task.path_specs = ["test_path_spec", "test_path_spec2"]
        task.local_directory_path_specs = ["local_dir_path_spec"]

        retry_task = task.CreateRetryTask()
        self.assertIs(retry_task.item_range, task.item_range)
        self.assertNotEqual(retry_task.identifier, task.identifier)
        self.assertEqual(retry_task.local_directory_path_specs, [])
        self.assertEqual(retry_task.number_of_retries, task.number_of_retries + 1)
        self.assertEqual(retry_task.path_specs, task.path_specs)
        self.assertIsNot(retry_task.path_specs, task.path_specs)

    def testCreateRetryTasks(self):
        """Tests the CreateRetryTasks function."""
        session_identifier = f"{uuid.uuid4().hex:s}"
        task = tasks.Task(session_identifier=session_identifier)

        retry_tasks = task.CreateRetryTasks()
        self.assertEqual(len(retry_tasks), 1)
        self.assertEqual(retry_tasks[0].path_specs, [])

        task.path_specs = ["test_path_spec"]

        retry_tasks = task.CreateRetryTasks()
        self.assertEqual(len(retry_tasks), 1)
        self.assertEqual(retry_tasks[0].path_specs, ["test_path_spec"])

        task.path_specs = ["test_path_spec", "test_path_spec2"]

        retry_tasks = task.CreateRetryTasks()
        self.assertEqual(len(retry_tasks), 2)

        retry_task_identifiers = set()
        for retry_task, path_spec in zip(retry_tasks, task.path_specs):
            self.assertNotEqual(retry_task.identifier, task.identifier)
            self.assertEqual(retry_task.number_of_retries, task.number_of_retries + 1)
            self.assertEqual(retry_task.path_specs, [path_spec])
            retry_task_identifiers.add(retry_task.identifier)

        self.assertEqual(len(retry_task_identifiers), 2)

    def testUpdateProcessingTime(self):
        """Tests the UpdateProcessingTime function."""
        session_identifier = f"{uuid.uuid4().hex:s}"
        task = tasks.Task(session_identifier=session_identifier)

        self.assertIsNone(task.last_processing_time)

        task.UpdateProcessingTime()
        self.assertIsNotNone(task.last_processing_time)


if __name__ == "__main__":
    unittest.main()
