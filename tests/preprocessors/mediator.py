#!/usr/bin/env python3
"""Tests for the preprocess mediator."""

import unittest

from plaso.containers import artifacts
from plaso.preprocessors import mediator
from plaso.storage.fake import writer as fake_writer

from tests import test_lib as shared_test_lib


class PreprocessMediatorTest(shared_test_lib.BaseTestCase):
    """Tests for the preprocess mediator."""

    # pylint: disable=protected-access

    def testAddTimeZoneInformation(self):
        """Tests the AddTimeZoneInformation function."""
        storage_writer = fake_writer.FakeStorageWriter()
        test_mediator = mediator.PreprocessMediator(storage_writer)

        time_zone_artifact = artifacts.TimeZoneArtifact(
            localized_name="Eastern (standaardtijd)",
            mui_form="@tzres.dll,-112",
            name="Eastern Standard Time",
        )

        storage_writer.Open()

        try:
            test_mediator.AddTimeZoneInformation(time_zone_artifact)

            with self.assertRaises(KeyError):
                test_mediator.AddTimeZoneInformation(time_zone_artifact)

        finally:
            storage_writer.Close()

    def testProducePreprocessingWarning(self):
        """Tests the ProducePreprocessingWarning method."""
        storage_writer = fake_writer.FakeStorageWriter()
        test_mediator = mediator.PreprocessMediator(storage_writer)

        storage_writer.Open()

        try:
            test_mediator.ProducePreprocessingWarning("test_plugin", "test message")
        finally:
            storage_writer.Close()

    def testSetTimeZone(self):
        """Tests the SetTimeZone function."""
        storage_writer = fake_writer.FakeStorageWriter()
        test_mediator = mediator.PreprocessMediator(storage_writer)

        time_zone_artifact = artifacts.TimeZoneArtifact(
            localized_name="Eastern (standaardtijd)",
            mui_form="@tzres.dll,-112",
            name="Eastern Standard Time",
        )

        storage_writer.Open()

        try:
            test_mediator.AddTimeZoneInformation(time_zone_artifact)
        finally:
            storage_writer.Close()

        # Set an IANA time zone name.
        test_mediator.SetTimeZone("Europe/Zurich")
        self.assertEqual(test_mediator.time_zone.zone, "Europe/Zurich")

        # Set a Windows time zone name.
        test_mediator.SetTimeZone("Eastern Standard Time")
        self.assertEqual(test_mediator.time_zone.zone, "America/New_York")

        # Set a localized Windows time zone name.
        test_mediator.SetTimeZone("Eastern (standaardtijd)")
        self.assertEqual(test_mediator.time_zone.zone, "America/New_York")

        # Set a MUI form Windows time zone name.
        test_mediator.SetTimeZone("@tzres.dll,-112")
        self.assertEqual(test_mediator.time_zone.zone, "America/New_York")

        with self.assertRaises(ValueError):
            test_mediator.SetTimeZone("Bogus")

    def testAddWindowsEventLogProviderWithoutLogSources(self):
        """Tests AddWindowsEventLogProvider with a provider without log sources."""
        storage_writer = fake_writer.FakeStorageWriter()
        storage_writer.Open()

        try:
            test_mediator = mediator.PreprocessMediator(storage_writer)
            provider = artifacts.WindowsEventLogProviderArtifact()
            test_mediator.AddWindowsEventLogProvider(provider)

            self.assertEqual(
                storage_writer.GetNumberOfAttributeContainers(
                    "windows_eventlog_provider"
                ),
                0,
            )
        finally:
            storage_writer.Close()

    def testGetValues(self):
        """Tests the GetValues function."""
        test_mediator = mediator.PreprocessMediator(None)
        test_mediator.SetValue("keyboard_layout", "US")

        self.assertEqual(list(test_mediator.GetValues()), [("keyboard_layout", "US")])


if __name__ == "__main__":
    unittest.main()
