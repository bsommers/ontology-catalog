"""Convert a JSON index of the NIST SP 800-53 Rev. 5 controls into tier 4 control-assurance data.

The index is checked before anything is written, and an index that fails yields errors and no output.

- Only NIST's facts are written: identifiers, titles, family codes, which control an enhancement adds
  to, and which identifiers are withdrawn. Descriptive text and every other field are left out and
  counted in the header of the output.
- Nothing is invented. A withdrawn identifier is a literal on the catalog, with no title, and nothing
  says where it went unless the index says so.
- The twenty family names are NIST's and are kept here, because the index holds only their codes.

`reduce_index` writes the same index with only those facts, which is the form kept under vendor/.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .catalog import Catalog
from .turtle import Lit, TurtleDoc

FAMILIES = {
    "AC": "Access Control",
    "AT": "Awareness and Training",
    "AU": "Audit and Accountability",
    "CA": "Assessment, Authorization, and Monitoring",
    "CM": "Configuration Management",
    "CP": "Contingency Planning",
    "IA": "Identification and Authentication",
    "IR": "Incident Response",
    "MA": "Maintenance",
    "MP": "Media Protection",
    "PE": "Physical and Environmental Protection",
    "PL": "Planning",
    "PM": "Program Management",
    "PS": "Personnel Security",
    "PT": "Personally Identifiable Information Processing and Transparency",
    "RA": "Risk Assessment",
    "SA": "System and Services Acquisition",
    "SC": "System and Communications Protection",
    "SI": "System and Information Integrity",
    "SR": "Supply Chain Risk Management",
}
_TOP = ("version", "source_url", "controls", "withdrawn_ids")
_FIELDS = ("id", "family", "title", "base")
# Four digits are far more than the list uses, and keep the numbers small enough to sort by.
_ID = re.compile(r"([A-Z]{2})-([0-9]{1,4})(?:\(([0-9]{1,4})\))?")
_IRI = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*:[^\s<>\"{}|\\^`]+")
_FIELD_NAME = re.compile(r"[A-Za-z0-9_\-]{1,40}")


def _order(identifier: str) -> tuple[str, int, int]:
    """AC-2 before AC-2(1) before AC-10."""
    family, number, enhancement = _ID.fullmatch(identifier).groups()
    return family, int(number), int(enhancement or 0)


def _shown(value) -> str:
    return repr(value) if isinstance(value, str) and len(value) <= 40 else f"a {type(value).__name__}"


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _identifier(value, where: str, errors: list[str]) -> str | None:
    match = _ID.fullmatch(value) if isinstance(value, str) else None
    if not match:
        errors.append(f"{where}: {_shown(value)} is not a control identifier such as AC-2 or AC-2(1)")
    elif match.group(1) not in FAMILIES:
        errors.append(f"{where}: {value!r} has an unknown family code")
    else:
        return value
    return None


def _count(left_out: dict[str, int], name, prefix: str = "") -> None:
    what = prefix + (name if isinstance(name, str) and _FIELD_NAME.fullmatch(name) else "fields with unusual names")
    left_out[what] = left_out.get(what, 0) + 1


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
        errors.append("version: expected the release, such as 5.1.1")
    if source_url is not None and not (isinstance(source_url, str) and _IRI.fullmatch(source_url)):
        errors.append(f"source_url: {_shown(source_url)} is not an IRI")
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
        identifier = _identifier(control.get("id"), f"{where}.id", errors)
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
        identifier = _identifier(value, f"withdrawn_ids[{i}]", errors)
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
             "controls": [controls[i] for i in sorted(controls, key=_order)],
             "withdrawn_ids": sorted(withdrawn, key=_order)}
    return facts, errors, left_out


def _writable(text: str) -> tuple[str, list[str]]:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return "", ["the index holds text that cannot be written as UTF-8 (half of a surrogate pair)"]
    return text, []


def reduce_index(doc) -> tuple[str, list[str]]:
    """Returns (json, errors): the index with only NIST's facts, one control to a line."""
    facts, errors, _ = _read(doc)
    if errors:
        return "", errors

    def dump(value) -> str:
        return json.dumps(value, ensure_ascii=False)

    def block(key: str) -> str:
        return f'"{key}": [' + ",".join(f"\n{dump(item)}" for item in facts[key]) + "\n]"

    parts = [f'"{key}": {dump(facts[key])}' for key in ("version", "source_url") if facts[key] is not None]
    return _writable("{\n" + ",\n".join(parts + [block("controls"), block("withdrawn_ids")]) + "\n}\n")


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
            ("rdfs:label", [Lit(FAMILIES[code])]),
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
                  "Identifiers and titles are NIST's (a work of the US government, public domain). "
                  "No control text is given.")
    if left_out:
        out.header += "\nLeft out, because only the facts above are written:"
        out.header += "".join(f"\n  {n} x {what}" for what, n in sorted(left_out.items()))
    return _writable(out.render())


def _load(path: Path) -> tuple[object, list[str]]:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig")), []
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


def reduce_index_file(path: Path) -> tuple[str, list[str]]:
    doc, errors = _load(path)
    return ("", errors) if errors else reduce_index(doc)
