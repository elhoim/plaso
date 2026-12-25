#!/usr/bin/env python3
"""Tests for the dtFabric format definition helper mix-in."""

import io
import os
import unittest

from dtfabric import errors as dtfabric_errors
from dtfabric.runtime import data_maps as dtfabric_data_maps
from dtfabric.runtime import fabric as dtfabric_fabric

from plaso.lib import dtfabric_helper
from plaso.lib import errors

from tests import test_lib


class ErrorBytesIO(io.BytesIO):
    """Bytes IO that errors."""

    # The following methods are part of the file-like object interface.
    # pylint: disable=invalid-name

    def read(self, size=None):  # pylint: disable=unused-argument
        """Reads bytes.

        Args:
          size (Optional[int]): number of bytes to read, where None represents
              all remaining bytes.

        Raises:
          OSError: for testing.
        """
        raise OSError("Unable to read for testing purposes.")


class ReadCountBytesIO(io.BytesIO):
    """Bytes IO that counts the number of reads.

    Attributes:
      number_of_reads (int): number of reads.
    """

    def __init__(self, data):
        """Initializes a bytes IO that counts the number of reads.

        Args:
          data (bytes): data.
        """
        super().__init__(data)
        self.number_of_reads = 0

    # The following methods are part of the file-like object interface.
    # pylint: disable=invalid-name

    def read(self, size=None):
        """Reads bytes.

        Args:
          size (Optional[int]): number of bytes to read, where None represents
              all remaining bytes.

        Returns:
          bytes: data read.
        """
        self.number_of_reads += 1
        return super().read(size)


class ErrorDataTypeMap(dtfabric_data_maps.DataTypeMap):
    """Data type map that errors."""

    def FoldByteStream(self, mapped_value, **unused_kwargs):
        """Folds the data type into a byte stream.

        Args:
          mapped_value (object): mapped value.

        Raises:
          FoldingError: for testing.
        """
        raise dtfabric_errors.FoldingError(
            "Unable to fold to byte stream for testing purposes."
        )

    def MapByteStream(self, byte_stream, **unused_kwargs):
        """Maps the data type on a byte stream.

        Args:
          byte_stream (bytes): byte stream.

        Raises:
          dtfabric.MappingError: for testing.
        """
        raise dtfabric_errors.MappingError(
            "Unable to map byte stream for testing purposes."
        )


