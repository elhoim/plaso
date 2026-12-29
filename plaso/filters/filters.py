"""The event filter expression parser filter classes."""

import abc
import codecs
import json
import re

from dfdatetime import interface as dfdatetime_interface

from plaso.containers import artifacts
from plaso.containers import events
from plaso.filters import logger
from plaso.filters import value_types
from plaso.lib import errors


class Filter:
    """Filter interface.

    Attributes:
      args (list[object]): arguments provided to the filter.
    """

    def __init__(self, arguments=None):
        """Initializes a filter.

        Implementations expanders are provided by subclassing ValueExpander.

        Args:
          arguments (Optional[object]): arguments.
        """
        logger.debug(f"Adding {arguments!s}")

        super().__init__()
        self.args = arguments or []

    def _CopyValueToString(self, value):
        """Copies an event filter value to a string.

        Args:
          value (list|int|bytes|str): value to convert.

        Returns:
          str: string representation of the argument.
        """
        if isinstance(value, list):
            value = [self._CopyValueToString(item) for item in value]
            return "".join(value)

        if isinstance(value, int):
            value = f"{value:d}"

        if not isinstance(value, str):
            return codecs.decode(value, "utf8", "ignore")
        return value

    # pylint: disable=unused-argument
    def CanMatch(self, data_type, serialized_data=None):
        """Determines if events of specific event data can match the filter.

        This is used to skip events without reading them. Note that events of event
        data that can match still need to be matched against the filter.

        Args:
          data_type (str): event data type.
          serialized_data (Optional[bytes]): JSON serialized event data or None if
              only the event data type should be checked.

        Returns:
          bool: False if no event of the event data matches the filter, True if
              an event could match.
        """
        return True

    # pylint: disable=unused-argument
    def CanMatchLabels(self, labels):
        """Determines if events with specific event tag labels can match the filter.

        Args:
          labels (list[str]): labels of the event tag or None if the event has no
              event tag.

        Returns:
          bool: False if no event with the labels matches the filter, True if an event
              could match.
        """
        return True

    def GetAlternatives(self):
        """Retrieves the filters of which at least one matches if this filter matches.

        Returns:
          list[Filter]: filters.
        """
        return [self]

    def GetTimestampBounds(self):
        """Retrieves the bounds of the timestamps of the events that can match.

        Returns:
          tuple[int, int]: inclusive lower and upper bound of the timestamps of
              the events that can match the filter, where None represents no bound.
        """
        return None, None

    # pylint: disable=redundant-returns-doc
    def GetTimestampDescriptions(self):
        """Retrieves the timestamp descriptions of the events that can match.

        Returns:
          set[str]: descriptions of the meaning of the timestamp of the events that can
              match the filter or None if the filter does not limit them.
        """
        return None

    @abc.abstractmethod
    def Matches(self, event, event_data, event_data_stream, event_tag):
        """Determines if the event, data and tag match the filter.

        Args:
          event (EventObject): event to compare against the filter.
          event_data (EventData): event data to compare against the filter.
          event_data_stream (EventDataStream): event data stream.
          event_tag (EventTag): event tag to compare against the filter.

        Returns:
          bool: True if the event, data and tag match the filter, False otherwise.
        """


