"""The bar for a domain: nine items that a new tier 3 module must meet (docs/bar.md).

A module is held to it with "bar": true in catalog.json. These checks cover only what can be read
from files and what the other checks of `ocat check` do not already enforce. They run no solver, no
reasoner and no SPARQL query. deep_check, run only by `ocat bar --deep`, also validates each broken
example against the shapes.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from rdflib import OWL, RDF, RDFS, Graph, Literal, URIRef
from rdflib.namespace import SKOS

from .bar_base import BarFinding, finding, read_text, relative
from .bar_data import line_problems, property_problems
from .bar_rules import deep_check as deep_check
from .bar_rules import examples_of, fixture_files, rule_findings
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

# The standard vocabularies any module may use, and the one other IRI the held modules use.
VOCABULARIES = tuple(STANDARD_PREFIXES[p] for p in ("rdf", "rdfs", "owl", "xsd", "skos", "dcterms", "sh"))
OTHER_IRIS = ("https://www.apache.org/licenses/LICENSE-2.0",)

CLASSES_AND_PROPERTIES = (OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty, OWL.AnnotationProperty)


def held(cat: Catalog) -> list[Module]:
    return [m for m in cat.modules.values() if m.bar]


def _questions(cat: Catalog, mod: Module) -> tuple[int, list[BarFinding]]:
    """Item 1. The number of questions, and what is wrong with them."""
    rel = f"docs/{mod.id}.md"
    out: list[BarFinding] = []
    if not (cat.root / rel).is_file():
        return 0, [finding(1, mod, rel, "file missing")]
    text = read_text(cat, 1, mod, cat.root / rel, out)
    if text is None:
        return 0, out
    # comments and code fences are not part of the page
    text = re.sub(r"<!--.*?(?:-->|\Z)|^ {0,3}(```|~~~).*?(?:^ {0,3}\1[^\n]*$|\Z)", "", text, flags=re.M | re.S)
    section = re.search(r"^## +competency questions[ \t]*:?[ \t]*$(.*?)(?=^##? |\Z)", text,
                        re.M | re.S | re.I)
    if not section:
        return 0, [finding(1, mod, rel, 'no "Competency questions" section')]
    found = re.findall(r"^(\d+)\.(?=[ \t]|$)(.*(?:\n(?!\d+\.|[#*-]|[ \t]*$).*)*)", section[1], re.M)
    n = len(found)
    if not 3 <= n <= 5:
        out.append(finding(1, mod, rel, f"{n} numbered questions; 3 to 5 are wanted"))
    numbers = [int(number) for number, _ in found]
    if numbers != list(range(1, n + 1)):
        out.append(finding(1, mod, rel, f"questions are numbered {', '.join(map(str, numbers))}; "
                                         f"1 to {n} in order is wanted"))
    out += [finding(1, mod, rel, f"question {i} has fewer than three words")
            for i, (_, words) in enumerate(found, 1) if len(re.findall(r"\S*\w\S*", words)) < 3]
    return n, out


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
                out.append(finding(2, mod, mod.file, f"{c} has {len(values)} {what}; one is wanted"))
    return out


def _imported(cat: Catalog, mod: Module) -> set[str]:
    """The modules whose terms mod may use, itself included."""
    closure = set(cat.closure(mod.id))
    if "cco" in closure:
        closure.add("bfo")
    return closure


def _iris(g: Graph) -> set[URIRef]:
    """Every IRI of a graph, wherever it stands, datatypes of literals included."""
    out = set()
    for triple in g:
        for t in triple:
            if isinstance(t, Literal):
                t = t.datatype
            if isinstance(t, URIRef):
                out.add(t)
    return out


def _foreign(cat: Catalog, mod: Module, rel: str, g: Graph, declared: set | None) -> list[BarFinding]:
    """Item 3 for one file: each IRI is in the module's own namespace, the namespace of an imported
    module or a standard vocabulary. With declared, a term of a module must also be declared."""
    closure = _imported(cat, mod)
    own = tuple(mod.prefixes.values()) + tuple(f"{cat.base}shapes/{Path(f).name.split('.')[0]}#"
                                               for f in mod.shapes)
    ontologies = {cat.modules[m].iri for m in closure}
    namespaces = {ns for m in cat.modules.values() for ns in m.prefixes.values()}
    out = []
    for t in sorted(_iris(g)):
        text = str(t)
        if text.startswith(own + VOCABULARIES) or text in ontologies or text in OTHER_IRIS:
            continue
        owner = cat.namespace_owner(text)
        if owner is None:
            out.append(finding(3, mod, rel, f"uses {t}, which is from no module it imports"))
        elif owner.id not in closure:
            out.append(finding(3, mod, rel, f"uses {t} from {owner.id}, which {mod.id} does not import"))
        elif declared is not None and t not in declared and text not in namespaces:
            out.append(finding(3, mod, rel, f"uses {t}, which is declared nowhere"))
    return out


def _label(text: object) -> str:
    return " ".join(str(text).casefold().split())


def _copies(cat: Catalog, mod: Module, graphs: dict[str, Graph]) -> list[tuple[URIRef, str, URIRef]]:
    """(own term, label, imported term) where a class or property of the module has the label of an
    imported term. The kind of the own term decides between a finding and a notice."""
    g = graphs.get(mod.id, Graph())
    imported: dict[str, URIRef] = {}
    for mid in sorted(_imported(cat, mod) - {mod.id}):
        for s, label in graphs.get(mid, Graph()).subject_objects(RDFS.label):
            if isinstance(s, URIRef):
                imported[_label(label)] = s
    own = {s for kind in CLASSES_AND_PROPERTIES for s in g.subjects(RDF.type, kind)
           if isinstance(s, URIRef) and str(s).startswith(tuple(mod.prefixes.values()))}
    return sorted((s, str(label), imported[_label(label)]) for s in own
                  for label in g.objects(s, RDFS.label) if _label(label) in imported)


def _terms(cat: Catalog, mod: Module, graphs: dict[str, Graph]) -> list[BarFinding]:
    """Item 3, beyond the tiers and declared checks, which pass over unknown namespaces, copied terms
    and the shapes files."""
    out = []
    g = graphs[mod.id]
    own = tuple(mod.prefixes.values())
    described = {s for s, o in g.subject_objects(RDF.type) if o in DECLARATION_TYPES}
    described |= set(g.subjects(RDFS.label, None)) | set(g.subjects(SKOS.definition, None))
    for s in sorted(s for s in described if isinstance(s, URIRef)):
        if str(s) == mod.iri or str(s).startswith(own):
            continue
        owner = cat.namespace_owner(str(s))
        whose = f"a term of {owner.id}" if owner else "which is not in its namespace"
        out.append(finding(3, mod, mod.file, f"describes {s}, {whose}; reuse or map it, do not copy it"))
    out += [finding(3, mod, mod.file, f'{s} has the label "{label}" of {other}; reuse it, do not copy it')
            for s, label, other in _copies(cat, mod, graphs) if (s, RDF.type, OWL.Class) in g]
    out += _foreign(cat, mod, mod.file, g, None)
    declared = {s for other in graphs.values() for s, _ in other.subject_objects(RDF.type)}
    for rel in mod.shapes:
        out += _foreign(cat, mod, rel, Graph().parse(cat.root / rel, format="turtle"), declared)
    return out


def _queries(cat: Catalog, mod: Module, questions: int) -> list[BarFinding]:
    """Item 6. Query files are named cq<question number>-<words>.rq."""
    folder = f"queries/{mod.id}"
    answers = f"{folder}/expected.json"
    out: list[BarFinding] = []
    numbers: dict[int, int] = {}
    forms: dict[str, str | None] = {}  # query name to "select" or "ask"
    for path in sorted((cat.root / folder).glob("*.rq")):
        forms[path.stem] = None
        m = re.match(r"cq(\d+)-", path.name)
        if questions:
            if m and 1 <= int(m[1]) <= questions:
                numbers[int(m[1])] = numbers.get(int(m[1]), 0) + 1
            else:
                out.append(finding(6, mod, f"{folder}/{path.name}", "is not named for one of the questions"))
        text = read_text(cat, 6, mod, path, out)
        if text is None:
            continue
        # strings, IRIs and comments may hold any word
        code = re.sub(r"\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|<[^<>\s]*>|#[^\n]*", " ", text)
        form = re.search(r"(?<![\w:?$-])(select|ask)(?![\w:-])", code, re.I)
        if form:
            forms[path.stem] = form[1].lower()
        else:
            out.append(finding(6, mod, f"{folder}/{path.name}", "has no SELECT or ASK query"))
    if not questions:
        out.append(finding(6, mod, folder, "there are no questions to answer (see item 1)"))
    for i in range(1, questions + 1):
        if numbers.get(i, 0) != 1:
            out.append(finding(6, mod, folder, f"question {i} has {numbers.get(i, 0)} query files; one is wanted"))
    try:
        expected = json.loads((cat.root / answers).read_text(encoding="utf-8"))
        if not isinstance(expected, dict):
            raise ValueError("not an object")
    except (OSError, ValueError, RecursionError) as exc:
        return out + [finding(6, mod, answers, f"cannot be read ({type(exc).__name__})")]
    out += [finding(6, mod, f"{folder}/{s}.rq", "has no expected answer in expected.json")
            for s in forms if s not in expected]
    for name, answer in expected.items():
        if name not in forms:
            out.append(finding(6, mod, answers, f"the answer {name} has no query"))
        elif forms[name] == "ask" and not isinstance(answer, bool):
            out.append(finding(6, mod, answers, f"the answer {name} is not true or false"))
        elif forms[name] == "select" and not (isinstance(answer, list) and all(isinstance(r, list) for r in answer)):
            out.append(finding(6, mod, answers, f"the answer {name} is not a list of rows"))
    return out


def _allowed_hosts(cat: Catalog, mod: Module) -> frozenset[str]:
    """The hosts of the catalog's base, of every namespace item 3 allows the module, and of bar_hosts."""
    addresses = [cat.base, *VOCABULARIES, *OTHER_IRIS]
    addresses += [ns for m in _imported(cat, mod) for ns in cat.modules[m].prefixes.values()]
    return frozenset({urlsplit(a).hostname for a in addresses} | {h.lower() for h in mod.bar_hosts})


