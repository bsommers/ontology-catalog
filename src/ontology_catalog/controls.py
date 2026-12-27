"""Convert a JSON index of the NIST SP 800-53 Rev. 5 controls into tier 4 control-assurance data.

The index is checked before anything is written, and an index that fails yields errors and no output.

- Only NIST's facts are written: identifiers, titles, family codes and names, which control an
  enhancement adds to, and which identifiers are withdrawn. Descriptive text and every other field are left out and
  counted in the header of the output.
- Nothing is invented. A withdrawn identifier is a literal on the catalog, with no title, and nothing
  says where it went unless the index says so.
`reduce_index` writes the same index with only those facts, which is the form kept under vendor/.
It reads such an index, or NIST's own OSCAL catalog in JSON.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .catalog import Catalog
from .turtle import Lit, TurtleDoc

_TOP = ("version", "source_url", "families", "controls", "withdrawn_ids")
_FIELDS = ("id", "family", "title", "base")
# NIST writes numbers without leading zeros, so one control has one spelling and the order is total.
# Four digits are far more than the list uses, and keep the numbers small enough to sort by.
_ID = re.compile(r"([A-Z]{2})-([1-9][0-9]{0,3})(?:\(([1-9][0-9]{0,3})\))?")
_CODE = re.compile(r"[A-Z]{2}")
_IRI = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*:[^\x00-\x20\x7f-\x9f\s<>\"{}|\\^`]+")
_FIELD_NAME = re.compile(r"[A-Za-z0-9_\-]{1,40}")


def _order(identifier: str) -> tuple[str, int, int]:
    """AC-2 before AC-2(1) before AC-10."""
    family, number, enhancement = _ID.fullmatch(identifier).groups()
    return family, int(number), int(enhancement or 0)


def _shown(value) -> str:
    return repr(value) if isinstance(value, str) and len(value) <= 40 else f"a {type(value).__name__}"


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _identifier(value, where: str, codes: set[str], errors: list[str]) -> str | None:
    match = _ID.fullmatch(value) if isinstance(value, str) else None
    if not match:
        errors.append(f"{where}: {_shown(value)} is not a control identifier such as AC-2 or AC-2(1)")
    elif match.group(1) not in codes:
        errors.append(f"{where}: {value!r} has an unknown family code")
    else:
        return value
    return None


def _count(left_out: dict[str, int], name, prefix: str = "") -> None:
    what = prefix + (name if isinstance(name, str) and _FIELD_NAME.fullmatch(name) else "fields with unusual names")
    left_out[what] = left_out.get(what, 0) + 1


def _families(listed, errors: list[str], left_out: dict[str, int]) -> dict[str, str]:
    """{code: name}."""
    names: dict[str, str] = {}
    if not isinstance(listed, list) or not listed:
        errors.append("families: expected a list of at least one family")
        return names
    for i, family in enumerate(listed):
        where = f"families[{i}]"
        if not isinstance(family, dict):
            errors.append(f"{where}: expected an object")
            continue
        for key in family:
            if key not in ("code", "title"):
                _count(left_out, key)
        code, title = family.get("code"), family.get("title")
        if not (isinstance(code, str) and _CODE.fullmatch(code)):
            errors.append(f"{where}.code: {_shown(code)} is not a family code such as AC")
            continue
        if code in names:
            errors.append(f"{where}: {code} appears twice")
        if not _text(title):
            errors.append(f"{where} ({code}): title is not a text with something in it")
        names[code] = title
    return names


def _read(doc) -> tuple[dict, list[str], dict[str, int]]:
    """(the index with only the facts, sorted; errors; what was left out)."""
    errors: list[str] = []
    left_out: dict[str, int] = {}
    if not isinstance(doc, dict):
        return {}, ["index: expected a JSON object"], left_out
    for key in doc:
        if key not in _TOP:
            _count(left_out, key, "top-level ")
    version, source_url = doc.get("version"), doc.get("source_url")
    if not _text(version):
        errors.append("version: expected the release, such as 5.2.0")
    if source_url is not None and not (isinstance(source_url, str) and _IRI.fullmatch(source_url)):
        errors.append(f"source_url: {_shown(source_url)} is not an IRI")
    names = _families(doc.get("families"), errors, left_out)
    listed = doc.get("controls")
    if not isinstance(listed, list) or not listed:
        errors.append("controls: expected a list of at least one control")
        listed = []
    controls: dict[str, dict] = {}
    for i, control in enumerate(listed):
        where = f"controls[{i}]"
        if not isinstance(control, dict):
            errors.append(f"{where}: expected an object")
            continue
        for key in control:
            if key not in _FIELDS:
                _count(left_out, key)
        identifier = _identifier(control.get("id"), f"{where}.id", set(names), errors)
        if identifier is None:
            continue
        where = f"{where} ({identifier})"
        if identifier in controls:
            errors.append(f"{where}: the identifier appears twice")
        family, title, base = control.get("family"), control.get("title"), control.get("base")
        if family != identifier[:2]:
            errors.append(f"{where}: family {_shown(family)} is not the code that begins the identifier")
        if not _text(title):
            errors.append(f"{where}: title is not a text with something in it")
        if "(" in identifier:
            if base != identifier.partition("(")[0]:
                errors.append(f"{where}: base {_shown(base)} is not the control this enhancement adds to")
        elif base is not None:
            errors.append(f"{where}: has a base, but its identifier is not that of an enhancement")
        controls[identifier] = {key: control[key] for key in _FIELDS if control.get(key) is not None}
    for identifier, control in controls.items():
        base = control.get("base")
        if "(" in identifier and base == identifier.partition("(")[0] and base not in controls:
            errors.append(f"controls ({identifier}): the index has no control {base}")
    listed = doc.get("withdrawn_ids")
    if not isinstance(listed, list):
        errors.append("withdrawn_ids: expected a list, empty when nothing is withdrawn")
        listed = []
    withdrawn: set[str] = set()
    for i, value in enumerate(listed):
        identifier = _identifier(value, f"withdrawn_ids[{i}]", set(names), errors)
        if identifier is None:
            continue
        if identifier in withdrawn:
            errors.append(f"withdrawn_ids[{i}]: {identifier} appears twice")
        if identifier in controls:
            errors.append(f"withdrawn_ids[{i}]: {identifier} is also listed as an active control")
        withdrawn.add(identifier)
    if errors:
        return {}, errors, left_out
    facts = {"version": version, "source_url": source_url,
             "families": [{"code": code, "title": names[code]} for code in sorted(names)],
             "controls": [controls[i] for i in sorted(controls, key=_order)],
             "withdrawn_ids": sorted(withdrawn, key=_order)}
    return facts, errors, left_out


def _writable(text: str, label: str = "the index") -> tuple[str, list[str]]:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return "", [f"{label} holds text that cannot be written as UTF-8 (half of a surrogate pair)"]
    return text, []


def _dicts(value, where: str, errors: list[str]) -> list[dict]:
    if value is None:
        return []
    if not (isinstance(value, list) and all(isinstance(item, dict) for item in value)):
        errors.append(f"{where}: expected a list of objects")
        return []
    return value


def _props(item: dict, name: str, where: str, errors: list[str], any_class: bool = False) -> list:
    """The values of the props of that name which have no class (a class marks another spelling),
    or of every prop of that name."""
    return [p.get("value") for p in _dicts(item.get("props"), f"{where}.props", errors)
            if p.get("name") == name and (any_class or "class" not in p)]


def _trimmed(value):
    """NIST's file has a title that ends in a space."""
    return value.strip() if isinstance(value, str) else value