class AndFilter(Filter):
    """A filter that performs a boolean AND on the arguments.

    Note that if no conditions are passed, all objects will pass.
    """

    def CanMatch(self, data_type, serialized_data=None):
        """Determines if events of specific event data can match the filter.

        Args:
          data_type (str): event data type.
          serialized_data (Optional[bytes]): JSON serialized event data or None if
              only the event data type should be checked.

        Returns:
          bool: False if no event of the event data matches the filter, True if
              an event could match.
        """
        return all(
            sub_filter.CanMatch(data_type, serialized_data) for sub_filter in self.args
        )

    def CanMatchLabels(self, labels):
        """Determines if events with specific event tag labels can match the filter.

        Args:
          labels (list[str]): labels of the event tag or None if the event has no
              event tag.

        Returns:
          bool: False if no event with the labels matches the filter, True if an event
              could match.
        """
        return all(sub_filter.CanMatchLabels(labels) for sub_filter in self.args)

    def GetTimestampBounds(self):
        """Retrieves the bounds of the timestamps of the events that can match.

        Returns:
          tuple[int, int]: inclusive lower and upper bound of the timestamps of
              the events that can match the filter, where None represents no bound.
        """
        lower_bound = None
        upper_bound = None
        for sub_filter in self.args:
            sub_lower_bound, sub_upper_bound = sub_filter.GetTimestampBounds()
            if sub_lower_bound is not None:
                if lower_bound is None or sub_lower_bound > lower_bound:
                    lower_bound = sub_lower_bound

            if sub_upper_bound is not None:
                if upper_bound is None or sub_upper_bound < upper_bound:
                    upper_bound = sub_upper_bound

        return lower_bound, upper_bound

    def GetTimestampDescriptions(self):
        """Retrieves the timestamp descriptions of the events that can match.

        Returns:
          set[str]: descriptions of the meaning of the timestamp of the events that can
              match the filter or None if the filter does not limit them.
        """
        for sub_filter in self.args:
            timestamp_descriptions = sub_filter.GetTimestampDescriptions()
            if timestamp_descriptions is not None:
                return timestamp_descriptions

        return None

    def Matches(self, event, event_data, event_data_stream, event_tag):
        """Determines if the event, data and tag match the filter.

        Args:
          event (EventObject): event to compare against the filter.
          event_data (EventData): event data to compare against the filter.
          event_data_stream (EventDataStream): event data stream.
          event_tag (EventTag): event tag to compare against the filter.

        Returns:
          bool: True if the event, data and tag match the filter, False otherwise.
        """
        for sub_filter in self.args:
            match = sub_filter.Matches(event, event_data, event_data_stream, event_tag)
            if not match:
                return False
        return True


class OrFilter(Filter):
    """A filter that performs a boolean OR on the arguments.

    Note that if no conditions are passed, all objects will pass.
    """

    def CanMatch(self, data_type, serialized_data=None):
        """Determines if events of specific event data can match the filter.

        Args:
          data_type (str): event data type.
          serialized_data (Optional[bytes]): JSON serialized event data or None if
              only the event data type should be checked.

        Returns:
          bool: False if no event of the event data matches the filter, True if
              an event could match.
        """
        return not self.args or any(
            sub_filter.CanMatch(data_type, serialized_data) for sub_filter in self.args
        )

    def CanMatchLabels(self, labels):
        """Determines if events with specific event tag labels can match the filter.

        Args:
          labels (list[str]): labels of the event tag or None if the event has no
              event tag.

        Returns:
          bool: False if no event with the labels matches the filter, True if an event
              could match.
        """
        return not self.args or any(
            sub_filter.CanMatchLabels(labels) for sub_filter in self.args
        )

    def GetAlternatives(self):
        """Retrieves the filters of which at least one matches if this filter matches.

        Returns:
          list[Filter]: filters.
        """
        if not self.args:
            return [self]

        return [
            alternative
            for sub_filter in self.args
            for alternative in sub_filter.GetAlternatives()
        ]

    def GetTimestampDescriptions(self):
        """Retrieves the timestamp descriptions of the events that can match.

        Returns:
          set[str]: descriptions of the meaning of the timestamp of the events that can
              match the filter or None if the filter does not limit them.
        """
        sets_of_timestamp_descriptions = [
            sub_filter.GetTimestampDescriptions() for sub_filter in self.args
        ]
        if not self.args or None in sets_of_timestamp_descriptions:
            return None

        return set().union(*sets_of_timestamp_descriptions)

    def Matches(self, event, event_data, event_data_stream, event_tag):
        """Determines if the event, data and tag match the filter.

        Args:
          event (EventObject): event to compare against the filter.
          event_data (EventData): event data to compare against the filter.
          event_data_stream (EventDataStream): event data stream.
          event_tag (EventTag): event tag to compare against the filter.

        Returns:
          bool: True if the event, data and tag match the filter, False otherwise.
        """
        if not self.args:
            return True

        for sub_filter in self.args:
            match = sub_filter.Matches(event, event_data, event_data_stream, event_tag)
            if match:
                return True
        return False


