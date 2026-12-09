import json
import unittest
from pathlib import Path

from silver.lang import SilverError, parse, render

ASSETS = Path(__file__).parent.parent / "assets"


def program(name):
    return parse((ASSETS / name).read_text(encoding="utf-8"))


class Exports(unittest.TestCase):
    def test_json_keeps_every_array_value_and_number_types(self):
        data = json.loads(render(program("data_arrays.si"), "json"))
        self.assertEqual(data["Data"][-1], 2017)
        self.assertEqual(data["Data"][2]["age"], 24)
        self.assertEqual(data["Data"][2]["year of birth"], 1998)
        self.assertEqual(data["ano"], [2021])

    def test_yaml_struct_is_a_mapping(self):
        yaml = render(program("data_arrays.si"), "yaml")
        self.assertIn("  - first name: John\n    last name: Doe\n    age: 24\n", yaml)

    def test_raw_and_base(self):
        p = program("data_arrays.si")
        self.assertIn("Data : [ true, Hello world, [ John, Doe, 24, 1998 ], 2017 ]", render(p, "raw"))
        self.assertIn("Data [ Bool, Text, Person, Number ] : List", render(p, "base"))

    def test_nested_structs_and_arrays(self):
        family = json.loads(render(program("capsule.si"), "json"))["Family"]
        self.assertEqual(family["children"][0]["first name"], "Jamy")
        dates = json.loads(render(program("multi_array.si"), "json"))["Dates"]
        self.assertEqual(dates, ["11.7.2004", ["Silver", [17, False], True, 12.2], 2021])


class Language(unittest.TestCase):
    def test_reference_to_an_earlier_key(self):
        p = parse("{ 'Year' : 2022, 'Copy' : [Year 1] }")
        self.assertEqual(p.data["Copy"], [2022, 1])

    def test_typed_field_rejects_wrong_value(self):
        src = "< P: age . Number >\n{ 'x' : P[age='old'] }"
        with self.assertRaisesRegex(SilverError, "must be Number"):
            parse(src)

    def test_unknown_struct_reports_the_line(self):
        with self.assertRaisesRegex(SilverError, "line 2: unknown struct `Dog`"):
            parse("{\n 'x' : Dog[name='Rex'] }")


if __name__ == "__main__":
    unittest.main()
