"""SQLite-based storage file."""

import ast
import json
import sqlite3
import zlib

from acstore import sqlite_store
from acstore.containers import interface as containers_interface

from plaso.containers import events
from plaso.lib import definitions
from plaso.serializer import json_serializer
from plaso.storage.sqlite import event_data_merger


class SQLiteStorageFile(sqlite_store.SQLiteAttributeContainerStore):
    """SQLite-based storage file.

    Attributes:
      compression_format (str): compression format.
    """

    _FORMAT_VERSION = 20260516

    # The earliest format version, stored in-file, that this class
    # is able to append (write).
    _APPEND_COMPATIBLE_FORMAT_VERSION = 20260516

    # The earliest format version, stored in-file, that this class
    # is able to upgrade (write new format features).
    _UPGRADE_COMPATIBLE_FORMAT_VERSION = 20260516

    # The earliest format version, stored in-file, that this class
    # is able to read.
    _READ_COMPATIBLE_FORMAT_VERSION = 20260516

    _CONTAINER_TYPE_EVENT = events.EventObject.CONTAINER_TYPE
    _CONTAINER_TYPE_EVENT_DATA = events.EventData.CONTAINER_TYPE
    _CONTAINER_TYPE_EVENT_TAG = events.EventTag.CONTAINER_TYPE

    # Types of attribute containers that other attribute containers refer to.
    _REFERENCED_CONTAINER_TYPES = (
        events.EventDataStream.CONTAINER_TYPE,
        events.EventData.CONTAINER_TYPE,
        events.EventObject.CONTAINER_TYPE,
    )

    def __init__(self, storage_type=definitions.STORAGE_TYPE_SESSION):
        """Initializes a SQLite-based storage file.

        Args:
          storage_type (Optional[str]): storage type.
        """
        super().__init__()
        self._event_data_stream_number_suffix = None
        self._serializer = json_serializer.JSONAttributeContainerSerializer
        self._serializers_profiler = None
        self._storage_type = storage_type

        self.compression_format = definitions.COMPRESSION_FORMAT_ZLIB

    @classmethod
    def _CheckStorageMetadata(cls, metadata_values, check_readable_only=False):
        """Checks the storage metadata.

        Args:
          metadata_values (dict[str, str]): metadata values per key.
          check_readable_only (Optional[bool]): whether the store should only be checked
              to see if it can be read. If False, the store will be checked to see if it
              can be read and written to.

        Raises:
          OSError: if the format version or the serializer format is not supported.
        """
        super()._CheckStorageMetadata(
            metadata_values, check_readable_only=check_readable_only
        )
        compression_format = metadata_values.get("compression_format")
        if compression_format not in definitions.COMPRESSION_FORMATS:
            raise OSError(f"Unsupported compression format: {compression_format!s}")

    def _CompressEventData(self, serialized_data, event_data_stream_number):
        """Compresses event data so its event data stream number can be replaced.

        The event data stream number, which is at the end of the serialized event
        data, is stored in a separate uncompressed block of the zlib compressed data.

        Args:
          serialized_data (bytes): serialized event data.
          event_data_stream_number (int): sequence number of the event data stream.

        Returns:
          bytes: zlib compressed data.
        """
        suffix = self._event_data_stream_number_suffix
        if not suffix or suffix.number != event_data_stream_number:
            suffix = event_data_merger.EventDataStreamNumberSuffix(
                event_data_stream_number
            )
            self._event_data_stream_number_suffix = suffix

        zlib_compressor = zlib.compressobj()
        compressed_data = zlib_compressor.compress(serialized_data[: -suffix.size])

        return b"".join(
            [
                compressed_data,
                zlib_compressor.flush(zlib.Z_SYNC_FLUSH),
                suffix.stored_block,
                zlib.adler32(serialized_data).to_bytes(4, "big"),
            ]
        )

    def _CreateAttributeContainerFromRow(
        self,
        container_type,
        column_names,
        row,
        first_column_index,
        column_types=None,
    ):
        """Creates an attribute container of a row in the database.

        Args:
          container_type (str): attribute container type.
          column_names (list[str]): names of the columns selected.
          row (sqlite3.Row): row as a result from a SELECT query.
          first_column_index (int): index of the first column in row.
          column_types (Optional[list[tuple[str, str]]]): pre-resolved column name
              and data type pairs.

        Returns:
          AttributeContainer: attribute container.
        """
        schema = self._GetAttributeContainerSchema(container_type)
        if schema and container_type != self._CONTAINER_TYPE_EVENT_DATA:
            return super()._CreateAttributeContainerFromRow(
                container_type,
                column_names,
                row,
                first_column_index,
                column_types=column_types,
            )

        if self.compression_format == definitions.COMPRESSION_FORMAT_ZLIB:
            compressed_data = row[first_column_index]
            serialized_data = zlib.decompress(compressed_data)
        else:
            compressed_data = b""
            serialized_data = row[first_column_index]

        if self._storage_profiler:
            self._storage_profiler.Sample(
                "read_create",
                "read",
                container_type,
                len(serialized_data),
                len(compressed_data),
            )

        return self._DeserializeAttributeContainer(container_type, serialized_data)

    def _CreateAttributeContainerTable(self, container_type):
        """Creates a table for a specific attribute container type.

        Args:
          container_type (str): attribute container type.

        Raises:
          OSError: when there is an error querying the storage file or if an unsupported
              attribute container is provided.
        """
        schema = self._GetAttributeContainerSchema(container_type)
        if schema and container_type != self._CONTAINER_TYPE_EVENT_DATA:
            super()._CreateAttributeContainerTable(container_type)
        else:
            if self.compression_format == definitions.COMPRESSION_FORMAT_ZLIB:
                data_column_type = "BLOB"
            else:
                data_column_type = "TEXT"

            column_definitions = [
                "_identifier INTEGER PRIMARY KEY AUTOINCREMENT",
                f"_data {data_column_type:s}",
            ]
            if self._HasEventDataStreamNumber(container_type):
                column_definitions.append("_event_data_stream_number INTEGER")

            column_definitions = ", ".join(column_definitions)
            query = f"CREATE TABLE {container_type:s} ({column_definitions:s});"
            try:
                self._cursor.execute(query)
            except (sqlite3.InterfaceError, sqlite3.OperationalError) as exception:
                raise OSError(f"Unable to query storage file with error: {exception!s}")

        if container_type == self._CONTAINER_TYPE_EVENT_TAG:
            query = "CREATE INDEX event_tag_per_event ON event_tag (_event_identifier)"
            try:
                self._cursor.execute(query)
            except (sqlite3.InterfaceError, sqlite3.OperationalError) as exception:
                raise OSError(f"Unable to query storage file with error: {exception!s}")

    def _DeserializeAttributeContainer(self, container_type, serialized_data):
        """Deserializes an attribute container.

        Args:
          container_type (str): attribute container type.
          serialized_data (bytes): serialized attribute container data.

        Returns:
          AttributeContainer: attribute container or None.

        Raises:
          OSError: if the serialized data cannot be decoded.
        """
        if not serialized_data:
            return None

        if self._serializers_profiler:
            self._serializers_profiler.StartTiming(container_type)

        try:
            serialized_string = serialized_data.decode("utf-8")
            container = self._serializer.ReadSerialized(serialized_string)

        except UnicodeDecodeError as exception:
            raise OSError(f"Unable to decode serialized data with error: {exception!s}")

        except (TypeError, ValueError) as exception:
            # TODO: consider re-reading attribute container with error correction.
            raise OSError(f"Unable to read serialized data with error: {exception!s}")

        finally:
            if self._serializers_profiler:
                self._serializers_profiler.StopTiming(container_type)

        if container.CONTAINER_TYPE == self._CONTAINER_TYPE_EVENT_DATA:
            serialized_identifier = getattr(
                container, "_event_data_stream_identifier", None
            )
            if serialized_identifier:
                event_data_stream_identifier = (
                    containers_interface.AttributeContainerIdentifier()
                )
                event_data_stream_identifier.CopyFromString(serialized_identifier)
                container.SetEventDataStreamIdentifier(event_data_stream_identifier)

        return container

    def _GetAttributeContainersWithFilter(
        self,
        container_type,
        column_names=None,
        filter_expression=None,
        filter_parameters=None,
        order_by=None,
    ):
        """Retrieves a specific type of stored attribute containers.

        Args:
          container_type (str): attribute container type.
          column_names (Optional[list[str]]): names of the columns to retrieve.
          filter_expression (Optional[str]): SQL expression to filter results by.
          filter_parameters (Optional[list[object]]): bound parameters for the
              filter expression.
          order_by (Optional[str]): name of a column to order the results by.

        Yields:
          AttributeContainer: attribute container.

        Raises:
          OSError: when there is an error querying the storage file.
        """
        schema = self._GetAttributeContainerSchema(container_type)
        if schema and container_type != self._CONTAINER_TYPE_EVENT_DATA:
            yield from super()._GetAttributeContainersWithFilter(
                container_type,
                column_names=column_names,
                filter_expression=filter_expression,
                filter_parameters=filter_parameters,
                order_by=order_by,
            )
            return

        self._CommitWriteCache(container_type)
        self._EnsureContainerTypeLoaded(container_type)

        if self._attribute_container_sequence_numbers[container_type.lower()]:
            if column_names is None:
                column_names = ["_data"]

            quoted_table_name = self._QuoteIdentifier(container_type)
            quoted_column_names = [self._QuoteIdentifier(name) for name in column_names]
            column_names_string = ", ".join(quoted_column_names)

            query = (
                f"SELECT _identifier, {column_names_string:s} "
                f"FROM {quoted_table_name:s}"
            )
            if filter_expression:
                query = " WHERE ".join([query, filter_expression])
            if order_by:
                quoted_order_by = self._QuoteIdentifier(order_by)
                query = " ORDER BY ".join([query, quoted_order_by])

            # Use a local cursor to prevent another query interrupting the generator.
            cursor = self._connection.cursor()

            try:
                try:
                    cursor.execute(query, filter_parameters or ())
                except (
                    sqlite3.DatabaseError,
                    sqlite3.InterfaceError,
                ) as exception:
                    raise OSError(
                        f"Unable to query storage file for container: "
                        f"{container_type:s}"
                    ) from exception

                while True:
                    if self._storage_profiler:
                        self._storage_profiler.StartTiming("get_containers")

                    try:
                        row = cursor.fetchone()

                    finally:
                        if self._storage_profiler:
                            self._storage_profiler.StopTiming("get_containers")

                    if self._storage_profiler:
                        self._storage_profiler.Sample(
                            "get_containers", "read", container_type, 0, 0
                        )

                    if not row:
                        break

                    container = self._CreateAttributeContainerFromRow(
                        container_type, column_names, row, 1
                    )
                    identifier = containers_interface.AttributeContainerIdentifier(
                        name=container_type, sequence_number=row[0]
                    )
                    container.SetIdentifier(identifier)

                    yield container

            finally:
                try:
                    cursor.close()
                except sqlite3.ProgrammingError:
                    pass

    def _GetSequenceNumberMetadataKey(self, container_type):
        """Retrieves the metadata key of the last assigned sequence number.

        Args:
          container_type (str): attribute container type.

        Returns:
          str: metadata key.
        """
        return f"last_{container_type:s}_number"

    def _HasEventDataStreamNumber(self, container_type):
        """Determines if a table has an event data stream number column.

        Only the event data table of a task store has the column, which is used to
        merge the serialized event data.

        Args:
          container_type (str): attribute container type.

        Returns:
          bool: True if the table has an event data stream number column.
        """
        return (
            self._storage_type == definitions.STORAGE_TYPE_TASK
            and container_type == self._CONTAINER_TYPE_EVENT_DATA
        )

    def _ReadAndCheckStorageMetadata(self, check_readable_only=False):
        """Reads storage metadata and checks that the values are valid.

        Args:
          check_readable_only (Optional[bool]): whether the store should only be checked
              to see if it can be read. If False, the store will be checked to see if it
              can be read and written to.

        Raises:
          OSError: when there is an error querying the attribute container store.
        """
        metadata_values = self._ReadMetadata()

        self._CheckStorageMetadata(
            metadata_values, check_readable_only=check_readable_only
        )
        self.format_version = metadata_values["format_version"]
        self.compression_format = metadata_values["compression_format"]
        self.serialization_format = metadata_values["serialization_format"]

    def _SerializeAttributeContainer(self, container):
        """Serializes an attribute container.

        Args:
          container (AttributeContainer): attribute container.

        Returns:
          bytes: serialized attribute container.

        Raises:
          OSError: if the attribute container cannot be serialized.
        """
        if self._serializers_profiler:
            self._serializers_profiler.StartTiming(container.CONTAINER_TYPE)

        try:
            json_dict = self._serializer.WriteSerializedDict(container)

            if container.CONTAINER_TYPE == self._CONTAINER_TYPE_EVENT_DATA:
                event_data_stream_identifier = container.GetEventDataStreamIdentifier()
                if event_data_stream_identifier:
                    # Ensure the event data stream identifier is the last value.
                    json_dict.pop("_event_data_stream_identifier", None)
                    json_dict["_event_data_stream_identifier"] = (
                        event_data_stream_identifier.CopyToString()
                    )

            try:
                serialized_string = json.dumps(json_dict)
            except TypeError as exception:
                raise OSError(
                    f"Unable to serialize attribute container: "
                    f"{container.CONTAINER_TYPE:s} with error: {exception!s}."
                )

            if not serialized_string:
                raise OSError(
                    f"Unable to serialize attribute container: "
                    f"{container.CONTAINER_TYPE:s}"
                )

            serialized_string = serialized_string.encode("utf-8")

        finally:
            if self._serializers_profiler:
                self._serializers_profiler.StopTiming(container.CONTAINER_TYPE)

        return serialized_string

    def _WriteMetadata(self):
        """Writes metadata.

        Raises:
          OSError: when there is an error querying the attribute container store.
        """
        try:
            self._cursor.execute(self._CREATE_METADATA_TABLE_QUERY)
        except (sqlite3.InterfaceError, sqlite3.OperationalError) as exception:
            raise OSError(
                f"Unable to query attribute container store with error: "
                f"{exception!s}"
            )

        self._WriteMetadataValue("format_version", f"{self._FORMAT_VERSION:d}")
        self._WriteMetadataValue("compression_format", self.compression_format)
        self._WriteMetadataValue("serialization_format", self.serialization_format)

    def _WriteNewAttributeContainer(self, container):
        """Writes a new attribute container to the store.

        The table for the container type must exist.

        Args:
          container (AttributeContainer): attribute container.

        Raises:
          OSError: when there is an error querying the storage file.
        """
        schema = self._GetAttributeContainerSchema(container.CONTAINER_TYPE)
        if schema and container.CONTAINER_TYPE != self._CONTAINER_TYPE_EVENT_DATA:
            super()._WriteNewAttributeContainer(container)
        else:
            serialized_data = self._SerializeAttributeContainer(container)

            has_event_data_stream_number = self._HasEventDataStreamNumber(
                container.CONTAINER_TYPE
            )
            event_data_stream_number = None
            if has_event_data_stream_number:
                event_data_stream_identifier = container.GetEventDataStreamIdentifier()
                if event_data_stream_identifier:
                    event_data_stream_number = (
                        event_data_stream_identifier.sequence_number
                    )

            if self.compression_format == definitions.COMPRESSION_FORMAT_ZLIB:
                if event_data_stream_number is not None:
                    compressed_data = self._CompressEventData(
                        serialized_data, event_data_stream_number
                    )
                else:
                    compressed_data = zlib.compress(serialized_data)
                column_value = sqlite3.Binary(compressed_data)
            else:
                compressed_data = b""
                column_value = serialized_data

            if self._storage_profiler:
                self._storage_profiler.Sample(
                    "write_new",
                    "write",
                    container.CONTAINER_TYPE,
                    len(serialized_data),
                    len(compressed_data),
                )

            column_names = ["_data"]
            values = [column_value]

            if has_event_data_stream_number:
                column_names.append("_event_data_stream_number")
                values.append(event_data_stream_number)

            if not self.HasAttributeContainers(
                container.CONTAINER_TYPE
            ) and not self._HasTable(container.CONTAINER_TYPE):
                self._CreateAttributeContainerTable(container.CONTAINER_TYPE)

            self._CacheAttributeContainerForWrite(
                container.CONTAINER_TYPE, column_names, values
            )
            # Only assign a sequence number after the values were cached for write,
            # since it must match the number of the row in the table.
            next_sequence_number = self._GetAttributeContainerNextSequenceNumber(
                container.CONTAINER_TYPE
            )
            identifier = containers_interface.AttributeContainerIdentifier(
                name=container.CONTAINER_TYPE, sequence_number=next_sequence_number
            )
            container.SetIdentifier(identifier)

            self._CacheAttributeContainerByIndex(container, next_sequence_number - 1)

    def AddSerializedAttributeContainers(self, container_type, column_names, rows):
        """Adds serialized attribute containers.

        Args:
          container_type (str): attribute container type.
          column_names (list[str]): names of the columns, where the first column must
              be "_identifier".
          rows (list[tuple[object]]): values of the columns per attribute container,
              in order of identifier.

        Raises:
          OSError: when the store is closed or when there is an error querying the
              storage file.
        """
        self._RaiseIfNotWritable()

        if not rows:
            return

        self._CommitWriteCache(container_type)

        if not self._HasTable(container_type):
            self._CreateAttributeContainerTable(container_type)

        quoted_table_name = self._QuoteIdentifier(container_type)
        column_names_string = ", ".join(
            self._QuoteIdentifier(name) for name in column_names
        )
        values_string = ", ".join("?" * len(column_names))
        query = (
            f"INSERT INTO {quoted_table_name:s} ({column_names_string:s}) "
            f"VALUES ({values_string:s})"
        )
        if self._storage_profiler:
            self._storage_profiler.StartTiming("write_serialized")

        try:
            self._cursor.executemany(query, rows)
        except sqlite3.Error as exception:
            raise OSError(f"Unable to query storage file with error: {exception!s}")

        finally:
            if self._storage_profiler:
                self._storage_profiler.StopTiming("write_serialized")

        self._SetAttributeContainerNextSequenceNumber(container_type, rows[-1][0])

    def CheckSequenceNumbers(self):
        """Checks the sequence numbers of the attribute containers of a task store.

        Events and event data refer to other attribute containers by the sequence
        number that was assigned when they were added, which must match the number of
        the row in the table.

        Raises:
          OSError: when the store is closed, when there is an error querying the
              storage file or when the sequence numbers do not match.
        """
        self._RaiseIfNotReadable()

        metadata_values = self._ReadMetadata()

        for container_type in self._REFERENCED_CONTAINER_TYPES:
            number_of_rows = 0
            if self.HasAttributeContainers(container_type):
                quoted_table_name = self._QuoteIdentifier(container_type)
                try:
                    self._cursor.execute(f"SELECT COUNT(*) FROM {quoted_table_name:s}")
                    number_of_rows = self._cursor.fetchone()[0]

                except sqlite3.Error as exception:
                    raise OSError(
                        f"Unable to query storage file with error: {exception!s}"
                    )

            last_row_number = self.GetNumberOfAttributeContainers(container_type)
            metadata_key = self._GetSequenceNumberMetadataKey(container_type)
            last_assigned_number = metadata_values.get(metadata_key)

            if (
                number_of_rows != last_row_number
                or f"{last_row_number:d}" != last_assigned_number
            ):
                raise OSError(
                    f"Mismatch in {container_type:s} sequence numbers, number of "
                    f"rows: {number_of_rows:d}, last row: {last_row_number:d}, last "
                    f"assigned: {last_assigned_number!s}"
                )

    def Close(self):
        """Closes the store.

        Raises:
          OSError: if the store is already closed or cannot be written to.
        """
        if (
            self._storage_type == definitions.STORAGE_TYPE_TASK
            and self._is_open
            and not self._read_only
        ):
            try:
                for container_type in self._REFERENCED_CONTAINER_TYPES:
                    last_assigned_number = self.GetNumberOfAttributeContainers(
                        container_type
                    )
                    self._WriteMetadataValue(
                        self._GetSequenceNumberMetadataKey(container_type),
                        f"{last_assigned_number:d}",
                    )
            finally:
                super().Close()

        else:
            super().Close()

    def GetAttributeContainerByIndex(self, container_type, index):
        """Retrieves a specific attribute container.

        Args:
          container_type (str): attribute container type.
          index (int): attribute container index.

        Returns:
          AttributeContainer: attribute container or None if not available.

        Raises:
          OSError: when the store is closed or when there is an error querying the
              storage file.
        """
        schema = self._GetAttributeContainerSchema(container_type)
        if schema and container_type != self._CONTAINER_TYPE_EVENT_DATA:
            return super().GetAttributeContainerByIndex(container_type, index)

        self._RaiseIfNotReadable()

        container = self._GetCachedAttributeContainer(container_type, index)
        if container:
            return container

        self._CommitWriteCache(container_type)
        self._EnsureContainerTypeLoaded(container_type)

        if not self._attribute_container_sequence_numbers[container_type.lower()]:
            return None

        column_names = ["_data"]

        row_number = index + 1
        column_names_string = ", ".join(column_names)
        query = (
            f"SELECT {column_names_string:s} FROM {container_type:s} "
            f"WHERE rowid = {row_number:d}"
        )
        try:
            self._cursor.execute(query)
        except (sqlite3.InterfaceError, sqlite3.OperationalError) as exception:
            raise OSError(f"Unable to query storage file with error: {exception!s}")

        if self._storage_profiler:
            self._storage_profiler.StartTiming("get_container_by_index")

        try:
            row = self._cursor.fetchone()

        finally:
            if self._storage_profiler:
                self._storage_profiler.StopTiming("get_container_by_index")

        if not row:
            return None

        container = self._CreateAttributeContainerFromRow(
            container_type, column_names, row, 0
        )
        identifier = containers_interface.AttributeContainerIdentifier(
            name=container_type, sequence_number=row_number
        )
        container.SetIdentifier(identifier)

        self._CacheAttributeContainerByIndex(container, index)
        return container

    def GetAttributeContainers(self, container_type, filter_expression=None):
        """Retrieves a specific type of stored attribute containers.

        Args:
          container_type (str): attribute container type.
          filter_expression (Optional[str]): expression to filter the resulting
              attribute containers by.

        Returns:
          generator(AttributeContainer): attribute container generator.

        Raises:
          OSError: when there is an error querying the storage file.
          TypeError: if the filter expression is not supported.
        """
        self._RaiseIfNotReadable()

        schema = self._GetAttributeContainerSchema(container_type)
        if schema and container_type != self._CONTAINER_TYPE_EVENT_DATA:
            return super().GetAttributeContainers(
                container_type, filter_expression=filter_expression
            )

        sql_filter_expression = None
        filter_parameters = None
        if filter_expression:
            expression_ast = ast.parse(filter_expression, mode="eval")
            if not isinstance(expression_ast.body, (ast.BoolOp, ast.Compare)):
                raise TypeError(expression_ast.body)

            filter_parameters = []
            sql_filter_expression = self._ast_to_sql_helper.ConvertNode(
                expression_ast.body, parameters=filter_parameters
            )

        return self._GetAttributeContainersWithFilter(
            container_type,
            column_names=["_data"],
            filter_expression=sql_filter_expression,
            filter_parameters=filter_parameters,
        )

    def GetSerializedAttributeContainers(
        self, container_type, column_names, number_of_rows
    ):
        """Retrieves serialized attribute containers.

        Args:
          container_type (str): attribute container type.
          column_names (list[str]): names of the columns.
          number_of_rows (int): maximum number of attribute containers per batch.

        Yields:
          list[tuple[object]]: batch of values of the columns per attribute container,
              in order of identifier.

        Raises:
          OSError: when the store is closed or when there is an error querying the
              storage file.
        """
        self._RaiseIfNotReadable()

        if not self.HasAttributeContainers(container_type):
            return

        self._CommitWriteCache(container_type)

        quoted_table_name = self._QuoteIdentifier(container_type)
        column_names_string = ", ".join(
            self._QuoteIdentifier(name) for name in column_names
        )
        query = (
            f"SELECT {column_names_string:s} FROM {quoted_table_name:s} "
            f"ORDER BY _identifier"
        )
        # Use a local cursor to prevent another query interrupting the generator.
        cursor = self._connection.cursor()

        try:
            cursor.execute(query)

            rows = cursor.fetchmany(number_of_rows)
            while rows:
                yield rows

                rows = cursor.fetchmany(number_of_rows)

        except sqlite3.Error as exception:
            raise OSError(f"Unable to query storage file with error: {exception!s}")

    def GetSortedEvents(self, time_range=None):
        """Retrieves the events in increasing chronological order.

        Args:
          time_range (Optional[TimeRange]): time range used to filter events that fall
              in a specific period.

        Returns:
          generator(EventObject): event generator.
        """
        schema = self._GetAttributeContainerSchema(self._CONTAINER_TYPE_EVENT)
        column_names = sorted(schema.keys())

        filter_expression = None
        if time_range:
            filter_expression = []

            if time_range.start_timestamp:
                filter_expression.append(f"timestamp >= {time_range.start_timestamp:d}")

            if time_range.end_timestamp:
                filter_expression.append(f"timestamp <= {time_range.end_timestamp:d}")

            filter_expression = " AND ".join(filter_expression)

        return self._GetAttributeContainersWithFilter(
            self._CONTAINER_TYPE_EVENT,
            column_names=column_names,
            filter_expression=filter_expression,
            order_by="timestamp",
        )

    def PrefetchAttributeContainers(self, container_type, indexes):
        """Reads specific attribute containers into the read cache.

        Only event data attribute containers are prefetched, other attribute
        container types are ignored.

        Args:
          container_type (str): attribute container type.
          indexes (list[int]): attribute container indexes.

        Raises:
          OSError: when there is an error querying the storage file.
        """
        if container_type != self._CONTAINER_TYPE_EVENT_DATA:
            return

        row_numbers = sorted(
            {
                index + 1
                for index in indexes
                if not self._GetCachedAttributeContainer(container_type, index)
            }
        )
        if not row_numbers:
            return

        self._CommitWriteCache(container_type)
        self._EnsureContainerTypeLoaded(container_type)

        if not self._attribute_container_sequence_numbers[container_type.lower()]:
            return

        row_numbers_string = ", ".join(f"{row_number:d}" for row_number in row_numbers)
        query = (
            f"SELECT rowid, _data FROM {container_type:s} "
            f"WHERE rowid IN ({row_numbers_string:s})"
        )
        try:
            self._cursor.execute(query)
        except (sqlite3.InterfaceError, sqlite3.OperationalError) as exception:
            raise OSError(f"Unable to query storage file with error: {exception!s}")

        if self._storage_profiler:
            self._storage_profiler.StartTiming("prefetch_containers")

        try:
            rows = self._cursor.fetchall()

        finally:
            if self._storage_profiler:
                self._storage_profiler.StopTiming("prefetch_containers")

        for row in rows:
            container = self._CreateAttributeContainerFromRow(
                container_type, ["_data"], row, 1
            )
            identifier = containers_interface.AttributeContainerIdentifier(
                name=container_type, sequence_number=row[0]
            )
            container.SetIdentifier(identifier)

            self._CacheAttributeContainerByIndex(container, row[0] - 1)

    def SetSerializersProfiler(self, serializers_profiler):
        """Sets the serializers profiler.

        Args:
          serializers_profiler (SerializersProfiler): serializers profiler.
        """
        self._serializers_profiler = serializers_profiler