class Operator(Filter):
    """Interface for filters that represent operators."""

    @abc.abstractmethod
    def Matches(self, event, event_data, event_data_stream, event_tag):
        """Determines if the event, data and tag match the filter.

        Args:
          event (EventObject): event to compare against the filter.
          event_data (EventData): event data to compare against the filter.
          event_data_stream (EventDataStream): event data stream.
          event_tag (EventTag): event tag to compare against the filter.

        Returns:
          bool: True if the event, data and tag match the filter, False otherwise.
        """


class IdentityFilter(Operator):
    """A filter which always evaluates to True."""

    def Matches(self, event, event_data, event_data_stream, event_tag):
        """Determines if the event, data and tag match the filter.

        Args:
          event (EventObject): event to compare against the filter.
          event_data (EventData): event data to compare against the filter.
          event_data_stream (EventDataStream): event data stream.
          event_tag (EventTag): event tag to compare against the filter.

        Returns:
          bool: True if the event, data and tag match the filter, False otherwise.
        """
        return True


class BinaryOperator(Operator):
    """Interface for binary operators.

    Attributes:
      left_operand (object): left hand operand.
      right_operand (object): right hand operand.
    """

    def __init__(self, arguments=None, **kwargs):
        """Initializes a binary operator.

        Args:
          arguments (Optional[list[str, object]]): operands of the filter.

        Raises:
          InvalidNumberOfOperands: if the number of operands provided is not
              supported.
        """
        number_of_arguments = len(arguments)
        if number_of_arguments != 2:
            class_name = self.__class__.__name__
            raise errors.InvalidNumberOfOperands(
                f"{class_name:s} only supports 2 operands, provided were "
                f"{number_of_arguments:d} operands."
            )

        super().__init__(arguments=arguments, **kwargs)
        self.left_operand = arguments[0]
        self.right_operand = arguments[1]

    @abc.abstractmethod
    def Matches(self, event, event_data, event_data_stream, event_tag):
        """Determines if the event, data and tag match the filter.

        Args:
          event (EventObject): event to compare against the filter.
          event_data (EventData): event data to compare against the filter.
          event_data_stream (EventDataStream): event data stream.
          event_tag (EventTag): event tag to compare against the filter.

        Returns:
          bool: True if the event, data and tag match the filter, False otherwise.
        """