def _from_oscal(doc: dict, left_out: dict[str, int]) -> tuple[dict, list[str]]:
    """NIST's OSCAL catalog as an index. What an index has no place for is counted."""
    errors: list[str] = []
    catalog = doc["catalog"]
    if not isinstance(catalog, dict):
        return {}, ["catalog: expected an object"]
    for key in catalog:
        if key not in ("metadata", "groups"):
            _count(left_out, key, "catalog ")
    metadata = catalog.get("metadata")
    index = {"version": metadata.get("version") if isinstance(metadata, dict) else None,
             "families": [], "controls": [], "withdrawn_ids": []}
    for g, group in enumerate(_dicts(catalog.get("groups"), "catalog.groups", errors)):
        where = f"groups[{g}]"
        if group.get("groups") not in (None, []):
            errors.append(f"{where}: holds nested groups, whose controls would be lost")
            continue
        codes = _props(group, "label", where, errors)
        if len(codes) != 1 or not isinstance(codes[0], str):
            errors.append(f"{where}: expected one label, the family code")
            continue
        code = codes[0]
        index["families"].append({"code": code, "title": _trimmed(group.get("title"))})
        todo = [(c, None) for c in _dicts(group.get("controls"), f"{where}.controls", errors)]
        for control, base in todo:  # enhancements are added to the end as they are met
            labels = _props(control, "label", where, errors)
            if len(labels) != 1 or not isinstance(labels[0], str):
                errors.append(f"{where}: a control has no single label, its identifier")
                continue
            label = labels[0]
            status = _props(control, "status", label, errors, any_class=True)
            if status not in ([], ["withdrawn"]):
                errors.append(f"{where}: {_shown(label)} has a status that is not known")
            todo += [(c, label) for c in _dicts(control.get("controls"), f"{where}.controls", errors)]
            for key in control:
                if key not in ("id", "title", "props", "controls", "links"):
                    _count(left_out, key)
            for link in _dicts(control.get("links"), f"{where}.links", errors):
                rel = link.get("rel")
                name = rel if isinstance(rel, str) and _FIELD_NAME.fullmatch(rel) else "unusual"
                what = f"links ({name})"
                left_out[what] = left_out.get(what, 0) + 1
            if status:
                index["withdrawn_ids"].append(label)
                left_out["titles of withdrawn controls"] = left_out.get("titles of withdrawn controls", 0) + 1
                if base != (label.partition("(")[0] if "(" in label else None):
                    errors.append(f"{where}: {_shown(label)} is not under the control its identifier names")
                if label[:2] != code:
                    errors.append(f"{where}: {_shown(label)} is not of the family {_shown(code)}")
            else:
                entry = {"id": label, "family": code, "title": _trimmed(control.get("title"))}
                if base is not None:
                    entry["base"] = base
                index["controls"].append(entry)
    return index, errors


