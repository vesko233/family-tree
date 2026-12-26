import copy
import unittest

from src.family import (InvalidFamily, add_person, delete_person, describe, empty_family,
                        display_date, inferred, parse_date, relationship, validate)


class FamilyTests(unittest.TestCase):
    def setUp(self):
        self.family = empty_family()
        self.a, self.b, self.c, self.d = [add_person(self.family, first_name=name)
                                          for name in ("Renée", "Jo", "Мария", "Jo")]
        self.links = self.family["relationships"]

    def test_edit_and_delete_with_connections(self):
        self.assertEqual(len(self.family["people"]), 4)
        self.family["people"][self.a]["first_name"] = "Zoë"
        self.links += [relationship(self.a, "Child", self.b, "adoptive"),
                       relationship(self.c, "Marriage", self.a, "divorced"),
                       relationship(self.c, "Partnership", self.d, "current")]
        validate(self.family)
        delete_person(self.family, self.a)
        validate(self.family)
        self.assertNotIn(self.a, self.family["people"])
        self.assertEqual(self.family["relationships"], self.links[-1:])

    def test_multiple_partners_and_inverse_descriptions(self):
        self.links += [relationship(self.a, "Marriage", self.b, "divorced"),
                       relationship(self.a, "Marriage", self.c, "former"),
                       relationship(self.a, "Partnership", self.d, "current")]
        validate(self.family)
        self.assertEqual(describe(self.links[0], self.b), (self.a, "Marriage", "divorced"))
        self.links.append(relationship(self.b, "Partnership", self.a, "current"))
        with self.assertRaises(InvalidFamily):
            validate(self.family)

    def test_inference_without_extra_edges(self):
        self.links += [relationship(self.a, "Child", self.b, "unspecified"),
                       relationship(self.c, "Parent", self.b, "biological"),
                       relationship(self.b, "Child", self.d, "adoptive")]
        validate(self.family)
        self.assertEqual(describe(self.links[0], self.b), (self.a, "Parent", "unspecified"))
        self.assertEqual(inferred(self.family, self.a)["Grandchild"], {self.c, self.d})
        self.assertEqual(inferred(self.family, self.c)["Sibling"], {self.d})
        self.assertEqual(inferred(self.family, self.c)["Grandparent"], {self.a})
        self.assertEqual(len(self.links), 3)

    def test_bad_edges_and_indirect_ancestry_cycle(self):
        self.links.extend([relationship(self.a, "Child", self.b, "biological"),
                           relationship(self.b, "Child", self.c, "adoptive")])
        for bad in (relationship(self.b, "Parent", self.a, "adoptive"),
                    relationship(self.a, "Child", self.a, "unspecified"),
                    relationship(self.b, "Partnership", self.b, "current"),
                    relationship(self.a, "Parent", self.c, "biological"),
                    relationship(self.c, "Child", self.b, "adoptive"),
                    relationship(self.a, "Marriage", self.b, "divorced"),
                    relationship(self.a, "Child", "missing", "unspecified"),
                    relationship(self.c, "Child", self.d, "unknown"),
                    relationship(self.a, "Partnership", self.d, "divorced")):
            with self.subTest(edge=bad), self.assertRaises(InvalidFamily):
                validate({**self.family, "relationships": [*self.links, bad]})

    def test_invalid_load(self):
        for field, value in (("schema_version", 5), ("schema_version", True),
                             ("people", []), ("relationships", [{}])):
            with self.subTest(field=field), self.assertRaises(InvalidFamily):
                validate({**self.family, field:value})
        for field, value in (("profile_photo", "../escape"), ("profile_photo", "/tmp/file.png"),
                             ("photos", [None]), ("photos", "malformed"), ("first_name", 42),
                             ("middle_name", None), ("middle_name", 42), ("biography", "\ud800")):
            data = copy.deepcopy(self.family)
            data["people"][self.b][field] = value
            with self.subTest(field=field), self.assertRaises(InvalidFamily):
                validate(data)

    def test_day_first_dates_round_trip_at_the_known_precision(self):
        examples = (("", ""), ("1904", "1904"), ("08-1904", "1904-08"),
                    ("29-02-1904", "1904-02-29"), ("04-05-1910", "1910-05-04"))
        for entered, stored in examples:
            with self.subTest(entered=entered):
                self.assertEqual(parse_date(entered, "birth"), stored)
                self.assertEqual(display_date(stored), entered)
                self.assertEqual(parse_date(stored, "death"), stored)

    def test_day_first_dates_reject_invalid_calendar_values(self):
        for value in ("29-02-1900", "31-04-1990", "12-31-1989", "00-1921", "13-1980", "03-12-00"):
            with self.subTest(value=value), self.assertRaisesRegex(InvalidFamily, "death.*DD-MM-YYYY"):
                parse_date(value, "death")

    def test_partial_dates(self):
        person = self.family["people"][self.c]
        for born, died in (("", ""), ("1865", "1917-03"), ("2000-02-29", "2000"), ("1952-12", "")):
            person.update(birth_date=born, death_date=died)
            validate(self.family)
        for born, died in (("1971", "1950"), ("1900-02-29", ""), ("1980-13", ""),
                           ("1987-04", "1987-03-14"), ("0000", ""), ("12/4", "")):
            person.update(birth_date=born, death_date=died)
            with self.subTest(born=born), self.assertRaises(InvalidFamily):
                validate(self.family)