class GenericBinaryOperator(BinaryOperator):
    """Shared functionality for common binary operators."""

    # Attributes that are stored in the event attribute container.
    _EVENT_ATTRIBUTE_NAMES = frozenset(["timestamp", "timestamp_desc"])

    # Whether the operator bounds the timestamp of matching events from below
    # or above, when used to compare the timestamp attribute.
    _BOUNDS_TIMESTAMP_FROM_BELOW = False
    _BOUNDS_TIMESTAMP_FROM_ABOVE = False

    _UNSUPPORTED_ATTRIBUTE_NAMES = frozenset(
        ["message", "parser", "source", "source_long", "source_short", "sourcetype"]
    )

    # Attributes that are not, or not only, stored in the serialized event data. Note
    # that this includes attributes that have a value if they are not serialized, such
    # as _corrupted and _recovered in storage files created by older versions.
    _NON_EVENT_DATA_ATTRIBUTE_NAMES = (
        frozenset(["tag"])
        | _EVENT_ATTRIBUTE_NAMES
        | _UNSUPPORTED_ATTRIBUTE_NAMES
        | frozenset(events.EventDataStream.SCHEMA)
        | frozenset(dir(events.EventData()))
    )

    def __init__(self, arguments=None, **kwargs):
        """Initializes a generic binary operator.

        Args:
          arguments (Optional[list[str, object]]): operands of the filter.
        """
        super().__init__(arguments=arguments, **kwargs)
        self._bool_value = True
        self._serialized_attribute_name = json.dumps(self.left_operand).encode("utf-8")
        self._serialized_values = self._GetSerializedValues()
        self._event_data_stream = None
        self._event_data_stream_attribute_names = frozenset()

        if self.left_operand in self._UNSUPPORTED_ATTRIBUTE_NAMES:
            logger.warning(
                f"Expansion of {self.left_operand:s} in event filter no longer "
                f"supported"
            )

    @abc.abstractmethod
    def _CompareValue(self, event_value, filter_value):
        """Compares two values with the operator.

        Args:
          event_value (object): value retrieved from the event.
          filter_value (object): value defined by the filter.

        Returns:
          bool: True if the values match according to the operator, False otherwise.
        """

    def _CanMatchSerializedValue(self, serialized_data):
        """Determines if a value in the serialized event data can match.

        Args:
          serialized_data (bytes): JSON serialized event data.

        Returns:
          bool: False if the serialized event data does not contain a value for which
              _CompareValue returns True, True if it could contain such a value.
        """
        return all(value in serialized_data for value in self._serialized_values)

    def _GetEventDataStreamAttributeNames(self, event_data_stream):
        """Retrieves the attribute names of an event data stream.

        The names of the most recently seen event data stream are cached, since
        consecutive events typically share the same event data stream.

        Args:
          event_data_stream (EventDataStream): event data stream.

        Returns:
          frozenset[str]: attribute names of the event data stream.
        """
        if event_data_stream is not self._event_data_stream:
            self._event_data_stream = event_data_stream
            self._event_data_stream_attribute_names = frozenset(
                event_data_stream.GetAttributeNames()
            )

        return self._event_data_stream_attribute_names

    def _GetSerializedValues(self):
        """Retrieves the values that serialized event data that can match contains.

        Returns:
          list[bytes]: JSON serialized values, which is empty if these cannot be
              determined from the right operand.
        """
        return []

    def _GetValue(
        self, attribute_name, event, event_data, event_data_stream, event_tag
    ):
        """Retrieves the value of a specific event, data or tag attribute.

        Args:
          attribute_name (str): name of the attribute to retrieve the value from.
          event (EventObject): event to retrieve the value from.
          event_data (EventData): event data to retrieve the value from.
          event_data_stream (EventDataStream): event data stream.
          event_tag (EventTag): event tag to retrieve the value from.

        Returns:
          object: attribute value or None if not available.
        """
        if attribute_name in self._EVENT_ATTRIBUTE_NAMES:
            attribute_value = getattr(event, attribute_name, None)
            if attribute_value is not None:
                # Make sure timestamp attribute values are (dfDateTime) date time
                # objects.
                # TODO: remove when timestamp values are (de)serialized as dfDateTime
                # objects.
                if attribute_name == "timestamp" and not isinstance(
                    attribute_value,
                    (
                        dfdatetime_interface.DateTimeValues,
                        value_types.DateTimeValueType,
                    ),
                ):
                    attribute_value = value_types.DateTimeValueType(attribute_value)

        elif (
            event_data_stream
            and attribute_name
            in self._GetEventDataStreamAttributeNames(event_data_stream)
        ):
            attribute_value = getattr(event_data_stream, attribute_name, None)

        elif attribute_name == "tag":
            attribute_value = getattr(event_tag, "labels", None)

        else:
            attribute_value = getattr(event_data, attribute_name, None)

        return attribute_value

    def CanMatch(self, data_type, serialized_data=None):
        """Determines if events of specific event data can match the filter.

        Args:
          data_type (str): event data type.
          serialized_data (Optional[bytes]): JSON serialized event data or None if
              only the event data type should be checked.

        Returns:
          bool: False if no event of the event data matches the filter, True if
              an event could match.
        """
        if self.left_operand == "data_type":
            return self._CompareValue(data_type, self.right_operand) == self._bool_value

        # Note that a negated operator matches event data without the attribute.
        if (
            serialized_data is None
            or not self._bool_value
            or self.left_operand in self._NON_EVENT_DATA_ATTRIBUTE_NAMES
        ):
            return True

        return (
            self._serialized_attribute_name in serialized_data
            and self._CanMatchSerializedValue(serialized_data)
        )

    def GetTimestampBounds(self):
        """Retrieves the bounds of the timestamps of the events that can match.

        Returns:
          tuple[int, int]: inclusive lower and upper bound of the timestamps of
              the events that can match the filter, where None represents no bound.
        """
        if (
            self.left_operand != "timestamp"
            or not self._bool_value
            or not isinstance(self.right_operand, dfdatetime_interface.DateTimeValues)
        ):
            return None, None

        try:
            timestamp = self.right_operand.GetPlasoTimestamp()
        except ValueError:
            timestamp = None

        if timestamp is None:
            return None, None

        # The comparison of date and time values is not limited to microsecond
        # precision, hence the bounds are widened by 1 microsecond.
        lower_bound = None
        if self._BOUNDS_TIMESTAMP_FROM_BELOW:
            lower_bound = timestamp - 1

        upper_bound = None
        if self._BOUNDS_TIMESTAMP_FROM_ABOVE:
            upper_bound = timestamp + 1

        return lower_bound, upper_bound

    def CanMatchLabels(self, labels):
        """Determines if events with specific event tag labels can match the filter.

        Args:
          labels (list[str]): labels of the event tag or None if the event has no
              event tag.

        Returns:
          bool: False if no event with the labels matches the filter, True if an event
              could match.
        """
        if self.left_operand != "tag":
            return True

        if labels is None:
            return not self._bool_value

        return self._CompareValue(labels, self.right_operand) == self._bool_value

    def FlipBool(self):
        """Negates the internal boolean value attribute."""
        logger.debug("Negative matching.")
        self._bool_value = not self._bool_value

    def Matches(self, event, event_data, event_data_stream, event_tag):
        """Determines if the event, data and tag match the filter.

        Args:
          event (EventObject): event to compare against the filter.
          event_data (EventData): event data to compare against the filter.
          event_data_stream (EventDataStream): event data stream.
          event_tag (EventTag): event tag to compare against the filter.

        Returns:
          bool: True if the event, data and tag match the filter, False otherwise.
        """
        value = self._GetValue(
            self.left_operand, event, event_data, event_data_stream, event_tag
        )

        if value is not None and self._CompareValue(value, self.right_operand):
            return self._bool_value
        return not self._bool_value


