"""Analysis plugin to look up file hashes in nsrlsvr and tag events."""

import socket

from plaso.analysis import hash_tagging
from plaso.analysis import logger
from plaso.analysis import manager


class NsrlsvrAnalysisPlugin(hash_tagging.HashTaggingAnalysisPlugin):
    """Analysis plugin for looking up hashes in nsrlsvr."""

    # The NSRL contains files of all different types, and can handle a high load
    # so look up all files.
    DATA_TYPES = frozenset(["fs:stat", "fs:stat:ntfs"])

    NAME = "nsrlsvr"

    SUPPORTED_HASHES = frozenset(["md5", "sha1"])

    DEFAULT_LABEL = "nsrl_present"

    _DEFAULT_HASHES_PER_BATCH = 100
    _DEFAULT_LOOKUP_HASH = "md5"

    _RECEIVE_BUFFER_SIZE = 4096

    _SOCKET_TIMEOUT = 3

    def __init__(self):
        """Initializes an nsrlsvr analysis plugin."""
        super().__init__()
        self._host = None
        self._label = self.DEFAULT_LABEL
        self._port = None

    def _Analyze(self, hashes):
        """Looks up file hashes in nsrlsvr.

        Args:
          hashes (list[str]): hash values to look up.

        Returns:
          list[HashAnalysis]: analysis results, or an empty list on error.
        """
        logger.debug(f"Opening connection to {self._host:s}:{self._port:d}")

        nsrl_socket = self._GetSocket()
        if not nsrl_socket:
            return []

        hash_analyses = []
        try:
            for digest, response in self._QueryHashes(nsrl_socket, hashes):
                hash_analysis = hash_tagging.HashAnalysis(digest, response)
                hash_analyses.append(hash_analysis)
        except socket.error:
            # Stop reusing the socket after a transport or framing error
            # so delayed bytes cannot desynchronize later responses.
            pass
        finally:
            nsrl_socket.close()

        logger.debug(f"Closed connection to {self._host:s}:{self._port:d}")

        return hash_analyses

    def _GenerateLabels(self, hash_information):
        """Generates a list of strings that will be used in the event tag.

        Args:
          hash_information (bool): response from the hash tagging that indicates
              that the file hash was present or not.

        Returns:
          list[str]: list of labels to apply to event.
        """
        if hash_information:
            return [self._label]

        # TODO: Renable when tagging is removed from the analysis report.
        # return ['nsrl_not_present']
        return []

    def _GetSocket(self):
        """Establishes a connection to an nsrlsvr instance.

        Returns:
          socket._socketobject: socket connected to an nsrlsvr instance or None if
              a connection cannot be established.
        """
        try:
            connected_socket = socket.create_connection(
                (self._host, self._port), self._SOCKET_TIMEOUT
            )

        except socket.error as exception:
            connected_socket = None
            logger.error(f"Unable to connect to nsrlsvr with error: {exception!s}.")

        return connected_socket

    def _QueryHashes(self, nsrl_socket, hashes):
        """Queries nsrlsvr for specific hashes.

        All queries are sent before the first response is read, so that a batch of
        hashes does not need a network round trip per hash.

        Args:
          nsrl_socket (socket._socketobject): socket of connection to nsrlsvr.
          hashes (list[str]): hashes to look up.

        Yields:
          tuple[str, bool]: hash and True if the hash was found or False if not.
              Invalid hashes are skipped.

        Raises:
          socket.error: if the connection fails or returns an invalid response.
        """
        digests = []
        queries = []
        for digest in hashes:
            if not digest or any(character.isspace() for character in digest):
                logger.error(f"Invalid digest for nsrlsvr query: {digest!r}.")
                continue

            try:
                queries.append(f"QUERY {digest:s}\n".encode("ascii"))
            except UnicodeEncodeError:
                logger.error(f"Unable to encode digest: {digest!s} to ASCII.")
                continue

            digests.append(digest)

        data = b""

        try:
            nsrl_socket.sendall(b"".join(queries))

            for digest in digests:
                while b"\n" not in data:
                    if len(data) >= self._RECEIVE_BUFFER_SIZE:
                        raise socket.error(
                            "Response from nsrlsvr exceeded maximum buffer size."
                        )
                    chunk = nsrl_socket.recv(self._RECEIVE_BUFFER_SIZE)
                    if not chunk:
                        break
                    data = b"".join([data, chunk])

                response, _, data = data.partition(b"\n")
                if not response:
                    raise socket.error("Empty response from nsrlsvr.")

                # Strip end-of-line characters since they can differ per platform on
                # which nsrlsvr is running.
                response = response.strip()
                # nsrlsvr returns "OK 1" if the hash was found or "OK 0" if not.
                if response not in (b"OK 0", b"OK 1"):
                    raise socket.error(f"Unexpected nsrlsvr response: {response!r}.")

                yield digest, response == b"OK 1"

        except socket.error as exception:
            logger.error(f"Unable to query nsrlsvr with error: {exception!s}.")
            raise

    def SetLabel(self, label):
        """Sets the tagging label.

        Args:
          label (str): label to apply to events extracted from files that are
              present in nsrlsvr.
        """
        self._label = label

    def SetHost(self, host):
        """Sets the address or hostname of the server running nsrlsvr.

        Args:
          host (str): IP address or hostname to query.
        """
        self._host = host

    def SetPort(self, port):
        """Sets the port where nsrlsvr is listening.

        Args:
          port (int): port to query.
        """
        self._port = port

    def TestConnection(self):
        """Tests the connection to nsrlsvr.

        Checks if a connection can be set up and queries the server for the
        MD5 of an empty file and expects a response. The value of the response
        is not checked.

        Returns:
          bool: True if nsrlsvr instance is reachable.
        """
        response = None
        nsrl_socket = self._GetSocket()
        if nsrl_socket:
            hashes = ["d41d8cd98f00b204e9800998ecf8427e"]
            response = next(self._QueryHashes(nsrl_socket, hashes), None)
            nsrl_socket.close()

        return response is not None


manager.AnalysisPluginManager.RegisterPlugin(NsrlsvrAnalysisPlugin)