def reduce_index(doc, source_url: str | None = None,
                 left_out: dict[str, int] | None = None) -> tuple[str, list[str]]:
    """Returns (json, errors): the index with only NIST's facts, one control to a line.

    `doc` is an index, or NIST's OSCAL catalog. `source_url` says where it was taken from. What was
    dropped is counted into `left_out`, because the result keeps no record of it.
    """
    dropped: dict[str, int] = {}
    if isinstance(doc, dict) and "catalog" in doc:
        doc, errors = _from_oscal(doc, dropped)
        if errors:
            return "", errors
    if source_url is not None and isinstance(doc, dict):
        doc = doc | {"source_url": source_url}
    facts, errors, more = _read(doc)
    if errors:
        return "", errors
    if left_out is not None:
        left_out.update(dropped | more)

    def dump(value) -> str:
        return json.dumps(value, ensure_ascii=False)

    def block(key: str) -> str:
        return f'"{key}": [' + ",".join(f"\n{dump(item)}" for item in facts[key]) + "\n]"

    parts = [f'"{key}": {dump(facts[key])}' for key in ("version", "source_url") if facts[key] is not None]
    parts += [block(key) for key in ("families", "controls", "withdrawn_ids")]
    return _writable("{\n" + ",\n".join(parts) + "\n}\n")