class EqualsOperator(GenericBinaryOperator):
    """Equals (==) operator."""

    _BOUNDS_TIMESTAMP_FROM_BELOW = True
    _BOUNDS_TIMESTAMP_FROM_ABOVE = True

    # The largest integer that is known to be serialized without an exponent, also if
    # the value of the event is a floating-point.
    _MAXIMUM_SERIALIZED_INTEGER = 10**15

    def _CompareValue(self, event_value, filter_value):
        """Compares if two values are equal.

        Args:
          event_value (object): value retrieved from the event.
          filter_value (object): value defined by the filter.

        Returns:
          bool: True if the values are equal, False otherwise.
        """
        return event_value == filter_value

    def _GetSerializedValues(self):
        """Retrieves the values that serialized event data that can match contains.

        Returns:
          list[bytes]: JSON serialized values, which is empty if these cannot be
              determined from the right operand.
        """
        # Note that 0 and 1 are equal to a boolean value.
        if isinstance(self.right_operand, str) or (
            isinstance(self.right_operand, int)
            and 1 < abs(self.right_operand) < self._MAXIMUM_SERIALIZED_INTEGER
        ):
            return [json.dumps(self.right_operand).encode("utf-8")]

        return []

    def GetTimestampDescriptions(self):
        """Retrieves the timestamp descriptions of the events that can match.

        Returns:
          set[str]: descriptions of the meaning of the timestamp of the events that can
              match the filter or None if the filter does not limit them.
        """
        if (
            self.left_operand == "timestamp_desc"
            and self._bool_value
            and isinstance(self.right_operand, str)
        ):
            return {self.right_operand}

        return None


