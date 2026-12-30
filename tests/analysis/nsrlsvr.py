#!/usr/bin/env python3
"""Tests for the nsrlsvr analysis plugin."""

import collections
import socket
import unittest

from dfvfs.path import fake_path_spec

from plaso.analysis import nsrlsvr
from plaso.containers import events
from plaso.containers import reports
from plaso.lib import definitions

from tests.analysis import test_lib


class _FakeNsrlsvrSocket:
    """Fake socket object for testing."""

    _EXPECTED_DATA = b"QUERY d41d8cd98f00b204e9800998ecf8427e\n"

    def __init__(self):
        """Initializes a fake socket."""
        super().__init__()
        self._data = b""

    # Note: that the following functions do not follow the style guide
    # because they are part of the socket interface.
    # pylint: disable=invalid-name

    # pylint: disable=unused-argument
    def recv(self, buffer_size):
        """Simulates the socket.recv method."""
        queries = self._data.splitlines(keepends=True)
        self._data = b""

        return b"".join(
            b"OK 1\n" if query == self._EXPECTED_DATA else b"OK 0\n"
            for query in queries
        )

    def sendall(self, data):
        """Simulates the socket.sendall method."""
        self._data = data

    def close(self):
        """Simulates the socket.close method."""
        return


class TestNsrlsvrAnalysisPlugin(nsrlsvr.NsrlsvrAnalysisPlugin):
    """Nsrlsvr analysis plugin using a fake socket for testing."""

    def _GetSocket(self):
        """Retrieves a fake socket.

        Returns:
          _FakeNsrlsvrSocket: fake socket connected to an nsrlsvr instance.
        """
        return _FakeNsrlsvrSocket()