def convert_controls(cat: Catalog, doc, source: str, base: str | None = None) -> tuple[str, list[str]]:
    """Returns (turtle, errors). Turtle is empty when there are errors.

    `base` is the IRI prefix for the catalog, its families and its controls.
    """
    facts, errors, left_out = _read(doc)
    if errors:
        return "", errors
    base = base or f"{cat.base}data/nist/sp800-53-r5/"
    if not _IRI.fullmatch(base) or not base.endswith("/") or "#" in base:
        return "", [f"base: {base!r} must be an IRI that ends with / and holds no #"]

    def control_iri(identifier: str) -> str:
        return f"<{base}control/{identifier}>"

    families: dict[str, list[dict]] = {}
    for control in facts["controls"]:
        families.setdefault(control["family"], []).append(control)
    out = TurtleDoc(cat.prefixes, "")
    version, source_url = facts["version"], facts["source_url"]
    names = {f["code"]: f["title"] for f in facts["families"]}
    out.add(f"<{base}catalog>", [
        ("a", ["ca:ControlCatalog"]),
        ("rdfs:label", [Lit(f"NIST SP 800-53 Rev. 5, release {version}")]),
        ("dcterms:source", [f"<{source_url}>"] if source_url else []),
        ("ia:hasPart", [f"<{base}family/{code}>" for code in sorted(families)]),
        ("ca:withdrawnControlId", [Lit(i) for i in facts["withdrawn_ids"]]),
    ])
    for code, members in sorted(families.items()):
        out.add(f"<{base}family/{code}>", [
            ("a", ["ca:ControlFamily"]),
            ("rdfs:label", [Lit(names[code])]),
            ("ca:familyCode", [Lit(code)]),
            ("ia:hasPart", [control_iri(c["id"]) for c in members]),
        ])
    for control in facts["controls"]:
        out.add(control_iri(control["id"]), [
            ("a", ["ca:ControlEnhancement" if "base" in control else "ca:Control"]),
            ("rdfs:label", [Lit(control["title"])]),
            ("ca:controlId", [Lit(control["id"])]),
            ("ca:enhances", [control_iri(control["base"])] if "base" in control else []),
        ])
    out.header = (f"Tier 4: the controls of NIST SP 800-53 Rev. 5, converted from {source} "
                  "by `ocat convert-controls`.\n"
                  "Identifiers and titles are NIST's (public domain in the United States as a work of "
                  "the US government, and CC0 1.0 worldwide). "
                  "No control text is given.")
    if left_out:
        out.header += "\nLeft out, because only the facts above are written:"
        out.header += "".join(f"\n  {n} x {what}" for what, n in sorted(left_out.items()))
    return _writable(out.render())


class _Twice(Exception):
    """A key given twice in one object, where JSON readers keep only the last value."""


def _once(pairs: list[tuple[str, object]]) -> dict:
    found = dict(pairs)
    if len(found) != len(pairs):
        seen: set[str] = set()
        for key, _ in pairs:
            if key in seen:
                raise _Twice(key)
            seen.add(key)
    return found


def _load(path: Path) -> tuple[object, list[str]]:
    """A missing file is left to the caller; every other failure to read is an error here."""
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_once), []
    except FileNotFoundError:
        raise
    except OSError as exc:
        return None, [f"{path.name}: cannot be read ({exc.strerror})"]
    except _Twice as exc:
        return None, [f"{path.name}: the key {_shown(exc.args[0])} is given twice in one object"]
    except json.JSONDecodeError as exc:
        return None, [f"{path.name}: not JSON ({exc.msg} at line {exc.lineno})"]
    except UnicodeDecodeError:
        return None, [f"{path.name}: not UTF-8 text"]
    except RecursionError:
        return None, [f"{path.name}: nested too deeply to read"]
    except ValueError:  # a number with more digits than Python will read
        return None, [f"{path.name}: holds a number too long to read"]


def convert_controls_file(cat: Catalog, path: Path, base: str | None = None) -> tuple[str, list[str]]:
    doc, errors = _load(path)
    if errors:
        return "", errors
    try:
        source = str(path.resolve().relative_to(cat.root))
    except ValueError:
        source = path.name
    return convert_controls(cat, doc, source=source, base=base)


def reduce_index_file(path: Path, source_url: str | None = None,
                      left_out: dict[str, int] | None = None) -> tuple[str, list[str]]:
    doc, errors = _load(path)
    return ("", errors) if errors else reduce_index(doc, source_url=source_url, left_out=left_out)