class NotEqualsOperator(GenericBinaryOperator):
    """Not equals (!=) operator."""

    def _CompareValue(self, event_value, filter_value):
        """Compares if two values are not equal.

        Args:
          event_value (object): value retrieved from the event.
          filter_value (object): value defined by the filter.

        Returns:
          bool: True if the values are not equal, False otherwise.
        """
        return event_value != filter_value

    def CanMatch(self, data_type, serialized_data=None):
        """Determines if events of specific event data can match the filter.

        Args:
          data_type (str): event data type.
          serialized_data (Optional[bytes]): JSON serialized event data or None if
              only the event data type should be checked.

        Returns:
          bool: False if no event of the event data matches the filter, True if
              an event could match.
        """
        if self.left_operand == "data_type":
            return super().CanMatch(data_type, serialized_data)

        # Note that this operator matches event data without the attribute.
        return True

    def Matches(self, event, event_data, event_data_stream, event_tag):
        """Determines if the event, data and tag match the filter.

        Args:
          event (EventObject): event to compare against the filter.
          event_data (EventData): event data to compare against the filter.
          event_data_stream (EventDataStream): event data stream.
          event_tag (EventTag): event tag to compare against the filter.

        Returns:
          bool: True if the event, data and tag match the filter, False otherwise.
        """
        value = self._GetValue(
            self.left_operand, event, event_data, event_data_stream, event_tag
        )

        if value is None or self._CompareValue(value, self.right_operand):
            return self._bool_value
        return not self._bool_value


class LessThanOperator(GenericBinaryOperator):
    """Less than (<) operator."""

    _BOUNDS_TIMESTAMP_FROM_ABOVE = True

    def _CompareValue(self, event_value, filter_value):
        """Compares if the event value is less than the second.

        Args:
          event_value (object): value retrieved from the event.
          filter_value (object): value defined by the filter.

        Returns:
          bool: True if the event value is less than the second, False otherwise.
        """
        try:
            return event_value < filter_value
        except TypeError:
            return False


class LessEqualOperator(GenericBinaryOperator):
    """Less than or equals (<=) operator."""

    _BOUNDS_TIMESTAMP_FROM_ABOVE = True

    def _CompareValue(self, event_value, filter_value):
        """Compares if the event value is less than or equals the second.

        Args:
          event_value (object): value retrieved from the event.
          filter_value (object): value defined by the filter.

        Returns:
          bool: True if the event value is than or equals the second, False
              otherwise.
        """
        try:
            return event_value <= filter_value
        except TypeError:
            return False


class GreaterThanOperator(GenericBinaryOperator):
    """Greater than (>) operator."""

    _BOUNDS_TIMESTAMP_FROM_BELOW = True

    def _CompareValue(self, event_value, filter_value):
        """Compares if the event value is greater than the second.

        Args:
          event_value (object): value retrieved from the event.
          filter_value (object): value defined by the filter.

        Returns:
          bool: True if the event value is greater than the second, False otherwise.
        """
        try:
            return event_value > filter_value
        except TypeError:
            return False


class GreaterEqualOperator(GenericBinaryOperator):
    """Greater than or equals (>=) operator."""

    _BOUNDS_TIMESTAMP_FROM_BELOW = True

    def _CompareValue(self, event_value, filter_value):
        """Compares if the event value is greater than or equals the second.

        Args:
          event_value (object): value retrieved from the event.
          filter_value (object): value defined by the filter.

        Returns:
          bool: True if the event value is greater than or equals the second, False
              otherwise.
        """
        try:
            return event_value >= filter_value
        except TypeError:
            return False


class Contains(GenericBinaryOperator):
    """Operator to determine if a value contains another value."""

    # Serialized characters, U+0130 and U+212a, of which the lower case value contains
    # an ASCII character.
    _LOWER_CASE_ASCII_CHARACTERS = (b"\\u0130", b"\\u212a")

    def _CanMatchSerializedValue(self, serialized_data):
        """Determines if a value in the serialized event data can match.

        Args:
          serialized_data (bytes): JSON serialized event data.

        Returns:
          bool: False if the serialized event data does not contain a value for which
              _CompareValue returns True, True if it could contain such a value.
        """
        if not self._serialized_values:
            return True

        if isinstance(self.right_operand, artifacts.PathArtifact):
            return super()._CanMatchSerializedValue(serialized_data)

        serialized_data = serialized_data.lower()
        return super()._CanMatchSerializedValue(serialized_data) or any(
            character in serialized_data
            for character in self._LOWER_CASE_ASCII_CHARACTERS
        )

    def _CompareValue(self, event_value, filter_value):
        """Compares if the second value is part of the first.

        Note that this method will do a case insensitive comparison if the first
        value is a string.

        Args:
          event_value (object): value retrieved from the event.
          filter_value (object): value defined by the filter.

        Returns:
          bool: True if the second value is part of the first, False otherwise.
        """
        try:
            if isinstance(filter_value, artifacts.PathArtifact):
                return filter_value.ContainedIn(event_value)

            if isinstance(event_value, str):
                return filter_value.lower() in event_value.lower()

            if isinstance(event_value, (list, tuple)) and isinstance(filter_value, str):
                filter_value_lower = filter_value.lower()
                return any(
                    isinstance(value, str) and filter_value_lower in value.lower()
                    for value in event_value
                )

            return filter_value in event_value
        except (AttributeError, TypeError):
            return False

    def _GetSerializedValues(self):
        """Retrieves the values that serialized event data that can match contains.

        Returns:
          list[bytes]: JSON serialized values, which is empty if these cannot be
              determined from the right operand.
        """
        if isinstance(self.right_operand, artifacts.PathArtifact):
            values = self.right_operand.path_segments
        elif isinstance(self.right_operand, str) and self.right_operand.isascii():
            values = [self.right_operand.lower()]
        else:
            values = []

        return [json.dumps(value)[1:-1].encode("utf-8") for value in values]