def _private_data(cat: Catalog, mod: Module) -> list[BarFinding]:
    """Item 7. Reads the text, so comments and literals count, and the properties of the data."""
    out: list[BarFinding] = []
    hosts = _allowed_hosts(cat, mod)
    for path in examples_of(cat, mod) + fixture_files(cat, mod):
        rel = relative(cat, path)
        text = read_text(cat, 7, mod, path, out)
        if text is None:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            out += [finding(7, mod, rel, f"line {number}: {what}") for what in line_problems(line, hosts)]
        try:
            data = Graph().parse(data=text, format="turtle")
        except Exception:  # rdflib raises several parser exception types; reported as item 5 or examples
            continue
        out += [finding(7, mod, rel, what) for what in property_problems(data)]
    return out


def _logic(cat: Catalog, mod: Module, graphs: dict[str, Graph]) -> list[BarFinding]:
    """Items 8 and 9, for a module with a logic companion. No solver is run."""
    from .logic import check_problems, undeclared_names
    rel = f"logic/{mod.id}"
    folder = cat.root / rel
    files = sorted(folder.glob("*.logic"))
    if not files:
        missing = mod.logic or folder.is_dir()
        return [finding(8, mod, rel, "the logic folder is missing or empty")] if missing else []
    out: list[BarFinding] = []
    broken: dict[str, str] = {}  # message to file; a broken import is met once for each file
    for f in files:
        try:
            undeclared_names(f)
        except CatalogError as exc:
            broken.setdefault(str(exc), f.name)
    out += [finding(8, mod, f"{rel}/{name}", message) for message, name in broken.items()]
    if not broken:
        try:
            for f, name in check_problems(cat, mod.id, graphs):
                message = (f"stale; run: ocat logic {mod.id} --out {rel}/declarations.logic" if name is None
                           else f"uses {name}, which nothing declares")
                out.append(finding(8, mod, f"{rel}/{f.name}", message))
        except CatalogError as exc:
            out.append(finding(8, mod, rel, str(exc)))
    policy = folder / "policy.logic"
    text = read_text(cat, 8, mod, policy, out) if policy.is_file() else ""
    if text is not None and '(import "declarations.logic")' not in text:
        out.append(finding(8, mod, f"{rel}/policy.logic", "is missing or does not import declarations.logic"))
    results = folder / "results.txt"
    text = read_text(cat, 9, mod, results, out) if results.is_file() else ""
    if text is None:
        return out
    recorded = {(f, p): int(code) for f, p, code in re.findall(r"^(\S+) \[(\w+)\] exit (\d+)", text, re.M)}
    names = [f.name for f in files]
    if not any(f.startswith("conflict-") for f in names):
        out.append(finding(9, mod, rel, "no conflict file (conflict-*.logic)"))
    for name in names:
        want = 1 if name.startswith("conflict-") else 0
        for prover in PROVERS:
            got = recorded.get((name, prover))
            if got != want:
                said = "no result" if got is None else f"exit {got}, not {want},"
                out.append(finding(9, mod, f"{rel}/results.txt", f"{said} for {name} with {prover}"))
    return out


