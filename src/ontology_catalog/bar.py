"""The bar for a domain: nine items that a new tier 3 module must meet (docs/bar.md).

A module is held to it with "bar": true in catalog.json. These checks cover only what can be read
from files and what the other checks of `ocat check` do not already enforce. They run no solver, no
reasoner and no SPARQL query.
"""
from __future__ import annotations

import ipaddress
import json
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from rdflib import OWL, RDF, RDFS, Graph, URIRef
from rdflib.namespace import SKOS

from .catalog import STANDARD_PREFIXES, Catalog, CatalogError, Module
from .checks import DECLARATION_TYPES, Finding

ITEMS = {
    1: "three to five competency questions, written before any class",
    2: "every class has one label and one definition, and reaches bfo:entity",
    3: "only terms of imported modules; external terms reused or mapped, not copied",
    4: "ocat check passes and HermiT finds no unsatisfiable class",
    5: "SHACL rules, each with a broken example, and a clean example that passes",
    6: "a SPARQL query with an expected answer for each question",
    7: "no real host names, credentials or people in examples",
    8: "logic declarations generated from the Turtle",
    9: "logic files pass with Z3 and CVC5, and a conflicting one fails",
}
LOGIC_ITEMS = (8, 9)
PROVERS = ("z3", "cvc5")
SIZE = (5, 20)

SH_PROPERTY = URIRef("http://www.w3.org/ns/shacl#property")
SH_SPARQL = URIRef("http://www.w3.org/ns/shacl#sparql")
# Positions where a term is used to build the ontology, so a foreign one is a dependency.
STRUCTURAL = (RDF.type, RDFS.subClassOf, RDFS.subPropertyOf, RDFS.domain, RDFS.range, OWL.equivalentClass,
              OWL.disjointWith, OWL.onProperty, OWL.onClass, OWL.someValuesFrom, OWL.allValuesFrom, OWL.hasValue)

VOCABULARIES = ("http://www.w3.org/", "http://purl.obolibrary.org/", "http://purl.org/dc/",
                "https://www.commoncoreontologies.org/")