# TODO: Change to an N-ary Operator?
class InSet(GenericBinaryOperator):
    """Operator to determine if a value is part of another value."""

    def _CompareValue(self, event_value, filter_value):
        """Compares if the event value is part of the second.

        Note that this method will do a case insensitive string comparison if
        the event value is a string.

        Args:
          event_value (object): value retrieved from the event.
          filter_value (object): value defined by the filter.

        Returns:
          bool: True if the event value is part of the second, False otherwise.
        """
        try:
            if event_value in filter_value:
                return True
        except TypeError:
            pass

        # event_value might be an iterable
        # first we need to skip strings or we'll do silly things
        if isinstance(event_value, (bytes, str)):
            return False

        try:
            has_values = False
            for value in event_value:
                has_values = True
                if value not in filter_value:
                    return False
            return has_values
        except TypeError:
            return False


# TODO: is GenericBinaryOperator the most suitable super class here?
# Would BinaryOperator be a better fit?
class Regexp(GenericBinaryOperator):
    """Operator to determine if a value matches a regular expression.

    Attributes:
      compiled_re (???): compiled regular expression.
    """

    def __init__(self, arguments=None, **kwargs):
        """Initializes a regular expression operator.

        This operator uses case sensitive comparison.

        Args:
          arguments (Optional[object]): operands of the filter.

        Raises:
          ValueError: if the regular expression is malformed.
        """
        super().__init__(arguments=arguments, **kwargs)

        # Note that right_operand is not necessarily a string.
        logger.debug(f"Compiled: {self.right_operand!s}")

        try:
            expression = self._CopyValueToString(self.right_operand)
            compiled_re = re.compile(expression, re.DOTALL)
        except (re.error, TypeError):
            raise ValueError(
                f'Regular expression "{self.right_operand!s}" is malformed.'
            )

        self.compiled_re = compiled_re

    def _CompareValue(self, event_value, filter_value):
        """Compares if the event value matches a regular expression.

        Args:
          event_value (object): value retrieved from the event.
          filter_value (object): value defined by the filter.

        Returns:
          bool: True if the event value matches the regular expression, False
              otherwise.
        """
        try:
            string_value = self._CopyValueToString(event_value)
            if self.compiled_re.search(string_value):
                return True
        except TypeError:
            pass

        return False


class RegexpInsensitive(Regexp):
    """Operator to determine if a value matches a regular expression."""

    def __init__(self, arguments=None, **kwargs):
        """Initializes a regular expression operator.

        This operator uses case insensitive comparison.

        Args:
          arguments (Optional[object]): operands of the filter.

        Raises:
          ValueError: if the regular expression is malformed.
        """
        super().__init__(arguments=arguments, **kwargs)

        # Note that right_operand is not necessarily a string.
        logger.debug(f"Compiled: {self.right_operand!s}")

        try:
            expression = self._CopyValueToString(self.right_operand)
            compiled_re = re.compile(expression, re.I | re.DOTALL)
        except re.error:
            raise ValueError(
                f'Regular expression "{self.right_operand!s}" is malformed.'
            )

        self.compiled_re = compiled_re
