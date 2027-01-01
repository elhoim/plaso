#!/usr/bin/env python3
"""Tests for the event filter expression parser expression classes."""

import unittest

from plaso.filters import expressions
from plaso.lib import errors

from tests import test_lib as shared_test_lib


class ExpressionTest(shared_test_lib.BaseTestCase):
    """Tests the expression."""

    def testAddArgument(self):
        """Tests the AddArgument function."""
        expression = expressions.Expression()

        expression.AddArgument("argument1")

        with self.assertRaises(errors.ParseError):
            expression.AddArgument("argument2")

    def testSetAttribute(self):
        """Tests the SetAttribute function."""
        expression = expressions.Expression()

        expression.SetAttribute("attribute")

    def testSetOperator(self):
        """Tests the SetOperator function."""
        expression = expressions.Expression()

        expression.SetOperator("==")

    def testAddArgumentWithMultipleArguments(self):
        """Tests AddArgument of an expression that takes multiple arguments."""
        expression = expressions.Expression()
        expression.number_of_args = 2

        self.assertFalse(expression.AddArgument("argument1"))
        self.assertTrue(expression.AddArgument("argument2"))
        self.assertEqual(expression.args, ["argument1", "argument2"])


class BinaryExpressionTest(shared_test_lib.BaseTestCase):
    """Tests the binary expression."""

    def testAddOperands(self):
        """Tests the AddOperands function."""
        expression = expressions.BinaryExpression(operator="and")
        left_hand_expression = expressions.Expression()
        right_hand_expression = expressions.Expression()

        expression.AddOperands(left_hand_expression, right_hand_expression)

        with self.assertRaises(errors.ParseError):
            expression.AddOperands(None, right_hand_expression)

        with self.assertRaises(errors.ParseError):
            expression.AddOperands(left_hand_expression, None)

    def testCompile(self):
        """Tests the Compile function."""
        expression = expressions.BinaryExpression(operator="and")

        expression.Compile()

        expression = expressions.BinaryExpression()

        with self.assertRaises(errors.ParseError):
            expression.Compile()

    def testRepresentation(self):
        """Tests the string representation."""
        expression = expressions.BinaryExpression(operator="and")
        self.assertEqual(repr(expression), "and")

        left_hand_expression = expressions.EventExpression()
        left_hand_expression.SetAttribute("filename")
        left_hand_expression.SetOperator("is")
        left_hand_expression.AddArgument("a")

        right_hand_expression = expressions.EventExpression()
        right_hand_expression.SetAttribute("inode")
        right_hand_expression.SetOperator("==")
        right_hand_expression.AddArgument(1)

        expression.AddOperands(left_hand_expression, right_hand_expression)

        self.assertEqual(repr(expression), "(filename is ['a']) and inode == [1]")


class IdentityExpressionTest(shared_test_lib.BaseTestCase):
    """Tests identity expression."""

    def testCompile(self):
        """Tests the Compile function."""
        expression = expressions.IdentityExpression()
        expression.Compile()


class EventExpressionTest(shared_test_lib.BaseTestCase):
    """Tests the event expression."""

    # pylint: disable=protected-access

    def testCompile(self):
        """Tests the Compile function."""
        expression = expressions.EventExpression()
        expression.SetOperator("==")
        expression.AddArgument("first")
        expression.Compile()

        # Test missing operator.
        expression = expressions.EventExpression()
        expression.AddArgument("first")
        with self.assertRaises(errors.ParseError):
            expression.Compile()

        # Test unknown operator.
        expression = expressions.EventExpression()
        expression.SetOperator("bogus")
        expression.AddArgument("first")
        with self.assertRaises(errors.ParseError):
            expression.Compile()

        # Test missing arguments.
        expression = expressions.EventExpression()
        expression.SetOperator("==")
        with self.assertRaises(errors.InvalidNumberOfOperands):
            expression.Compile()

    def testNegate(self):
        """Tests the Negate function."""
        expression = expressions.EventExpression()
        self.assertTrue(expression._bool_value)

        expression.Negate()
        self.assertFalse(expression._bool_value)

    def testCompileWithDeprecatedAttributeAndDateTime(self):
        """Tests Compile with a deprecated alias and an invalid date and time."""
        expression = expressions.EventExpression()
        expression.SetAttribute("description")
        expression.SetOperator("is")
        expression.AddArgument("value")

        with self.assertLogs("filters", level="WARNING") as log_context:
            expression.Compile()

        self.assertIn(
            'Event filter alias: "description" no longer supported',
            "\n".join(log_context.output),
        )

        expression = expressions.EventExpression()
        expression.SetAttribute("timestamp")
        expression.SetOperator(">")
        expression.AddArgument("bogus")

        with self.assertRaises(errors.ParseError):
            expression.Compile()


if __name__ == "__main__":
    unittest.main()
