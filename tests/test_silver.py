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
        p = parse('{ "Year": 2022, "Copy": [Year, 1] }')
        self.assertEqual(p.data["Copy"], [2022, 1])

    def test_typed_field_rejects_wrong_value(self):
        with self.assertRaisesRegex(SilverError, "must be Number"):
            parse('struct P { age: Number }\n{ "x": P { age: "old" } }')

    def test_unknown_struct_reports_the_line(self):
        with self.assertRaisesRegex(SilverError, "line 2: unknown struct `Dog`"):
            parse('{\n "x": Dog { name: "Rex" } }')

    def test_default_is_an_expression_over_fields_and_keys(self):
        p = parse('struct P { a, b = a * 2 + n, c = -(b - 10) / 2 }\n{ "n": 1, "x": P { a: 3 } }')
        self.assertEqual(p.data["x"].values, {"a": 3, "b": 7, "c": 1.5})

    def test_bad_default_fails_where_it_is_written(self):
        with self.assertRaisesRegex(SilverError, "line 3: `year born` is not a field of `P`"):
            parse("struct P {\n  age,\n  next = year born + 1,\n}")

    def test_array_values_need_commas(self):
        with self.assertRaisesRegex(SilverError, r"line 1: expected `\]`, found `2`"):
            parse('{ "x": [1 2] }')


if __name__ == "__main__":
    unittest.main()