EXAMPLE_HOSTS = ("example.com", "example.net")
ADDRESS = re.compile(r"https?://[^\s<>\"'`]+", re.I)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})")
IPV4 = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w]|\.\d)")
ALLOWED_NETWORKS = tuple(ipaddress.ip_network(n) for n in
                         ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24", "127.0.0.0/8"))
CREDENTIALS = (
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY"),
    # name = value, name: value, or name "value" (a Turtle property with a literal)
    re.compile(r"(?:password|secret|token|api[_-]?key)(?:[\"'>]?\s*[:=]\s*[\"']?[^\s\"';,.]|>?\s+[\"'][^\"']+[\"'])",
               re.I),
)


@dataclass(frozen=True)
class BarFinding(Finding):
    item: int = 0
    module: str = ""

    def __str__(self) -> str:
        return f"[bar item {self.item}] {self.module}: {self.where}: {self.message}"


def _finding(item: int, mod: Module, where: str, message: str) -> BarFinding:
    return BarFinding("bar", where, message, item, mod.id)


def held(cat: Catalog) -> list[Module]:
    return [m for m in cat.modules.values() if m.bar]


def _local(term: object) -> str:
    return re.split(r"[#/]", str(term))[-1]


def _questions(cat: Catalog, mod: Module) -> tuple[int, list[BarFinding]]:
    """Item 1. The number of questions, and what is wrong with them."""
    rel = f"docs/{mod.id}.md"
    path = cat.root / rel
    if not path.is_file():
        return 0, [_finding(1, mod, rel, "file missing")]
    section = re.search(r"^## Competency questions[ \t]*\n(.*?)(?=^## |\Z)", path.read_text(encoding="utf-8"),
                        re.M | re.S)
    if not section:
        return 0, [_finding(1, mod, rel, 'no "Competency questions" section')]
    n = len(re.findall(r"^\d+\. +\S", section.group(1), re.M))
    if not 3 <= n <= 5:
        return n, [_finding(1, mod, rel, f"{n} numbered questions; 3 to 5 are wanted")]
    return n, []


def _labels(mod: Module, g: Graph) -> list[BarFinding]:
    """Item 2, beyond the documented and grounded checks, which count only English labels and definitions."""
    out = []
    for c in sorted(s for s in g.subjects(RDF.type, OWL.Class) if isinstance(s, URIRef)):
        if not str(c).startswith(tuple(mod.prefixes.values())):
            continue
        for what, p in (("labels", RDFS.label), ("definitions", SKOS.definition)):
            values = list(g.objects(c, p))
            english = [v for v in values if getattr(v, "language", None) == "en"]
            if len(english) == 1 and len(values) > 1:
                out.append(_finding(2, mod, mod.file, f"{c} has {len(values)} {what}; one is wanted"))
    return out


def _terms(cat: Catalog, mod: Module, graphs: dict[str, Graph]) -> list[BarFinding]:
    """Item 3, beyond the tiers and declared checks, which pass over unknown namespaces, copied terms
    and the shapes files."""
    out = []
    g = graphs[mod.id]
    own = tuple(mod.prefixes.values())
    standard = tuple(STANDARD_PREFIXES.values())
    described = {s for s, o in g.subject_objects(RDF.type) if o in DECLARATION_TYPES}
    described |= set(g.subjects(RDFS.label, None)) | set(g.subjects(SKOS.definition, None))
    for s in sorted(s for s in described if isinstance(s, URIRef)):
        if str(s) == mod.iri or str(s).startswith(own):
            continue
        owner = cat.namespace_owner(str(s))
        whose = f"a term of {owner.id}" if owner else "which is not in its namespace"
        out.append(_finding(3, mod, mod.file, f"describes {s}, {whose}; reuse or map it, do not copy it"))
    used = {t for s, p, o in g for t in (p, o if p in STRUCTURAL else None) if isinstance(t, URIRef)}
    for t in sorted(used):
        if not str(t).startswith(standard + own) and cat.namespace_owner(str(t)) is None:
            out.append(_finding(3, mod, mod.file, f"uses {t}, which is from no module it imports"))

    closure = set(cat.closure(mod.id))
    if "cco" in closure:
        closure.add("bfo")
    declared = {s for other in graphs.values() for s, _ in other.subject_objects(RDF.type)}
    namespaces = {ns for m in cat.modules.values() for ns in m.prefixes.values()}
    for rel in mod.shapes:
        shapes = Graph().parse(cat.root / rel, format="turtle")
        for t in sorted({t for triple in shapes for t in triple if isinstance(t, URIRef)}):
            owner = cat.namespace_owner(str(t))
            if owner is None or str(t) in namespaces:
                continue
            if owner.id not in closure:
                out.append(_finding(3, mod, rel, f"uses {t} from {owner.id}, which {mod.id} does not import"))
            elif t not in declared:
                out.append(_finding(3, mod, rel, f"uses {t}, which is declared nowhere"))
    return out


def _fixtures(cat: Catalog, mod: Module) -> list:
    return sorted((cat.root / "examples/fixtures" / mod.id).glob("*.ttl"))


def _examples(cat: Catalog, mod: Module) -> list:
    """The tier 4 examples that use the module's namespace."""
    return [p for p in sorted((cat.root / "examples/tier4").glob("*.ttl"))
            if any(ns in p.read_text(encoding="utf-8") for ns in mod.prefixes.values())]


def _rules(cat: Catalog, mod: Module, example_findings: list[Finding]) -> list[BarFinding]:
    """Item 5. A rule is a named property shape or a named shape with a SPARQL constraint. Whether a
    fixture fails for its rule is shown by the module's tests, not here."""
    where = mod.shapes[0] if mod.shapes else "catalog.json"
    defined: dict[str, str] = {}
    for rel in mod.shapes:
        g = Graph().parse(cat.root / rel, format="turtle")
        for r in [*g.objects(None, SH_PROPERTY), *g.subjects(SH_SPARQL, None)]:
            if isinstance(r, URIRef):
                defined[_local(r)] = rel
    out = [] if defined else [_finding(5, mod, where, "no named rule")]
    named = set()
    for path in _fixtures(cat, mod):
        rel = path.relative_to(cat.root).as_posix()
        first = re.match(r"# breaks: (\S+)[ \t]*(?:\n|\Z)", path.read_text(encoding="utf-8"))
        if not first:
            out.append(_finding(5, mod, rel, 'the first line is not "# breaks: <RuleName>"'))
        elif first[1] not in defined:
            out.append(_finding(5, mod, rel, f"names {first[1]}, which is not a rule of the module"))
        else:
            named.add(first[1])
    out += [_finding(5, mod, defined[r], f"{r} has no broken example in examples/fixtures/{mod.id}")
            for r in sorted(set(defined) - named)]
    examples = [p.relative_to(cat.root).as_posix() for p in _examples(cat, mod)]
    if not examples:
        out.append(_finding(5, mod, "examples/tier4", "no example uses the module"))
    failed = {f.where for f in example_findings if f.check == "shacl"}
    out += [_finding(5, mod, rel, "the example does not conform; see the shacl finding")
            for rel in examples if rel in failed]
    return out


def _queries(cat: Catalog, mod: Module, questions: int) -> list[BarFinding]:
    """Item 6. Query files are named cq<question number>-<words>.rq."""
    folder = f"queries/{mod.id}"
    answers = f"{folder}/expected.json"
    out = []
    numbers: dict[int, int] = {}
    stems = []
    for path in sorted((cat.root / folder).glob("*.rq")):
        stems.append(path.stem)
        m = re.match(r"cq(\d+)-", path.name)
        if m and 1 <= int(m[1]) <= questions:
            numbers[int(m[1])] = numbers.get(int(m[1]), 0) + 1
        else:
            out.append(_finding(6, mod, f"{folder}/{path.name}", "is not named for one of the questions"))
    for i in range(1, questions + 1):
        if numbers.get(i, 0) != 1:
            out.append(_finding(6, mod, folder, f"question {i} has {numbers.get(i, 0)} query files; one is wanted"))
    try:
        expected = json.loads((cat.root / answers).read_text(encoding="utf-8"))
        if not isinstance(expected, dict):
            raise ValueError("not an object")
    except (OSError, ValueError) as exc:
        return out + [_finding(6, mod, answers, f"cannot be read ({type(exc).__name__})")]
    out += [_finding(6, mod, f"{folder}/{s}.rq", "has no expected answer in expected.json")
            for s in stems if s not in expected]
    out += [_finding(6, mod, answers, f"the answer {k} has no query") for k in expected if k not in stems]
    return out


def _allowed_address(cat: Catalog, address: str) -> bool:
    if address.startswith((cat.base, *VOCABULARIES, *cat.prefixes.values())):
        return True
    host = urlsplit(address).hostname or ""
    return (host == "example.org" or host.endswith(".example.org") or host in EXAMPLE_HOSTS
            or _allowed_ip(host))


def _allowed_ip(text: str) -> bool:
    try:
        ip = ipaddress.ip_address(text)
    except ValueError:
        return False
    return ip.is_loopback or any(ip in n for n in ALLOWED_NETWORKS)


def _private_data(cat: Catalog, mod: Module) -> list[BarFinding]:
    """Item 7. Reads the text, so comments and literals count. It cannot tell whether a name is a
    person's, and it does not see a host name written without http:// or https://."""
    out = []
    for path in _examples(cat, mod) + _fixtures(cat, mod):
        rel = path.relative_to(cat.root).as_posix()
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            found = []
            for address in ADDRESS.findall(line):
                try:
                    allowed = _allowed_address(cat, address)
                except ValueError:
                    allowed = False
                if not allowed:
                    found.append(f"address {address} is not an example or vocabulary address")
            for m in EMAIL.finditer(line):
                domain = m[1].lower()
                # user@host inside a web address is judged with the address, by its host
                if re.search(r"://[^\s<>\"'/]*$", line[:m.start()]):
                    continue
                if domain != "example.org" and not domain.endswith(".example.org"):
                    found.append(f"email address {m[0]}")
            for ip in IPV4.findall(line):
                if not _allowed_ip(ip):
                    found.append(f"IPv4 address {ip} is outside the documentation ranges")
            if any(c.search(line) for c in CREDENTIALS):
                found.append("looks like a credential")
            out += [_finding(7, mod, rel, f"line {number}: {what}") for what in found]
    return out


def _logic(cat: Catalog, mod: Module, graphs: dict[str, Graph]) -> list[BarFinding]:
    """Items 8 and 9, for a module with a logic companion. No solver is run."""
    from .logic import check_problems
    rel = f"logic/{mod.id}"
    folder = cat.root / rel
    if not folder.is_dir():
        return []
    out = []
    try:
        for f, name in check_problems(cat, mod.id, graphs):
            message = (f"stale; run: ocat logic {mod.id} --out {rel}/declarations.logic" if name is None
                       else f"uses {name}, which nothing declares")
            out.append(_finding(8, mod, f"{rel}/{f.name}", message))
    except CatalogError as exc:
        out.append(_finding(8, mod, rel, str(exc)))
    policy = folder / "policy.logic"
    if not policy.is_file() or '(import "declarations.logic")' not in policy.read_text(encoding="utf-8"):
        out.append(_finding(8, mod, f"{rel}/policy.logic", "is missing or does not import declarations.logic"))
    results = folder / "results.txt"
    text = results.read_text(encoding="utf-8") if results.is_file() else ""
    recorded = {(f, p): int(code) for f, p, code in re.findall(r"^(\S+) \[(\w+)\] exit (\d+)", text, re.M)}
    files = sorted(p.name for p in folder.glob("*.logic"))
    if not any(f.startswith("conflict-") for f in files):
        out.append(_finding(9, mod, rel, "no conflict file (conflict-*.logic)"))
    for name in files:
        want = 1 if name.startswith("conflict-") else 0
        for prover in PROVERS:
            got = recorded.get((name, prover))
            if got != want:
                said = "no result" if got is None else f"exit {got}, not {want},"
                out.append(_finding(9, mod, f"{rel}/results.txt", f"{said} for {name} with {prover}"))
    return out


def check_module(cat: Catalog, module_id: str, graphs: dict[str, Graph],
                 example_findings: list[Finding]) -> list[BarFinding]:
    """Every bar finding of one module. example_findings is what validating the examples reported."""
    mod = cat.modules[module_id]
    questions, out = _questions(cat, mod)
    out += _labels(mod, graphs[mod.id])
    out += _terms(cat, mod, graphs)
    out += _rules(cat, mod, example_findings)
    out += _queries(cat, mod, questions)
    out += _private_data(cat, mod)
    out += _logic(cat, mod, graphs)
    return out


def check_bar(cat: Catalog, graphs: dict[str, Graph], example_findings: list[Finding]) -> list[BarFinding]:
    return [f for m in held(cat) for f in check_module(cat, m.id, graphs, example_findings)]


def notices(cat: Catalog, graphs: dict[str, Graph]) -> list[str]:
    """Things worth a look that do not fail the check: the size of each module held to the bar."""
    out = []
    for mod in held(cat):
        g = graphs.get(mod.id, Graph())
        n = sum(1 for s in g.subjects(RDF.type, OWL.Class)
                if isinstance(s, URIRef) and str(s).startswith(tuple(mod.prefixes.values())))
        if not SIZE[0] <= n <= SIZE[1]:
            out.append(f"{mod.id}: {mod.file}: {n} named classes; {SIZE[0]} to {SIZE[1]} is a small start")
    return out


# What a person still has to check, shown beside an item that is otherwise met.
REMAINDER = {
    1: "not checked: written before any class",
    5: "not checked here: that each broken example fails for its rule (the module's tests do)",
    6: "not checked here: that each query gives its answer (the module's tests do)",
    7: "not checked: real people, and host names written without http",
    9: "from results.txt; no solver is run",
}
# Other checks of `ocat check` that belong to an item, by the module file they report.
SHARED_CHECKS = {2: ("documented", "grounded"), 3: ("tiers", "declared")}


def status(cat: Catalog, mod: Module, findings: list[Finding]) -> list[tuple[int, str, list[Finding]]]:
    """(item, state, findings that fail it) for one module, given everything `ocat check` found."""
    out = []
    for item in ITEMS:
        if not mod.bar or (item in LOGIC_ITEMS and not (cat.root / "logic" / mod.id).is_dir()):
            out.append((item, "not held to the bar", []))
            continue
        failed = [f for f in findings if (isinstance(f, BarFinding) and f.module == mod.id and f.item == item)
                  or (f.check in SHARED_CHECKS.get(item, ()) and f.where == mod.file)]
        if item == 4:
            failed = list(findings)
        state = "not met" if failed else "not checked from files" if item == 4 else "met"
        out.append((item, state, failed))
    return out
