#!/usr/bin/env python3
"""Tests for the event object filter."""

import unittest

from plaso.containers import events
from plaso.filters import event_filter
from plaso.lib import errors
from plaso.serializer import json_serializer

from tests.filters import test_lib


class EventObjectFilterTest(test_lib.FilterTestCase):
    """Tests for the event object filter."""

    def testCanMatch(self):
        """Tests the CanMatch function."""
        test_filter = event_filter.EventObjectFilter()
        self.assertTrue(test_filter.CanMatch("test:a"))

        test_filter.CompileFilter(
            'data_type is "test:a" and (value is 5 or value contains "Test")'
        )
        self.assertTrue(test_filter.CanMatch("test:a"))
        self.assertFalse(test_filter.CanMatch("test:b"))
        self.assertTrue(test_filter.CanMatch("test:a", b'{"value": 5}'))
        self.assertTrue(test_filter.CanMatch("test:a", b'{"value": "a test"}'))
        self.assertFalse(test_filter.CanMatch("test:a", b'{"value": 6}'))

    def testCanMatchOfMatchingEvents(self):
        """Tests that the CanMatch function returns True for events that match."""
        event = events.EventObject()
        event.timestamp = 5134324321
        event.timestamp_desc = "Creation Time"

        event_data = events.EventData(data_type="test:event")
        event_data.boolean_value = True
        event_data.path_value = "/Users/Zoë/a\\b/file.txt"
        event_data.escaped_value = 'C:\\Users\\"Zoë"\ttab\U0001f600'
        event_data.float_value = 5.0
        event_data.integer_value = 7036
        event_data.large_value = 10**18
        event_data.list_value = ["One", "Two", 3]

        event_data_stream = events.EventDataStream()
        event_data_stream.md5_hash = "e3f0347f8b369ac49ef15afbd34af155"

        event_tag = events.EventTag()
        event_tag.AddLabel("browser_search")

        serializer = json_serializer.JSONAttributeContainerSerializer
        serialized_data = serializer.WriteSerialized(event_data).encode("utf-8")

        number_of_matches = 0
        for operand in (
            "boolean_value",
            "data_type",
            "escaped_value",
            "float_value",
            "integer_value",
            "large_value",
            "list_value",
            "md5_hash",
            "missing_value",
            "path_value",
            "tag",
            "timestamp_desc",
        ):
            for expression in (
                "is 1",
                "is 5",
                "is 7036",
                "is 1000000000000000000",
                "is True",
                "is 'test:event'",
                "is 'e3f0347f8b369ac49ef15afbd34af155'",
                "is 'Creation Time'",
                "is not 'other'",
                "contains 'One'",
                "contains 'zoë'",
                "contains 'ZOË'",
                "contains '\\\\'",
                "contains 'EVENT'",
                "contains 'AF155'",
                "contains 'search'",
                "contains 'creation'",
                "contains PATH('Users/Zoë')",
                "contains PATH('/Users')",
                "contains PATH('Zoë/a\\\\b')",
                "not contains 'other'",
                "> 4",
                "< 7037",
                "inset [5, 7036]",
                "regexp '.*e.*'",
                "iregexp '.*E.*'",
            ):
                filter_expression = f"{operand:s} {expression:s}"
                test_filter = event_filter.EventObjectFilter()
                try:
                    test_filter.CompileFilter(filter_expression)
                    result = test_filter.Match(
                        event, event_data, event_data_stream, event_tag
                    )
                except (errors.ParseError, TypeError):
                    continue

                if result:
                    number_of_matches += 1
                    self.assertTrue(
                        test_filter.CanMatch("test:event", serialized_data),
                        filter_expression,
                    )
                    timestamp_descriptions = test_filter.GetTimestampDescriptions()
                    if timestamp_descriptions is not None:
                        self.assertIn("Creation Time", timestamp_descriptions)

        self.assertGreater(number_of_matches, 35)

    def testCanMatchLabels(self):
        """Tests the CanMatchLabels function."""
        test_filter = event_filter.EventObjectFilter()
        self.assertTrue(test_filter.CanMatchLabels(None))

        for filter_expression, expected_results in (
            ('tag contains "a"', (False, True, False)),
            ('tag not contains "a"', (True, False, True)),
            ('tag contains "a" and data_type is "test:a"', (False, True, False)),
            ('tag contains "a" or tag contains "b"', (False, True, True)),
            ('tag contains "a" or data_type is "test:a"', (True, True, True)),
            ('data_type is "test:a"', (True, True, True)),
        ):
            test_filter.CompileFilter(filter_expression)
            results = tuple(
                test_filter.CanMatchLabels(labels) for labels in (None, ["a"], ["b"])
            )
            self.assertEqual(results, expected_results, filter_expression)

    def testCompilerFilter(self):
        """Tests the CompileFilter function."""
        test_filter = event_filter.EventObjectFilter()

        test_filter.CompileFilter(
            'some_stuff is "random" and other_stuff is not "random"'
        )

        test_filter.CompileFilter('timestamp is "2020-12-23 15:00:00"')

        test_filter.CompileFilter('timestamp is DATETIME("2020-12-23T15:00:00")')

        test_filter.CompileFilter('filename contains PATH("/etc/issue")')

        with self.assertRaises(errors.ParseError):
            test_filter.CompileFilter(
                "SELECT stuff FROM machine WHERE conditions are met"
            )

        with self.assertRaises(errors.ParseError):
            test_filter.CompileFilter("/tmp/file_that_most_likely_does_not_exist")

        with self.assertRaises(errors.ParseError):
            test_filter.CompileFilter("some random stuff that is destined to fail")

        with self.assertRaises(errors.ParseError):
            test_filter.CompileFilter('some_stuff is "random" and other_stuff ')

    def testGetTimestampDescriptions(self):
        """Tests the GetTimestampDescriptions function."""
        test_filter = event_filter.EventObjectFilter()
        self.assertIsNone(test_filter.GetTimestampDescriptions())

        for filter_expression, expected_descriptions in (
            ('timestamp_desc is "A"', {"A"}),
            ('timestamp_desc is not "A"', None),
            ('timestamp_desc contains "A"', None),
            ('data_type is "test:a"', None),
            ('data_type is "test:a" and timestamp_desc is "A"', {"A"}),
            ('timestamp_desc is "A" or timestamp_desc is "B"', {"A", "B"}),
            ('timestamp_desc is "A" or data_type is "test:a"', None),
        ):
            test_filter.CompileFilter(filter_expression)
            self.assertEqual(
                test_filter.GetTimestampDescriptions(),
                expected_descriptions,
                filter_expression,
            )

    def testGetTimestampRange(self):
        """Tests the GetTimestampRange function."""
        test_filter = event_filter.EventObjectFilter()

        time_range = test_filter.GetTimestampRange()
        self.assertIsNone(time_range)

        test_filter.CompileFilter('date > DATETIME("2020-12-23T15:00:00")')
        time_range = test_filter.GetTimestampRange()
        self.assertEqual(time_range.start_timestamp, 1608735600000000 - 1)
        self.assertEqual(time_range.end_timestamp, (1 << 63) - 1)

        test_filter.CompileFilter(
            'date >= DATETIME("2020-12-23T15:00:00") and '
            'date < DATETIME("2020-12-24T15:00:00") and '
            'filename contains "issue"'
        )
        time_range = test_filter.GetTimestampRange()
        self.assertEqual(time_range.start_timestamp, 1608735600000000 - 1)
        self.assertEqual(time_range.end_timestamp, 1608822000000000 + 1)

        test_filter.CompileFilter('timestamp is DATETIME("2020-12-23T15:00:00")')
        time_range = test_filter.GetTimestampRange()
        self.assertEqual(time_range.start_timestamp, 1608735600000000 - 1)
        self.assertEqual(time_range.end_timestamp, 1608735600000000 + 1)

        # Contradicting bounds.
        test_filter.CompileFilter(
            'date < DATETIME("2020-12-23T15:00:00") and '
            'date > DATETIME("2020-12-24T15:00:00")'
        )
        time_range = test_filter.GetTimestampRange()
        self.assertEqual(time_range.start_timestamp, 1608822000000000 - 1)
        self.assertEqual(time_range.end_timestamp, 1608822000000000 - 1)

        # Filters that do not limit the timestamps.
        for filter_expression in (
            'filename contains "issue"',
            'timestamp is not DATETIME("2020-12-23T15:00:00")',
            'timestamp != DATETIME("2020-12-23T15:00:00")',
            'date > DATETIME("2020-12-23T15:00:00") or filename contains "issue"',
        ):
            test_filter.CompileFilter(filter_expression)
            time_range = test_filter.GetTimestampRange()
            self.assertIsNone(time_range, filter_expression)

    def testMatch(self):
        """Tests the Match function."""
        test_filter = event_filter.EventObjectFilter()
        test_filter.CompileFilter('timestamp is DATETIME("2020-12-23T15:00:00")')

        event = events.EventObject()
        event.timestamp = 1608735600000000

        result = test_filter.Match(event, None, None, None)
        self.assertTrue(result)

        test_filter = event_filter.EventObjectFilter()
        test_filter.CompileFilter('filename contains PATH("etc/issue")')

        event_data = events.EventData()
        event_data.filename = "/usr/local/etc/issue"

        result = test_filter.Match(None, event_data, None, None)
        self.assertTrue(result)

        event_data.filename = "/etc/issue.net"

        result = test_filter.Match(None, event_data, None, None)
        self.assertFalse(result)


if __name__ == "__main__":
    unittest.main()