class DtFabricHelperTest(test_lib.BaseTestCase):
    """dtFabric format definition helper mix-in tests."""

    # pylint: disable=protected-access

    _DATA_TYPE_FABRIC_DEFINITION = b"""\
name: uint32
type: integer
attributes:
  format: unsigned
  size: 4
  units: bytes
---
name: point3d
type: structure
attributes:
  byte_order: little-endian
members:
- name: x
  data_type: uint32
- name: y
  data_type: uint32
- name: z
  data_type: uint32
---
name: shape3d
type: structure
attributes:
  byte_order: little-endian
members:
- name: number_of_points
  data_type: uint32
- name: points
  type: sequence
  element_data_type: point3d
  number_of_elements: shape3d.number_of_points
---
name: char
type: integer
attributes:
  format: signed
  size: 1
  units: bytes
---
name: cstring
type: string
encoding: ascii
element_data_type: char
elements_terminator: "\\x00"
"""

    _DATA_TYPE_FABRIC = dtfabric_fabric.DataTypeFabric(
        yaml_definition=_DATA_TYPE_FABRIC_DEFINITION
    )

    def testFormatPackedIPv4Address(self):
        """Tests the _FormatPackedIPv4Address function."""
        test_helper = dtfabric_helper.DtFabricHelper()

        ip_address = test_helper._FormatPackedIPv4Address([0xC0, 0xA8, 0xCC, 0x62])
        self.assertEqual(ip_address, "192.168.204.98")

    def testFormatPackedIPv6Address(self):
        """Tests the _FormatPackedIPv6Address function."""
        test_helper = dtfabric_helper.DtFabricHelper()

        ip_address = test_helper._FormatPackedIPv6Address(
            [
                0x20,
                0x01,
                0x0D,
                0xB8,
                0x00,
                0x00,
                0x00,
                0x00,
                0x00,
                0x00,
                0xFF,
                0x00,
                0x00,
                0x42,
                0x83,
                0x29,
            ]
        )
        self.assertEqual(ip_address, "2001:0db8:0000:0000:0000:ff00:0042:8329")

    def testGetDataTypeMap(self):
        """Tests the _GetDataTypeMap function."""
        test_helper = dtfabric_helper.DtFabricHelper()

        with test_lib.TempDirectory() as temporary_directory:
            path = os.path.join(temporary_directory, "dtfabric.yaml")
            with open(path, "wb") as file_object:
                file_object.write(self._DATA_TYPE_FABRIC_DEFINITION)

            test_helper._fabric = test_helper._ReadDefinitionFile(path)

        data_type_map = test_helper._GetDataTypeMap("point3d")
        self.assertIsInstance(data_type_map, dtfabric_data_maps.StructureMap)

        point3d = data_type_map.MapByteStream(
            b"\x01\x00\x00\x00\x02\x00\x00\x00\x03\x00\x00\x00"
        )
        self.assertEqual((point3d.x, point3d.y, point3d.z), (1, 2, 3))

        # Test that the data type map is cached.
        self.assertIs(test_helper._GetDataTypeMap("point3d"), data_type_map)
        self.assertIs(test_helper._data_type_maps["point3d"], data_type_map)

        # Test with an undefined data type.
        data_type_map = test_helper._GetDataTypeMap("bogus")
        self.assertIsNone(data_type_map)

    def testReadData(self):
        """Tests the _ReadData function."""
        test_helper = dtfabric_helper.DtFabricHelper()

        file_object = io.BytesIO(b"\x01\x00\x00\x00\x02\x00\x00\x00\x03\x00\x00\x00")

        test_helper._ReadData(file_object, 0, 12)

        # Test with read ahead.
        data = test_helper._ReadData(file_object, 0, 4, read_ahead_size=4)
        self.assertEqual(data, b"\x01\x00\x00\x00\x02\x00\x00\x00")

        data = test_helper._ReadData(file_object, 8, 4, read_ahead_size=4)
        self.assertEqual(data, b"\x03\x00\x00\x00")

        # Test with missing file-like object.
        with self.assertRaises(ValueError):
            test_helper._ReadData(None, 0, 12)

        # Test with file-like object with insufficient data.
        file_object = io.BytesIO(b"\x01\x00\x00\x00\x02\x00\x00\x00\x03\x00\x00")

        with self.assertRaises(errors.ParseError):
            test_helper._ReadData(file_object, 0, 12)

        # Test with file-like object that raises a parse error.
        file_object = ErrorBytesIO(b"\x01\x00\x00\x00\x02\x00\x00\x00\x03\x00\x00\x00")

        with self.assertRaises(errors.ParseError):
            test_helper._ReadData(file_object, 0, 12)

    def testReadDefinitionFile(self):
        """Tests the _ReadDefinitionFile function."""
        test_helper = dtfabric_helper.DtFabricHelper()

        self.assertIsNone(test_helper._fabric)

        with test_lib.TempDirectory() as temporary_directory:
            path = os.path.join(temporary_directory, "dtfabric.yaml")
            with open(path, "wb") as file_object:
                file_object.write(self._DATA_TYPE_FABRIC_DEFINITION)

            fabric = test_helper._ReadDefinitionFile(path)

        self.assertIsInstance(fabric, dtfabric_fabric.DataTypeFabric)

        data_type_map = fabric.CreateDataTypeMap("shape3d")
        self.assertIsNotNone(data_type_map)

        # Test without a path.
        self.assertIsNone(test_helper._ReadDefinitionFile(None))
        self.assertIsNone(test_helper._ReadDefinitionFile(""))

    def testReadStructureFromByteStream(self):
        """Tests the _ReadStructureFromByteStream function."""
        test_helper = dtfabric_helper.DtFabricHelper()

        data_type_map = self._DATA_TYPE_FABRIC.CreateDataTypeMap("point3d")

        test_helper._ReadStructureFromByteStream(
            b"\x01\x00\x00\x00\x02\x00\x00\x00\x03\x00\x00\x00", 0, data_type_map
        )

        # Test with missing byte stream.
        with self.assertRaises(ValueError):
            test_helper._ReadStructureFromByteStream(None, 0, data_type_map)

        # Test with missing data map type.
        with self.assertRaises(ValueError):
            test_helper._ReadStructureFromByteStream(
                b"\x01\x00\x00\x00\x02\x00\x00\x00\x03\x00\x00\x00", 0, None
            )

        # Test with data type map that raises an dtfabric.MappingError.
        data_type_map = ErrorDataTypeMap(None)

        with self.assertRaises(errors.ParseError):
            test_helper._ReadStructureFromByteStream(
                b"\x01\x00\x00\x00\x02\x00\x00\x00\x03\x00\x00\x00", 0, data_type_map
            )

    def testReadStructureFromFileObject(self):
        """Tests the _ReadStructureFromFileObject function."""
        test_helper = dtfabric_helper.DtFabricHelper()

        file_object = io.BytesIO(b"\x01\x00\x00\x00\x02\x00\x00\x00\x03\x00\x00\x00")

        data_type_map = self._DATA_TYPE_FABRIC.CreateDataTypeMap("point3d")
        test_helper._ReadStructureFromFileObject(file_object, 0, data_type_map)

        file_object = io.BytesIO(
            b"\x03\x00\x00\x00"
            b"\x01\x00\x00\x00\x02\x00\x00\x00\x03\x00\x00\x00"
            b"\x04\x00\x00\x00\x05\x00\x00\x00\x06\x00\x00\x00"
            b"\x06\x00\x00\x00\x07\x00\x00\x00\x08\x00\x00\x00"
        )

        data_type_map = self._DATA_TYPE_FABRIC.CreateDataTypeMap("shape3d")
        test_helper._ReadStructureFromFileObject(file_object, 0, data_type_map)

    def testReadStructureFromFileObjectWithReadAhead(self):
        """Tests the _ReadStructureFromFileObject function with read ahead."""
        test_helper = dtfabric_helper.DtFabricHelper()

        data_type_map = self._DATA_TYPE_FABRIC.CreateDataTypeMap("cstring")

        for string_size in (0, 1, 255, 256, 257, 5000):
            string = "a" * string_size
            data = b"".join([b"\xff", string.encode("ascii"), b"\x00", b"b" * 1000])
            file_object = ReadCountBytesIO(data)

            result, data_size = test_helper._ReadStructureFromFileObject(
                file_object, 1, data_type_map
            )
            self.assertEqual(result, string)
            self.assertEqual(data_size, string_size + 1)
            self.assertEqual(file_object.tell(), string_size + 2)
            self.assertLess(file_object.number_of_reads, 10)

        # Test with a string at the end of the file.
        file_object = io.BytesIO(b"abc\x00")

        result, data_size = test_helper._ReadStructureFromFileObject(
            file_object, 0, data_type_map
        )
        self.assertEqual(result, "abc")
        self.assertEqual(data_size, 4)
        self.assertEqual(file_object.tell(), 4)

        # Test with a string without a terminator.
        file_object = io.BytesIO(b"abc")

        with self.assertRaises(errors.ParseError):
            test_helper._ReadStructureFromFileObject(file_object, 0, data_type_map)

        # Test with a structure followed by other data.
        file_object = io.BytesIO(
            b"\x01\x00\x00\x00"
            b"\x01\x00\x00\x00\x02\x00\x00\x00\x03\x00\x00\x00"
            b"\xff\xff\xff\xff"
        )
        data_type_map = self._DATA_TYPE_FABRIC.CreateDataTypeMap("shape3d")

        result, data_size = test_helper._ReadStructureFromFileObject(
            file_object, 0, data_type_map
        )
        self.assertEqual(len(result.points), 1)
        self.assertEqual(data_size, 16)
        self.assertEqual(file_object.tell(), 16)


if __name__ == "__main__":
    unittest.main()
