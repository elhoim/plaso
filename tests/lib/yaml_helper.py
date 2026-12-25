#!/usr/bin/env python3
"""Tests for the YAML helper."""

import io
import unittest

import yaml

from plaso.lib import yaml_helper

from tests import test_lib as shared_test_lib


class TestYAMLHelper(yaml_helper.YAMLHelper):
    """YAML helper without the libyaml based loader for testing."""

    _FAST_LOADER = None


class YAMLHelperTest(shared_test_lib.BaseTestCase):
    """Tests for the YAML helper."""

    def testReadDocuments(self):
        """Tests the ReadDocuments function."""
        yaml_data = "---\ntype: 'basic'\nvalues: [1, null]\n---\nname: 'My name'\n"
        expected_documents = [
            {"type": "basic", "values": [1, None]},
            {"name": "My name"},
        ]
        for helper_class in (yaml_helper.YAMLHelper, TestYAMLHelper):
            documents = list(helper_class.ReadDocuments(io.StringIO(yaml_data)))
            self.assertEqual(documents, expected_documents)

            # Test a value that is not supported by libyaml.
            documents = list(
                helper_class.ReadDocuments(io.StringIO("values: [name:, value]\n"))
            )
            self.assertEqual(documents, [{"values": [{"name": None}, "value"]}])

            with self.assertRaises(yaml.YAMLError):
                list(helper_class.ReadDocuments(io.StringIO("values: [name\n")))


if __name__ == "__main__":
    unittest.main()
