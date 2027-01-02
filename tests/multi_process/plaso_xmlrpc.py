#!/usr/bin/env python3
"""Tests for the XML RPC server and client."""

from http import client as http_client
import socket
import unittest
from xml.parsers import expat
from xmlrpc import client as xmlrpclib

from plaso.multi_process import plaso_xmlrpc

from tests import test_lib as shared_test_lib


class _RaisingProxy:
    """XML-RPC proxy double that raises a configured exception."""

    def __init__(self, exception):
        """Initializes a raising proxy double.

        Args:
          exception (Exception): exception to raise when status is invoked.
        """
        super().__init__()
        self._exception = exception

    # pylint: disable=invalid-name
    def status(self):
        """Raises the configured exception."""
        raise self._exception


class TimeoutTransportTest(shared_test_lib.BaseTestCase):
    """Tests for the _TimeoutTransport class."""

    # pylint: disable=protected-access

    def testMakeConnectionSetsTimeout(self):
        """Tests that make_connection configures the connection timeout."""
        transport = plaso_xmlrpc._TimeoutTransport(timeout=2.5)
        connection = transport.make_connection("127.0.0.1:80")
        try:
            self.assertEqual(connection.timeout, 2.5)
        finally:
            connection.close()


class XMLRPCServerAndClientTest(shared_test_lib.BaseTestCase):
    """Tests for XMLProcessStatusRPCServer and XMLProcessStatusRPCClient."""

    # pylint: disable=protected-access

    def testServerAndClientRoundTrip(self):
        """Tests starting a server, calling via client, and stopping."""
        status_payload = {"identifier": "Worker_00", "processing_status": "running"}

        server = plaso_xmlrpc.XMLProcessStatusRPCServer(lambda: status_payload)
        self.assertTrue(server.Start("127.0.0.1", 0))
        try:
            _, port = server._xmlrpc_server.server_address
            client = plaso_xmlrpc.XMLProcessStatusRPCClient()

            # Calling before Open returns None.
            self.assertIsNone(client.CallFunction())

            self.assertTrue(client.Open("127.0.0.1", port))
            self.assertEqual(client.CallFunction(), status_payload)

            client.Close()
            self.assertIsNone(client.CallFunction())
        finally:
            server.Stop()

    def testStopWithoutStart(self):
        """Tests Stop is safe when Start was never called."""
        server = plaso_xmlrpc.XMLProcessStatusRPCServer(lambda: {})
        server.Stop()
        self.assertIsNone(server._rpc_thread)
        self.assertIsNone(server._xmlrpc_server)

    def testStartBindFailure(self):
        """Tests Start returns False when the socket cannot be bound."""
        blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        blocker.bind(("127.0.0.1", 0))
        blocker.listen(1)
        try:
            _, occupied_port = blocker.getsockname()
            server = plaso_xmlrpc.XMLProcessStatusRPCServer(lambda: {})
            with self.assertLogs("multi_process", level="WARNING"):
                started = server.Start("127.0.0.1", occupied_port)
            self.assertFalse(started)
        finally:
            blocker.close()

    def testCallFunctionHandlesErrors(self):
        """Tests CallFunction catches XML-RPC and socket errors."""
        client = plaso_xmlrpc.XMLProcessStatusRPCClient()

        # Missing RPC method attribute on proxy returns None.
        client._xmlrpc_proxy = object()
        self.assertIsNone(client.CallFunction())

        exceptions_to_test = [
            expat.ExpatError("malformed xml"),
            http_client.HTTPException("http error"),
            OSError("socket error"),
            xmlrpclib.Fault(1, "fault"),
            xmlrpclib.ProtocolError("http://127.0.0.1", 500, "err", {}),
        ]
        for exception in exceptions_to_test:
            client._xmlrpc_proxy = _RaisingProxy(exception)
            with self.assertLogs("multi_process", level="WARNING"):
                result = client.CallFunction()
            self.assertIsNone(result)

    def testOpenWithConnectionError(self):
        """Tests Open when the server proxy raises a socket error."""

        def _RaiseSocketError(*unused_args, **unused_kwargs):
            raise socket.error("connection refused")

        client = plaso_xmlrpc.XMLProcessStatusRPCClient()

        original_server_proxy = plaso_xmlrpc.xmlrpclib.ServerProxy
        plaso_xmlrpc.xmlrpclib.ServerProxy = _RaiseSocketError
        try:
            with self.assertLogs("multi_process", level="WARNING") as log_context:
                result = client.Open("localhost", 1)

        finally:
            plaso_xmlrpc.xmlrpclib.ServerProxy = original_server_proxy

        self.assertFalse(result)
        self.assertIn("Unable to connect to RPC server", log_context.output[0])

    def testStopJoinsRunningThread(self):
        """Tests that Stop waits for the server thread to finish."""

        class _Thread:
            """Thread that records joining."""

            def __init__(self):
                """Initializes a thread."""
                self.is_joined = False

            def is_alive(self):  # pylint: disable=invalid-name
                """Determines if the thread is alive.

                Returns:
                  bool: True to indicate the thread is alive.
                """
                return True

            def join(self):  # pylint: disable=invalid-name
                """Joins the thread."""
                self.is_joined = True

        thread = _Thread()
        server = plaso_xmlrpc.XMLProcessStatusRPCServer(lambda: {})
        server._rpc_thread = thread

        server.Stop()

        self.assertTrue(thread.is_joined)
        self.assertIsNone(server._rpc_thread)


if __name__ == "__main__":
    unittest.main()
