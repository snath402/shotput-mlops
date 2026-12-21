import json
import unittest
from pathlib import Path

from shotput_mlops.techniques import (
    ATTEMPT_CONTEXTS,
    CONFIRMATION_PROVENANCES,
    LEGACY_PROTOCOL_ALIASES,
    TECHNIQUE_PROTOCOLS,
    TECHNIQUE_REGISTRY,
    get_protocol,
    select_protocol,
)


class TechniqueRegistryTests(unittest.TestCase):
    def test_registry_is_bounded_and_has_unique_stable_ids(self):
        ids = [protocol.id for protocol in TECHNIQUE_PROTOCOLS]

        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(ids), set(TECHNIQUE_REGISTRY))
        self.assertIn("unknown_unconfirmed", TECHNIQUE_REGISTRY)
        with self.assertRaises(TypeError):
            TECHNIQUE_REGISTRY["invented"] = TECHNIQUE_PROTOCOLS[0]
        with self.assertRaises(ValueError):
            get_protocol("invented")

    def test_legacy_standing_behavior_and_generic_standing_stay_distinct(self):
        self.assertEqual(LEGACY_PROTOCOL_ALIASES["standing"], "standing_power_position")
        self.assertEqual(get_protocol("standing").id, "standing_power_position")
        self.assertEqual(
            get_protocol("standing_unspecified").display_label,
            "Standing (Variant Unspecified)",
        )

    def test_terminology_variants_are_not_collapsed(self):
        self.assertNotEqual(get_protocol("half_glide").id, get_protocol("short_glide").id)
        self.assertNotEqual(get_protocol("full_turn").id, get_protocol("full_spin").id)
        self.assertEqual(get_protocol("half_glide").supported_contexts, ("training",))
        self.assertEqual(get_protocol("short_glide").supported_contexts, ATTEMPT_CONTEXTS)
        self.assertEqual(get_protocol("full_turn").supported_contexts, ("training",))
        self.assertEqual(get_protocol("full_spin").supported_contexts, ATTEMPT_CONTEXTS)

    def test_attempt_context_is_explicit_and_independent_of_protocol_hint(self):
        protocol = get_protocol("full_glide")
        self.assertEqual(protocol.supported_contexts, ATTEMPT_CONTEXTS)
        self.assertEqual(protocol.default_context_hint, "competition")
        with self.assertRaises(TypeError):
            select_protocol("full_glide")

        selected = select_protocol("full_glide", "training", "coach_confirmed")
        self.assertIs(selected.protocol, protocol)
        self.assertEqual(selected.context, "training")
        self.assertEqual(selected.confirmation_provenance, "coach_confirmed")
        self.assertEqual(protocol.default_context_hint, "competition")
        self.assertEqual(select_protocol("full_spin", "training").context, "training")
        with self.assertRaises(ValueError):
            select_protocol("half_glide", "competition")
        with self.assertRaises(ValueError):
            select_protocol("full_glide", "practice")
        with self.assertRaises(ValueError):
            select_protocol("full_glide", "competition", "video_inferred")
        with self.assertRaises(ValueError):
            select_protocol("unknown_unconfirmed", None, "coach_confirmed")

    def test_unknown_and_seated_setup_options_are_explicit(self):
        unknown = get_protocol("unknown_unconfirmed")
        self.assertIsNone(unknown.default_context_hint)
        self.assertEqual(
            select_protocol("unknown_unconfirmed", "training").context,
            "training",
        )
        self.assertIsNone(select_protocol("unknown_unconfirmed", None).context)
        self.assertEqual(
            get_protocol("seated_put_with_holding_bar").family,
            get_protocol("seated_put_without_holding_bar").family,
        )
        self.assertNotEqual(
            get_protocol("seated_put_with_holding_bar").id,
            get_protocol("seated_put_without_holding_bar").id,
        )

    def test_json_schema_enumerates_registry_and_confirmation_sources(self):
        schema_path = (
            Path(__file__).resolve().parents[1]
            / "configs"
            / "technique_profiles.schema.json"
        )
        schema = json.loads(schema_path.read_text(encoding="utf-8"))

        self.assertEqual(
            set(schema["properties"]["confirmation_provenance"]["enum"]),
            set(CONFIRMATION_PROVENANCES),
        )
        self.assertEqual(schema["properties"]["context"]["enum"], ["competition", "training", None])
        protocol_schema = schema["properties"]["protocol"]["properties"]
        self.assertEqual(
            set(protocol_schema["id"]["enum"]),
            set(TECHNIQUE_REGISTRY),
        )
        schema_options = {}
        for condition in schema["allOf"]:
            protocol_id = (
                condition["if"]["properties"]["protocol"]["properties"]["id"]["const"]
            )
            then_properties = condition["then"]["properties"]
            schema_options[protocol_id] = then_properties["protocol"]["properties"]
            selection_context_constraint = then_properties.get("context")
            protocol = TECHNIQUE_REGISTRY[protocol_id]
            if protocol.supported_contexts != ATTEMPT_CONTEXTS:
                self.assertEqual(
                    selection_context_constraint["enum"],
                    [*protocol.supported_contexts, None],
                )
            else:
                self.assertIsNone(selection_context_constraint)
        self.assertEqual(set(schema_options), set(TECHNIQUE_REGISTRY))
        for protocol in TECHNIQUE_PROTOCOLS:
            constraints = schema_options[protocol.id]
            self.assertEqual(constraints["family"]["const"], protocol.family)
            self.assertEqual(
                constraints["display_label"]["const"],
                protocol.display_label,
            )
            self.assertEqual(
                constraints["supported_contexts"]["const"],
                list(protocol.supported_contexts),
            )
            self.assertEqual(
                constraints["default_context_hint"]["const"],
                protocol.default_context_hint,
            )


if __name__ == "__main__":
    unittest.main()
