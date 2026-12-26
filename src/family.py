"""Version 1 of the family graph. All changes happen on a draft before saving."""

import re
from datetime import date
from uuid import uuid4

VERSION = 1
FIELDS = ("first_name", "middle_name", "last_name", "maiden_name", "birth_date", "death_date",
          "birth_place", "death_place", "biography", "notes")
PERSON_KEYS = set(FIELDS) | {"profile_photo", "photos"}
LEGACY_PERSON_KEYS = PERSON_KEYS - {"middle_name"}
PARENT_TYPES = ("biological", "adoptive", "unspecified")
PARTNER_TYPES = ("marriage", "partnership")
STATUSES = ("current", "former", "divorced")
ID_PATTERN = re.compile(r"[a-f0-9]{32}")
PHOTO_PATTERN = re.compile(r"photos/[a-f0-9]{32}\.png")


class InvalidFamily(ValueError):
    """A message suitable for displaying in an editor dialog."""


def empty_family():
    return {"schema_version": VERSION, "people": {}, "relationships": []}


def new_person(**fields):
    person = dict.fromkeys(FIELDS, "")
    person.update(profile_photo=None, photos=[])
    if fields.keys() - person.keys():
        raise InvalidFamily("Unrecognized personal information.")
    person.update(fields)
    return person


def add_person(family, **fields):
    person = new_person(**fields)
    key = uuid4().hex
    family["people"][key] = person
    return key


def full_name(person):
    return " ".join(filter(None, (person["first_name"], person["last_name"]))) or "Unnamed person"


def delete_person(family, key):
    del family["people"][key]
    family["relationships"] = [
        r for r in family["relationships"] if key not in (r["from"], r["to"])
    ]


def photo_paths(family):
    return {path for person in family["people"].values()
            for path in [person["profile_photo"], *person["photos"]] if path}


def relationship(key, role, other, detail):
    """A parent edge always points to the child. Couples have one unordered edge."""
    if role in ("Parent", "Child"):
        parent, child = (other, key) if role == "Parent" else (key, other)
        return {"kind": "parent", "from": parent, "to": child, "detail": detail}
    if role in ("Marriage", "Partnership"):
        return {"kind": role.lower(), "from": key, "to": other, "detail": detail}
    raise InvalidFamily("Choose a relationship.")


def describe(edge, key):
    """Describe the other person from the point of view of key."""
    other = edge["to"] if edge["from"] == key else edge["from"]
    if edge["kind"] == "parent":
        role = "Child" if edge["from"] == key else "Parent"
    else:
        role = edge["kind"].title()
    return other, role, edge["detail"]


def inferred(family, key):
    parents, children = {}, {}
    for edge in family["relationships"]:
        if edge["kind"] == "parent":
            parents.setdefault(edge["to"], set()).add(edge["from"])
            children.setdefault(edge["from"], set()).add(edge["to"])

    def through(first, second):
        return {relative for mid in first.get(key, ()) for relative in second.get(mid, ())} - {key}

    return {
        "Sibling": through(parents, children) - parents.get(key, set()) - children.get(key, set()),
        "Grandparent": through(parents, parents),
        "Grandchild": through(children, children),
    }


def display_date(value):
    """Reverse a stored date's known parts, preserving blank and year-only values."""
    return "-".join(reversed(value.split("-")))


def parse_date(text, label):
    """Keep the original year-first storage format, including its partial dates."""
    value = text.strip()
    if re.fullmatch(r"(?:[0-9]{2}-){1,2}[0-9]{4}", value):
        value = "-".join(reversed(value.split("-")))
    check_date(value, label)
    return value


def check_date(value, label):
    if not value:
        return
    if re.fullmatch(r"[0-9]{4}(-[0-9]{2}(-[0-9]{2})?)?", value):
        try:
            date.fromisoformat((value + "-01-01")[:10])
            return
        except ValueError:
            pass
    raise InvalidFamily(f"Check the {label} date. Use DD-MM-YYYY (18-06-1942), "
                        "MM-YYYY (06-1942) or YYYY (1942).")


def validate(family):
    """Validate the entire graph, including data loaded from another machine."""
    if not isinstance(family, dict) or set(family) != {"schema_version", "people", "relationships"}:
        raise InvalidFamily("This file is missing information or has an unfamiliar format.")
    if type(family["schema_version"]) is not int or family["schema_version"] != VERSION:
        raise InvalidFamily("This family uses a different data version. Check the app version.")
    people = family["people"]
    if not isinstance(people, dict) or not isinstance(family["relationships"], list):
        raise InvalidFamily("The list of people or relationships is damaged.")
    for key, person in people.items():
        if not isinstance(key, str) or not ID_PATTERN.fullmatch(key):
            raise InvalidFamily("A person has an invalid identifier.")
        if not isinstance(person, dict) or set(person) not in (PERSON_KEYS, LEGACY_PERSON_KEYS):
            raise InvalidFamily("A personal record has missing or unrecognized fields.")
        for field in FIELDS:
            value = person.get(field, "")
            if not isinstance(value, str) or "\0" in value or re.search(r"[\ud800-\udfff]", value):
                raise InvalidFamily("A personal record contains unreadable text.")
        check_date(person["birth_date"], "birth")
        check_date(person["death_date"], "death")
        birth, death = person["birth_date"], person["death_date"]
        if birth and death and birth[:len(death)] > death[:len(birth)]:
            raise InvalidFamily("The date of death is earlier than the date of birth.")
        if not isinstance(person["photos"], list):
            raise InvalidFamily("The photograph list is damaged.")
        photos = list(person["photos"])
        if person["profile_photo"] is not None:
            photos.append(person["profile_photo"])
        if any(not isinstance(p, str) or not PHOTO_PATTERN.fullmatch(p) for p in photos):
            raise InvalidFamily("A photograph reference is invalid.")
        if len(photos) != len(set(photos)):
            raise InvalidFamily("This photograph is already attached to this person.")

    seen = set()
    children = {key: [] for key in people}
    incoming = dict.fromkeys(people, 0)
    for edge in family["relationships"]:
        if (not isinstance(edge, dict) or set(edge) != {"from", "to", "kind", "detail"}
                or any(not isinstance(v, str) for v in edge.values())):
            raise InvalidFamily("A relationship record is damaged.")
        a, b = edge["from"], edge["to"]
        if a not in people or b not in people:
            raise InvalidFamily("Choose two people who are in this family.")
        if a == b:
            raise InvalidFamily("Please choose a different person for the relationship.")
        kind, detail = edge["kind"], edge["detail"]
        if kind == "parent" and detail in PARENT_TYPES:
            children[a].append(b)
            incoming[b] += 1
            pair = ("parent", a, b)
        elif kind in PARTNER_TYPES and detail in STATUSES:
            if kind == "partnership" and detail == "divorced":
                raise InvalidFamily("Use Former for a partnership or Divorced for a marriage.")
            pair = ("couple", *sorted((a, b)))
        else:
            raise InvalidFamily("Check the relationship type and status.")
        if pair in seen:
            raise InvalidFamily("This relationship already exists. Edit the existing entry.")
        seen.add(pair)

    # Topological traversal rejects cycles even for very deep ancestry.
    roots = [key for key, count in incoming.items() if not count]
    for key in roots:
        for child in children[key]:
            incoming[child] -= 1
            if not incoming[child]:
                roots.append(child)
    if len(roots) != len(people):
        raise InvalidFamily("This would make someone their own ancestor. Check the parent and child.")
    if any(("couple", *sorted((a, b))) in seen for a in children for b in children[a]):
        raise InvalidFamily("A parent and child cannot also be partners.")
