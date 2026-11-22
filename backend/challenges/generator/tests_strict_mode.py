"""Call 1's reply schema stays within what OpenAI's strict structured outputs accept, for every sim, and a card
that would break it is refused in code before any call (schema.strict_problems, schema.card_problems).

The limits are the older, stricter published ones. A one-off manual check on 2026-11-22 (a script run once by
hand, not part of the code or the tests): OpenAI accepted the reply schema of all five sims under strict mode
(DESIGN §3 step 2)."""

from django.test import SimpleTestCase, TestCase

from ..models import Simulation
from . import schema
from .brief import Card


class EverySimTests(TestCase):
    fixtures = ["examples"]

    def test_every_sims_reply_schema_is_within_strict_mode(self):
        self.assertEqual(Simulation.objects.count(), 5)
        for sim in Simulation.objects.order_by("pk"):
            with self.subTest(sim.title):
                self.assertEqual(schema.card_problems(Card(sim)), [])

    def test_the_sizes_measured_for_the_five_sims(self):
        for sim in Simulation.objects.order_by("pk"):
            with self.subTest(sim.title):
                deepest, properties, enums, chars = schema.measure(schema.reply_schema(Card(sim)))
                self.assertEqual(deepest, schema.MAX_NESTING, "five levels: reply, slot, candidate, choice, option")
                self.assertLessEqual(properties, 50)
                self.assertLessEqual(enums, 30)
                self.assertLess(chars, 1000)

    def test_a_card_with_very_many_controls_is_refused_before_any_call(self):
        many = [{"name": f"knob_{i}", "label": f"Knob {i}", "unit": "m", "min": 0, "max": 1} for i in range(80)]
        big = Simulation.objects.create(title="Big", parameters=many, readouts=[{"name": "r", "label": "R", "unit": "m"}])
        problems = schema.card_problems(Card(big))
        self.assertTrue(any("properties, over 100" in p for p in problems), problems)


class CheckerTests(SimpleTestCase):
    """strict_problems notices each thing strict mode refuses."""

    def ok(self):
        return schema.obj(a=schema.string(), b={"type": "string", "enum": ["x", "y"]})

    def test_a_strict_schema_has_no_problems(self):
        self.assertEqual(schema.strict_problems(self.ok()), [])

    def test_an_optional_property(self):
        node = self.ok()
        node["required"] = ["a"]
        self.assertTrue(any("isn't strict" in p for p in schema.strict_problems(node)))

    def test_extra_properties_allowed(self):
        node = self.ok()
        node["additionalProperties"] = True
        self.assertTrue(any("isn't strict" in p for p in schema.strict_problems(node)))

    def test_an_unsupported_keyword(self):
        node = self.ok()
        node["properties"]["a"]["minLength"] = 3
        self.assertTrue(any("minLength" in p for p in schema.strict_problems(node)))

    def test_an_empty_enum(self):
        node = schema.obj(a={"type": "string", "enum": []})
        self.assertTrue(any("empty list" in p for p in schema.strict_problems(node)))

    def test_too_deep(self):
        node = schema.string()
        for _ in range(schema.MAX_NESTING + 1):
            node = schema.obj(inner=node)
        self.assertTrue(any("levels deep" in p for p in schema.strict_problems(node)))

    def test_too_many_enum_values(self):
        node = schema.obj(a={"type": "string", "enum": [f"v{i}" for i in range(schema.MAX_ENUM_VALUES + 1)]})
        self.assertTrue(any("allowed values" in p for p in schema.strict_problems(node)))

    def test_nesting_inside_any_of_and_arrays_is_counted(self):
        self.assertEqual(schema.measure(schema.obj(a=schema.nullable(schema.obj(b=schema.array(schema.obj(c=schema.string()))))))[0], 3)