def check_module(cat: Catalog, module_id: str, graphs: dict[str, Graph],
                 example_findings: list[Finding]) -> list[BarFinding]:
    """Every bar finding of one module. example_findings is what validating the examples reported."""
    mod = cat.modules[module_id]
    out: list[BarFinding] = []

    def run(item: int, part) -> None:
        try:
            out.extend(part())
        except OSError as exc:  # such as a folder that may not be read
            out.append(finding(item, mod, relative(cat, exc.filename or "."), f"cannot be read ({type(exc).__name__})"))

    questions = 0

    def read_questions() -> list[BarFinding]:
        nonlocal questions
        questions, found = _questions(cat, mod)
        return found

    run(1, read_questions)
    run(2, lambda: _labels(mod, graphs[mod.id]))
    run(3, lambda: _terms(cat, mod, graphs))
    run(5, lambda: rule_findings(cat, mod, example_findings))
    run(6, lambda: _queries(cat, mod, questions))
    run(7, lambda: _private_data(cat, mod))
    run(8, lambda: _logic(cat, mod, graphs))
    return out


def check_bar(cat: Catalog, graphs: dict[str, Graph], example_findings: list[Finding]) -> list[BarFinding]:
    return [f for m in held(cat) for f in check_module(cat, m.id, graphs, example_findings)]


