"""Item 5 of the bar for a domain: the rules of a module and their examples."""
from __future__ import annotations

import os
import re
from pathlib import Path

from rdflib import OWL, RDF, RDFS, Graph, Namespace, URIRef
from rdflib.collection import Collection

from .bar_base import BarFinding, finding, local, read_text, relative
from .catalog import Catalog, Module
from .checks import Finding, has_bom, shacl_report

SH = Namespace("http://www.w3.org/ns/shacl#")
CONSTRAINTS = tuple(SH[n] for n in (
    "class", "datatype", "nodeKind", "minCount", "maxCount", "minExclusive", "minInclusive", "maxExclusive",
    "maxInclusive", "minLength", "maxLength", "pattern", "languageIn", "uniqueLang", "equals", "disjoint",
    "lessThan", "lessThanOrEquals", "not", "and", "or", "xone", "node", "qualifiedValueShape", "closed",
    "hasValue", "in", "sparql"))
TARGETS = (SH.targetClass, SH.targetNode, SH.targetSubjectsOf, SH.targetObjectsOf)

def fixture_folder(mod: Module) -> str:
    return f"examples/fixtures/{mod.id}"


def fixture_files(cat: Catalog, mod: Module) -> list[Path]:
    """The broken examples. Raises OSError if the folder is there and cannot be read."""
    folder = cat.root / fixture_folder(mod)
    try:
        names = os.listdir(folder)  # glob would call an unreadable folder empty
    except FileNotFoundError:
        return []
    return sorted(folder / n for n in names if n.endswith(".ttl"))


def examples_of(cat: Catalog, mod: Module) -> list[Path]:
    """The tier 4 examples that use the module's namespace. One that cannot be read is left out;
    the examples check of `ocat check` reports it."""
    out = []
    for path in sorted((cat.root / "examples/tier4").glob("*.ttl")):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        if any(ns in text for ns in mod.prefixes.values()):
            out.append(path)
    return out


def _named_rules(cat: Catalog, mod: Module) -> dict[str, tuple[str, set[URIRef]]]:
    """The rules of a module, name to (shapes file, IRIs). A rule is a named shape that carries a
    constraint of its own, unless it is only a part of another shape."""
    out: dict[str, tuple[str, set[URIRef]]] = {}
    for rel in mod.shapes:
        g = Graph().parse(cat.root / rel, format="turtle")
        used_inside = {o for p in (SH.node, SH["not"], SH.qualifiedValueShape) for o in g.objects(None, p)}
        for p in (SH["and"], SH["or"], SH.xone):
            for head in g.objects(None, p):
                used_inside.update(Collection(g, head))
        for s in {s for p in CONSTRAINTS for s in g.subjects(p, None) if isinstance(s, URIRef)}:
            on_its_own = ((None, SH.property, s) in g or any((s, p, None) in g for p in TARGETS)
                          or (s, RDF.type, OWL.Class) in g or (s, RDF.type, RDFS.Class) in g)
            if s not in used_inside or on_its_own:
                out.setdefault(local(s), (rel, set()))[1].add(s)
    return out


def _fixtures(cat: Catalog, mod: Module, rules: dict) -> tuple[list[tuple[str, str, Graph]], list[BarFinding]]:
    """(file, rule name, data) of each usable broken example, and what is wrong with the others."""
    usable, out = [], []
    for path in fixture_files(cat, mod):
        rel = relative(cat, path)
        text = read_text(cat, 5, mod, path, out)
        if text is None:
            continue
        first = re.match(r"# breaks: (\S+)[ \t]*(?:\n|\Z)", text)
        if not first:
            out.append(finding(5, mod, rel, 'the first line is not "# breaks: <RuleName>"'))
        elif first[1] not in rules:
            out.append(finding(5, mod, rel, f"names {first[1]}, which is not a rule of the module"))
        try:
            data = Graph().parse(data=text, format="turtle")
        except Exception as exc:  # rdflib raises several parser exception types
            out.append(finding(5, mod, rel, f"is not valid Turtle ({type(exc).__name__})"))
            continue
        if not len(data):
            out.append(finding(5, mod, rel, "holds no triple"))
        elif first and first[1] in rules:
            usable.append((rel, first[1], data))
    return usable, out


def rule_findings(cat: Catalog, mod: Module, example_findings: list[Finding]) -> list[BarFinding]:
    """Item 5. Whether a broken example fails for its rule is shown by deep_check, not here."""
    where = mod.shapes[0] if mod.shapes else "catalog.json"
    rules = _named_rules(cat, mod)
    out = [] if rules else [finding(5, mod, where, "no named rule")]
    try:
        out += _fixtures(cat, mod, rules)[1]
        named = set()
        for path in fixture_files(cat, mod):
            try:
                named.update(re.findall(r"\A# breaks: (\S+)", path.read_text(encoding="utf-8-sig")))
            except (OSError, UnicodeError):
                pass  # reported above
        out += [finding(5, mod, rules[r][0], f"{r} has no broken example in {fixture_folder(mod)}")
                for r in sorted(set(rules) - named)]
    except OSError as exc:  # one finding for the folder, not one for each rule
        out.append(finding(5, mod, fixture_folder(mod), f"cannot be read ({type(exc).__name__})"))
    examples = [relative(cat, p) for p in examples_of(cat, mod)]
    if not examples:
        out.append(finding(5, mod, "examples/tier4", "no example uses the module"))
    failed = {f.where for f in example_findings if f.check in ("shacl", "examples")}
    out += [finding(5, mod, rel, "the example does not conform; see the shacl finding")
            for rel in examples if rel in failed]
    return out


def deep_check(cat: Catalog, module_id: str, merged: Graph) -> list[BarFinding]:
    """Item 5 of `ocat bar --deep`: each broken example fails for the rule it names and no other.
    merged holds the catalog's modules. A rule that only warns leaves its example conforming."""
    mod = cat.modules[module_id]
    rules = _named_rules(cat, mod)
    out = []
    try:
        usable = _fixtures(cat, mod, rules)[0]
    except OSError:
        return []  # rule_findings reports the folder
    for rel, name, data in usable:
        try:
            _, results, _ = shacl_report(cat, data, merged)
        except Exception as exc:  # pyshacl raises several exception types
            out.append(finding(5, mod, rel, f"cannot be validated ({type(exc).__name__}: {exc})"))
            continue
        broken = set(results.objects(None, SH.sourceShape))
        if not broken:
            out.append(finding(5, mod, rel, f"conforms: it breaks no rule, {name} included"))
            continue
        if not broken & rules[name][1]:
            out.append(finding(5, mod, rel, f"does not break {name}"))
        others = sorted(local(s) if isinstance(s, URIRef) else "an unnamed shape"
                        for s in broken - rules[name][1])
        if others:
            out.append(finding(5, mod, rel, f"also breaks {', '.join(others)}"))
    return out
