#!/usr/bin/env python3
"""Tests for the CLI argument helper interface."""

import locale
import sys
import unittest

from plaso.lib import errors

from tests.cli import test_lib as cli_test_lib
from tests.cli.helpers import test_lib


class HelperManagerTest(unittest.TestCase):
    """Tests the parsers manager."""

    # pylint: disable=protected-access

    def testParseNumericOption(self):
        """Tests the _ParseNumericOption function."""
        test_helper = test_lib.TestHelper()

        expected_option_value = 123
        options = cli_test_lib.TestOptions()
        options.test = expected_option_value

        option_value = test_helper._ParseNumericOption(options, "test")
        self.assertEqual(option_value, expected_option_value)

        options = cli_test_lib.TestOptions()

        option_value = test_helper._ParseNumericOption(options, "test")
        self.assertIsNone(option_value)

        option_value = test_helper._ParseNumericOption(
            options, "test", default_value=expected_option_value
        )
        self.assertEqual(option_value, expected_option_value)

        expected_option_value = 123.456
        options = cli_test_lib.TestOptions()
        options.test = expected_option_value

        option_value = test_helper._ParseNumericOption(options, "test")
        self.assertEqual(option_value, expected_option_value)

        options = cli_test_lib.TestOptions()
        options.test = b"abc"

        with self.assertRaises(errors.BadConfigOption):
            test_helper._ParseNumericOption(options, "test")

    def testParseStringOption(self):
        """Tests the _ParseStringOption function."""
        encoding = sys.stdin.encoding

        # Note that sys.stdin.encoding can be None.
        if not encoding:
            encoding = locale.getpreferredencoding()

        test_helper = test_lib.TestHelper()

        expected_option_value = "Test Unicode string"
        options = cli_test_lib.TestOptions()
        options.test = expected_option_value

        option_value = test_helper._ParseStringOption(options, "test")
        self.assertEqual(option_value, expected_option_value)

        options = cli_test_lib.TestOptions()

        option_value = test_helper._ParseStringOption(options, "test")
        self.assertIsNone(option_value)

        option_value = test_helper._ParseStringOption(
            options, "test", default_value=expected_option_value
        )
        self.assertEqual(option_value, expected_option_value)

        options = cli_test_lib.TestOptions()
        options.test = expected_option_value.encode(encoding)

        option_value = test_helper._ParseStringOption(options, "test")
        self.assertEqual(option_value, expected_option_value)

        if encoding and encoding == "UTF-8":
            options = cli_test_lib.TestOptions()
            options.test = (
                b"\xad\xfd\xab\x73\x99\xc7\xb4\x78\xd0\x8c\x8a\xee\x6d\x6a\xcb\x90"
            )

            with self.assertRaises(errors.BadConfigOption):
                test_helper._ParseStringOption(options, "test")

    def testParseStringOptionWithoutEncodingAndUnsupportedTypes(self):
        """Tests _ParseStringOption without a standard input encoding."""

        class _Input:
            """Standard input without an encoding."""

            encoding = None

        test_helper = test_lib.TestHelper()
        options = cli_test_lib.TestOptions()

        original_stdin = sys.stdin
        original_getpreferredencoding = locale.getpreferredencoding
        sys.stdin = _Input()
        try:
            # UTF-8 is used if there is no preferred encoding.
            for preferred_encoding, encoding in (
                ("iso-8859-1", "iso-8859-1"),
                (None, "utf-8"),
            ):
                locale.getpreferredencoding = (
                    lambda *unused_args, result=preferred_encoding: result
                )
                options.test = "t\u00e9st".encode(encoding)
                self.assertEqual(
                    test_helper._ParseStringOption(options, "test"), "t\u00e9st"
                )

            options.test = b"\xff"
            with self.assertRaisesRegex(errors.BadConfigOption, "Unable to convert"):
                test_helper._ParseStringOption(options, "test")

        finally:
            sys.stdin = original_stdin
            locale.getpreferredencoding = original_getpreferredencoding

        options.test = 1
        with self.assertRaisesRegex(errors.BadConfigOption, "string type required"):
            test_helper._ParseStringOption(options, "test")


if __name__ == "__main__":
    unittest.main()