def notices(cat: Catalog, graphs: dict[str, Graph]) -> list[str]:
    """Things worth a look that do not fail the check, for each module held to the bar: its size, and
    a property that has the label of an imported term."""
    out = []
    for mod in held(cat):
        g = graphs.get(mod.id, Graph())
        n = sum(1 for s in g.subjects(RDF.type, OWL.Class)
                if isinstance(s, URIRef) and str(s).startswith(tuple(mod.prefixes.values())))
        if not SIZE[0] <= n <= SIZE[1]:
            out.append(f"{mod.id}: {mod.file}: {n} named classes; {SIZE[0]} to {SIZE[1]} is a small start")
        out += [f'{mod.id}: {mod.file}: {s} has the label "{label}" of {other}; is it a copy?'
                for s, label, other in _copies(cat, mod, graphs) if (s, RDF.type, OWL.Class) not in g]
    return out


# What a person still has to check, shown beside an item that is otherwise met.
DEEP_REMAINDER = "fixtures checked by name and parse only; ocat bar --deep validates them"
REMAINDER = {
    1: "not checked: written before any class",
    5: DEEP_REMAINDER,
    6: "not checked here: that each query gives its answer (the module's tests do)",
    7: "patterns only: real people and other secrets can pass",
    9: "from results.txt; not rerun, may be stale",
}
# Other checks of `ocat check` that belong to an item, by the module file they report.
SHARED_CHECKS = {2: ("documented", "grounded"), 3: ("tiers", "declared")}


def _concerns(cat: Catalog, mod: Module):
    """Whether a finding is about the module: its own files, or those of a module it imports."""
    closure = [cat.modules[m] for m in cat.closure(mod.id)]
    files = {f for m in closure for f in (m.file, *m.shapes)}
    files |= {relative(cat, p) for p in examples_of(cat, mod)}
    folders = tuple(f"{kind}/{m.id}" for m in closure for kind in ("queries", "logic", "examples/fixtures"))
    files |= {f"docs/{m.id}.md" for m in closure}

    def concerns(f: Finding) -> bool:
        if isinstance(f, BarFinding) and f.module == mod.id:
            return True
        where = f.where.split(": ")[0]
        return where in files or where in folders or where.startswith(tuple(d + "/" for d in folders))

    return concerns


def status(cat: Catalog, mod: Module, findings: list[Finding],
           deep: list[BarFinding] = ()) -> list[tuple[int, str, list[Finding]]]:
    """(item, state, findings that fail it) for one module, given everything `ocat check` found and
    what deep_check found. Item 4 counts the findings about the module's files and its imports."""
    out = []
    concerns = _concerns(cat, mod) if mod.bar else None
    for item in ITEMS:
        logic = mod.logic or (cat.root / "logic" / mod.id).is_dir()
        if not mod.bar or (item in LOGIC_ITEMS and not logic):
            out.append((item, "not held to the bar", []))
            continue
        failed = [f for f in [*findings, *deep]
                  if (isinstance(f, BarFinding) and f.module == mod.id and f.item == item)
                  or (f.check in SHARED_CHECKS.get(item, ()) and f.where == mod.file)]
        if item == 4:
            failed = [f for f in findings if concerns(f)]
        state = "not met" if failed else "not checked from files" if item == 4 else "met"
        out.append((item, state, failed))
    return out
