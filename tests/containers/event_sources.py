#!/usr/bin/env python3
"""Tests for the event source attribute containers."""

import unittest

from dfvfs.path import fake_path_spec

from plaso.containers import event_sources

from tests import test_lib as shared_test_lib


class EventSourceTest(shared_test_lib.BaseTestCase):
    """Tests for the event source attribute container."""

    def testGetAttributeNames(self):
        """Tests the GetAttributeNames function."""
        attribute_container = event_sources.EventSource()

        expected_attribute_names = ["data_type", "file_entry_type", "path_spec"]

        attribute_names = sorted(attribute_container.GetAttributeNames())

        self.assertEqual(attribute_names, expected_attribute_names)

    def testLessThan(self):
        """Tests that event sources sort by their path specification."""
        first_event_source = event_sources.EventSource(
            path_spec=fake_path_spec.FakePathSpec(location="/a")
        )
        second_event_source = event_sources.EventSource(
            path_spec=fake_path_spec.FakePathSpec(location="/b")
        )

        self.assertTrue(first_event_source < second_event_source)
        self.assertFalse(second_event_source < first_event_source)


if __name__ == "__main__":
    unittest.main()