class NsrlSvrTest(test_lib.AnalysisPluginTestCase):
    """Tests for the nsrlsvr analysis plugin."""

    # pylint: disable=protected-access

    _EVENT_1_HASH = "d41d8cd98f00b204e9800998ecf8427e"

    _EVENT_2_HASH = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"

    _TEST_EVENTS = [
        {
            "_parser_chain": "filestat",
            "data_type": "fs:stat",
            "path_spec": fake_path_spec.FakePathSpec(
                location="C:\\WINDOWS\\system32\\good.exe"
            ),
            "md5_hash": _EVENT_1_HASH,
            "timestamp": "2015-01-01 17:00:00",
            "timestamp_desc": definitions.TIME_DESCRIPTION_CREATION,
        },
        {
            "_parser_chain": "filestat",
            "data_type": "fs:stat:ntfs",
            "path_spec": fake_path_spec.FakePathSpec(
                location="C:\\WINDOWS\\system32\\evil.exe"
            ),
            "md5_hash": _EVENT_2_HASH,
            "timestamp": "2016-01-01 17:00:00",
            "timestamp_desc": definitions.TIME_DESCRIPTION_CREATION,
        },
    ]

    def testExamineEventAndCompileReport(self):
        """Tests the ExamineEvent and CompileReport functions."""
        plugin = TestNsrlsvrAnalysisPlugin()
        plugin.SetHost("localhost")
        plugin.SetPort(9120)
        plugin.SetLabel("nsrl_present")

        storage_writer = self._AnalyzeEvents(self._TEST_EVENTS, plugin)

        number_of_reports = storage_writer.GetNumberOfAttributeContainers(
            "analysis_report"
        )
        self.assertEqual(number_of_reports, 1)

        analysis_report = storage_writer.GetAttributeContainerByIndex(
            reports.AnalysisReport.CONTAINER_TYPE, 0
        )
        self.assertIsNotNone(analysis_report)

        self.assertEqual(analysis_report.plugin_name, "nsrlsvr")

        expected_analysis_counter = collections.Counter({"nsrl_present": 1})
        self.assertEqual(analysis_report.analysis_counter, expected_analysis_counter)

        number_of_event_tags = storage_writer.GetNumberOfAttributeContainers(
            "event_tag"
        )
        self.assertEqual(number_of_event_tags, 1)

        labels = []
        for event_tag in storage_writer.GetAttributeContainers(
            events.EventTag.CONTAINER_TYPE
        ):
            labels.extend(event_tag.labels)
        self.assertEqual(len(labels), 1)

        expected_labels = ["nsrl_present"]
        self.assertEqual(labels, expected_labels)

    def testQueryHashesEdgeCasesAndTestConnection(self):
        """Tests _QueryHashes protocol errors, injection guard, and TestConnection."""
        plugin = TestNsrlsvrAnalysisPlugin()
        plugin.SetHost("localhost")
        plugin.SetPort(9120)
        self.assertTrue(plugin.TestConnection())

        plugin.SetLookupHash("sha1")
        self.assertEqual(plugin._lookup_hash, "sha1")

        # Reject whitespace/newline protocol injection in digest.
        fake_socket = _FakeNsrlsvrSocket()
        with self.assertLogs("analysis", level="ERROR"):
            results = list(plugin._QueryHashes(fake_socket, ["abc\nQUERY def"]))
        self.assertEqual(results, [])

        # Unexpected server response raises socket.error so _Analyze stops
        # reusing the socket.
        class _ErrorSocket(_FakeNsrlsvrSocket):
            """Socket returning a protocol error."""

            # pylint: disable=invalid-name
            def recv(self, buffer_size):
                """Returns NOT OK."""
                return b"NOT OK\n"

        with self.assertLogs("analysis", level="ERROR"):
            with self.assertRaises(socket.error):
                list(plugin._QueryHashes(_ErrorSocket(), [self._EVENT_1_HASH]))

        # Fragmented TCP response is reassembled until newline.
        class _FragmentedSocket(_FakeNsrlsvrSocket):
            """Socket delivering a response across multiple recv calls."""

            def __init__(self):
                """Initializes a fragmented fake socket."""
                super().__init__()
                self._chunks = [b"OK", b" 1\r\n"]

            # pylint: disable=invalid-name
            def recv(self, buffer_size):
                """Returns the next response fragment."""
                if self._chunks:
                    return self._chunks.pop(0)
                return b""

        results = list(plugin._QueryHashes(_FragmentedSocket(), [self._EVENT_1_HASH]))
        self.assertEqual(results, [(self._EVENT_1_HASH, True)])

        # Oversized response without newline raises socket.error instead of
        # looping forever.
        class _UnboundedSocket(_FakeNsrlsvrSocket):
            """Socket returning chunks without a newline."""

            # pylint: disable=invalid-name
            def recv(self, buffer_size):
                """Returns a chunk without a newline."""
                return b"A" * 1024

        with self.assertLogs("analysis", level="ERROR"):
            with self.assertRaises(socket.error):
                list(plugin._QueryHashes(_UnboundedSocket(), [self._EVENT_1_HASH]))

    def testAnalyzeSendsQueriesBeforeReadingResponses(self):
        """Tests _Analyze sends all queries at once and keeps partial results."""

        class _BatchSocket(_FakeNsrlsvrSocket):
            """Socket that answers a batch and is closed before the last response."""

            def __init__(self):
                """Initializes a fake socket."""
                super().__init__()
                self.queries = []
                self._chunks = [b"OK 1\r\nOK", b" 0\r\n"]

            # pylint: disable=invalid-name
            def sendall(self, data):
                """Records sent queries."""
                self.queries.append(data)

            # pylint: disable=invalid-name
            def recv(self, buffer_size):
                """Returns the next part of the responses."""
                if self._chunks:
                    return self._chunks.pop(0)
                return b""

        fake_socket = _BatchSocket()

        class _BatchNsrlsvrPlugin(nsrlsvr.NsrlsvrAnalysisPlugin):
            """Nsrlsvr plugin returning a controlled fake socket."""

            def _GetSocket(self):
                """Returns the controlled fake socket."""
                return fake_socket

        plugin = _BatchNsrlsvrPlugin()
        plugin.SetHost("localhost")
        plugin.SetPort(9120)

        # The invalid digests must not shift the responses to another hash.
        hashes = ["a b", self._EVENT_1_HASH, "\u00e9", self._EVENT_2_HASH, "b" * 32]
        with self.assertLogs("analysis", level="ERROR") as log_context:
            analyses = plugin._Analyze(hashes)

        expected_queries = (
            b"QUERY d41d8cd98f00b204e9800998ecf8427e\n"
            b"QUERY aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n"
            b"QUERY bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb\n"
        )
        self.assertEqual(fake_socket.queries, [expected_queries])

        self.assertEqual(len(log_context.output), 3)
        self.assertIn("Empty response from nsrlsvr", log_context.output[2])

        results = [
            (analysis.subject_hash, analysis.hash_information) for analysis in analyses
        ]
        self.assertEqual(
            results, [(self._EVENT_1_HASH, True), (self._EVENT_2_HASH, False)]
        )

    def testAnalyzeStopsReusingSocketAfterTimeout(self):
        """Tests _Analyze does not reuse a socket after a timeout error."""

        class _TimeoutThenStaleSocket(_FakeNsrlsvrSocket):
            """Socket that times out on first hash and has a stale OK 1 queued."""

            def __init__(self):
                """Initializes a fake socket."""
                super().__init__()
                self.closed = False
                self.number_of_reads = 0

            # pylint: disable=invalid-name
            def recv(self, buffer_size):
                """Times out on first call and returns stale OK 1 on later calls."""
                self.number_of_reads += 1
                if self.number_of_reads == 1:
                    raise socket.timeout("timed out")
                return b"OK 1\n"

            # pylint: disable=invalid-name
            def close(self):
                """Records socket close."""
                self.closed = True

        fake_socket = _TimeoutThenStaleSocket()

        class _TimeoutNsrlsvrPlugin(nsrlsvr.NsrlsvrAnalysisPlugin):
            """Nsrlsvr plugin returning a controlled fake socket."""

            def _GetSocket(self):
                """Returns the controlled fake socket."""
                return fake_socket

        plugin = _TimeoutNsrlsvrPlugin()
        plugin.SetHost("localhost")
        plugin.SetPort(9120)

        with self.assertLogs("analysis", level="ERROR"):
            analyses = plugin._Analyze([self._EVENT_1_HASH, self._EVENT_2_HASH])

        self.assertEqual(analyses, [])
        self.assertEqual(fake_socket.number_of_reads, 1)
        self.assertTrue(fake_socket.closed)


if __name__ == "__main__":
    unittest.main()
