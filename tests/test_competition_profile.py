import unittest

from shotput_mlops.competition_profile import (
    CompetitionProfile,
    ConfirmationStatus,
    ProfileException,
    ProfileProvenance,
    SportClass,
    SportClassStatus,
)


class CompetitionProfileTests(unittest.TestCase):
    def confirmed_profile(self, **overrides) -> CompetitionProfile:
        values = {
            "governing_body": "Governing body supplied by event record",
            "rule_edition": "Edition supplied by event record",
            "rules_effective_date": "2026-09-01",
            "event": "Shot put",
            "age_group": "Open",
            "category": "Category supplied by event record",
            "sport_class": SportClass(
                status=SportClassStatus.CONFIRMED,
                value="Class supplied by athlete record",
                source_reference="athlete-classification-record",
                confirmed_by="reviewer-1",
                confirmed_at="2026-12-21T10:00:00Z",
            ),
            "actual_implement_mass_kg": 5.25,
            "mass_measurement_reference": "scale-record-42",
            "provenance": ProfileProvenance(
                status=ConfirmationStatus.CONFIRMED,
                source_type="competition_entry",
                source_reference="event-entry-42",
                confirmed_by="reviewer-1",
                confirmed_at="2026-12-21T10:00:00Z",
            ),
        }
        values.update(overrides)
        return CompetitionProfile(**values)

    def test_complete_profile_keeps_selected_class_distinct_from_measured_mass(self):
        profile = self.confirmed_profile()

        self.assertTrue(profile.rule_check_readiness().ready)
        serialized = profile.to_dict()
        self.assertEqual(serialized["sport_class"]["value"], "Class supplied by athlete record")
        self.assertEqual(serialized["actual_implement_mass_kg"], 5.25)
        self.assertNotEqual(
            serialized["sport_class"]["value"],
            serialized["actual_implement_mass_kg"],
        )

    def test_unknown_sport_class_withholds_profile_dependent_checks(self):
        profile = self.confirmed_profile(sport_class=SportClass())

        readiness = profile.rule_check_readiness()
        self.assertFalse(readiness.ready)
        self.assertIn("human_confirmed_sport_class_or_not_applicable", readiness.missing_inputs)
        self.assertIsNone(profile.sport_class.value)

    def test_missing_mass_withholds_profile_dependent_checks(self):
        profile = self.confirmed_profile(
            actual_implement_mass_kg=None,
            mass_measurement_reference=None,
        )

        readiness = profile.rule_check_readiness()
        self.assertFalse(readiness.ready)
        self.assertIn("actual_implement_mass_kg", readiness.missing_inputs)

    def test_empty_profile_does_not_default_missing_competition_context(self):
        readiness = CompetitionProfile().rule_check_readiness()

        self.assertFalse(readiness.ready)
        self.assertEqual(
            set(readiness.missing_inputs),
            {
                "governing_body", "rule_edition", "rules_effective_date", "event",
                "age_group", "category", "confirmed_profile_provenance",
                "actual_implement_mass_kg",
                "human_confirmed_sport_class_or_not_applicable",
            },
        )

    def test_not_applicable_class_requires_human_confirmation(self):
        with self.assertRaisesRegex(ValueError, "requires human confirmation"):
            SportClass(status=SportClassStatus.NOT_APPLICABLE)

        profile = self.confirmed_profile(
            sport_class=SportClass(
                status=SportClassStatus.NOT_APPLICABLE,
                source_reference="event-record-42",
                confirmed_by="reviewer-1",
                confirmed_at="2026-12-21T10:00:00Z",
            )
        )
        self.assertTrue(profile.rule_check_readiness().ready)

    def test_explicit_exception_retains_provenance_without_rule_text(self):
        exception = ProfileException(
            exception_id="approved-exception-1",
            source_reference="official-approval-record-1",
            confirmed_by="reviewer-1",
            confirmed_at="2026-12-21T10:00:00Z",
        )
        profile = self.confirmed_profile(exceptions=(exception,))

        serialized = profile.to_dict()
        self.assertEqual(
            serialized["exceptions"][0]["source_reference"],
            "official-approval-record-1",
        )

    def test_measured_mass_must_be_positive_and_have_a_measurement_reference(self):
        with self.assertRaisesRegex(ValueError, "positive finite number"):
            self.confirmed_profile(actual_implement_mass_kg=0)
        with self.assertRaisesRegex(ValueError, "requires mass_measurement_reference"):
            self.confirmed_profile(mass_measurement_reference=None)


if __name__ == "__main__":
    unittest.main()
