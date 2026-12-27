"""Write a module's declarations in OntoLogic, so that hand-written rules can be checked by solvers.

The output holds the module's classes, the classes its SHACL rules name, their ancestors, the object
properties those rules use, the individuals of those classes that owl:oneOf closes, the individuals
of those classes that the rules name, and the disjointness that the OWL files state between the
classes. It is a pure function of the Turtle and shapes files.

OntoLogic 1.8.3 accepts a name that nothing declares, so a misspelt name can make a clash go away
without any message. undeclared_names finds such names in a logic file.
"""
from __future__ import annotations

import re
from itertools import combinations
from pathlib import Path

from rdflib import OWL, RDF, RDFS, Graph, Literal, URIRef
from rdflib.collection import Collection

from .catalog import BOM, BOM_MESSAGE, Catalog, CatalogError

ENTITY = URIRef("http://purl.obolibrary.org/obo/BFO_0000001")
SH_SELECT = URIRef("http://www.w3.org/ns/shacl#select")
SKIPPED_PARENTS = (OWL.Thing, RDFS.Resource)
# A string takes its closing quote if it has one, so that an unclosed one is read once.
TOKEN = re.compile(r'("(?:\\.|[^"\\])*+("?))|(;[^\n]*)|([()])|([^\s()";]+)', re.S)
# prefix:name in the text of a SPARQL query
CURIE = re.compile(r"(?<![\w-])-*+([A-Za-z][\w-]*+):(\w+)")
# <IRI> in the text of a SPARQL query
FULL_IRI = re.compile(r"<(https?://[^<>\"{}\s]++)>")
# Words of the language itself, which no file declares.
KEYWORDS = frozenset("and or not implies if iff = eq != ne < > <= >= + - * / "
                     "true false True False top bottom Top Bottom".split())
NUMBER = re.compile(r"[+-]?\d+(\.\d+)?([eE][+-]?\d+)?")


class LogicError(CatalogError):
    """A logic file that cannot be read or is not well formed."""


def default_path(cat: Catalog, module_id: str) -> Path:
    return cat.root / "logic" / module_id / "declarations.logic"


def curies(text: str) -> list[tuple[str, str]]:
    return CURIE.findall(text)


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise LogicError(f"{path.name} cannot be read ({type(exc).__name__})") from exc


def parse_forms(text: str, name: str) -> list:
    """The top-level forms of a logic file as nested lists. Strings stay quoted, comments go."""
    if text.startswith(BOM):
        raise LogicError(f"{name} {BOM_MESSAGE}")
    stack: list[list] = [[]]
    for string, closing, comment, paren, word in TOKEN.findall(text):
        if string and not closing:
            raise LogicError(f"{name} has an unterminated string")
        if paren == "(":
            stack.append([])
        elif paren == ")":
            if len(stack) == 1:
                raise LogicError(f"{name} has unbalanced parentheses")
            form = stack.pop()
            stack[-1].append(form)
        elif string or word:
            stack[-1].append(string or word)
    if len(stack) > 1:
        raise LogicError(f"{name} has unbalanced parentheses")
    if not stack[0]:
        raise LogicError(f"{name} is empty")
    return stack[0]


def _check_shape(path: Path, form) -> None:
    """Fail on a form that lacks what is later read from it, or has a list where a name is read."""
    def bad(what: str):
        raise LogicError(f"{path.name} has a malformed {what}")

    if not isinstance(form, list):
        bad(f"top-level form: {form[:40]}")
    if not form or not isinstance(form[0], str):
        bad("form whose head is a list or is missing")
    head = form[0]
    if head[0] == '"' or NUMBER.fullmatch(head):
        bad(f"form: {head[:40]} is not a head")

    def names(part: list) -> bool:
        return all(isinstance(x, str) for x in part)

    if head in ("def-concept", "def-individual"):
        ok = len(form) > 1 and names(form[1:])
    elif head == "def-property":
        ok = len(form) > 2 and names(form[1:3])
    elif head == "def-relation":
        cut = next((i for i, x in enumerate(form) if isinstance(x, str) and x.startswith(":")), len(form))
        ok = cut > 3 and names(form[1:cut])
    elif head == "import":
        ok = len(form) > 1 and isinstance(form[1], str)
    elif head == "def-axiom":
        ok = len(form) > 2
    else:
        return
    if not ok:
        bad(f"{head} form")


def _used(form, bound: frozenset[str]):
    """The names an axiom refers to, leaving out keywords, numbers, strings and bound variables."""
    if isinstance(form, str):
        if form not in bound and form not in KEYWORDS and form[0] != '"' and not NUMBER.fullmatch(form):
            yield form
        return
    if len(form) == 3 and form[0] in ("forall", "exists") and isinstance(form[1], list):
        for v in form[1]:
            if isinstance(v, list):
                yield from _used(v[1], frozenset())
        bound = bound | {v if isinstance(v, str) else v[0] for v in form[1]}
        form = form[2:]
    for part in form:
        yield from _used(part, bound)


def undeclared_names(path: Path) -> list[str]:
    """The names used in a logic file that neither it nor a file it imports declares."""
    declared: set[str] = set()
    seen: set[Path] = set()

    def load(file: Path) -> list:
        seen.add(file.resolve())
        forms = parse_forms(_read(file), file.name)
        for f in forms:
            _check_shape(file, f)
            if f[0] in ("def-concept", "def-individual", "def-property", "def-relation"):
                declared.add(f[1])
            elif f[0] == "import":
                other = file.parent / f[1].strip('"')
                try:
                    beside = other.is_file()
                except OSError:  # such as a name that is too long
                    beside = False
                if not beside:
                    raise LogicError(f"{file.name} has an import form of a file that is not beside it")
                if other.resolve() not in seen:
                    load(other)
        return forms

    used: list[str] = []
    try:
        forms = load(path)
    except RecursionError as exc:
        raise LogicError(f"{path.name} is nested too deeply") from exc
    for f in forms:
        if f[0] in ("def-concept", "def-individual"):
            used += f[2:]
        elif f[0] == "def-property":
            used += f[2:3]  # the domain; the next word is a value type
        elif f[0] == "def-relation":
            cut = next((i for i, x in enumerate(f) if isinstance(x, str) and x.startswith(":")), len(f))
            used += f[2:cut]
        elif f[0] == "def-axiom":
            try:
                used += _used(f[-1], frozenset())
            except (IndexError, TypeError, RecursionError) as exc:
                raise LogicError(f"{path.name} has a malformed def-axiom form") from exc
    return sorted(set(used) - declared)


def _shape_terms(cat: Catalog, module_id: str) -> set[URIRef]:
    """Every IRI the module's shapes name, in triples or in the text of their SPARQL queries."""
    out: set[URIRef] = set()
    for f in cat.modules[module_id].shapes:
        shapes = Graph().parse(cat.root / f, format="turtle")
        out.update(t for triple in shapes for t in triple if isinstance(t, URIRef))
        for query in shapes.objects(None, SH_SELECT):
            out.update(URIRef(iri) for iri in FULL_IRI.findall(str(query)))
            for prefix, local in curies(str(query)):
                if prefix in cat.prefixes:
                    out.add(URIRef(cat.prefixes[prefix] + local))
    return out


def check_problems(cat: Catalog, module_id: str, graphs: dict[str, Graph] | None = None,
                   declarations_file: Path | None = None) -> list[tuple[Path, str | None]]:
    """(file, None) if the declarations file is stale, and (file, name) for each name that a logic
    file of the module uses and nothing declares."""
    path = declarations_file or default_path(cat, module_id)
    text = declarations(cat, module_id, graphs)
    out = []
    if not path.is_file() or _read(path) != text:
        out.append((path, None))
    for f in sorted(default_path(cat, module_id).parent.glob("*.logic")):
        out += [(f, name) for name in undeclared_names(f)]
    return out


def declarations(cat: Catalog, module_id: str, graphs: dict[str, Graph] | None = None) -> str:
    """The OntoLogic declarations of one module, as text. graphs, the parsed modules, saves reading
    them again."""
    if module_id not in cat.modules:
        raise CatalogError(f"unknown module {module_id}")
    if graphs is None:
        g = cat.load(cat.closure(module_id))
    else:
        g = Graph()
        for mid in cat.closure(module_id):
            if cat.modules[mid].load:
                g += graphs[mid]
    own = Graph().parse(cat.path(module_id), format="turtle")
    named = _shape_terms(cat, module_id)
    used: dict[str, str] = {}

    def curie(iri: URIRef) -> str:
        best = max((p for p, ns in cat.prefixes.items() if str(iri).startswith(ns)),
                   key=lambda p: len(cat.prefixes[p]), default=None)
        if best is None:
            raise CatalogError(f"no prefix for {iri}")
        used[best] = cat.prefixes[best]
        return f"{best}:{str(iri)[len(cat.prefixes[best]):]}"

    def is_class(t) -> bool:
        return isinstance(t, URIRef) and (t, RDF.type, OWL.Class) in g

    properties = sorted(t for t in named if (t, RDF.type, OWL.ObjectProperty) in g)
    ends = {}
    for p in properties:
        ends[p] = [min((c for c in g.objects(p, axis) if is_class(c)), default=ENTITY)
                   for axis in (RDFS.domain, RDFS.range)]

    todo = [c for c in own.subjects(RDF.type, OWL.Class) if isinstance(c, URIRef)]
    todo += [t for t in named if is_class(t)]
    todo += [c for pair in ends.values() for c in pair]
    parents: dict[URIRef, list[URIRef]] = {}
    while todo:
        c = todo.pop()
        if c in parents:
            continue
        parents[c] = [p for p in g.objects(c, RDFS.subClassOf)
                      if isinstance(p, URIRef) and p not in SKIPPED_PARENTS]
        todo += parents[c]

    disjoint: set[tuple[str, str]] = set()

    def add_disjoint(a, b) -> None:
        if a in parents and b in parents and a != b:
            disjoint.add(tuple(sorted((curie(a), curie(b)))))

    for a, b in g.subject_objects(OWL.disjointWith):
        add_disjoint(a, b)
    for node in g.subjects(RDF.type, OWL.AllDisjointClasses):
        for a, b in combinations(Collection(g, g.value(node, OWL.members)), 2):
            add_disjoint(a, b)

    def closed(c) -> bool:
        """Whether c, or a class above it, is listed by owl:oneOf."""
        return any((x, OWL.oneOf, None) in g
                   for up in g.transitive_objects(c, RDFS.subClassOf) if isinstance(up, URIRef)
                   for x in (up, *g.objects(up, OWL.equivalentClass),
                             *g.subjects(OWL.equivalentClass, up)))

    # A member of an open class that no rule names is left out: each one adds a "different" axiom
    # for every other, and CVC5 gives no answer on too many.
    individuals: dict[URIRef, URIRef] = {}
    for s, t in g.subject_objects(RDF.type):
        if (isinstance(s, URIRef) and t in parents and (s, RDF.type, OWL.NamedIndividual) in g
                and (s in named or closed(t))):
            individuals[s] = min(t, individuals.get(s, t))
    different: set[tuple[str, str]] = set()
    for node in g.subjects(RDF.type, OWL.AllDifferent):
        members = g.value(node, OWL.distinctMembers) or g.value(node, OWL.members)
        for a, b in combinations(Collection(g, members), 2):
            if a in individuals and b in individuals:
                different.add(tuple(sorted((curie(a), curie(b)))))

    def comment(t) -> str:
        label = g.value(t, RDFS.label)
        return f"; {label}\n" if isinstance(label, Literal) else ""

    classes, extra = [], []
    for name, c in sorted((curie(c), c) for c in parents):
        ups = sorted(curie(p) for p in parents[c])
        classes.append(f"{comment(c)}(def-concept {' '.join([name, *ups[:1]])})")
        extra += [(name, up) for up in ups[1:]]
    relations = [f"{comment(p)}(def-relation {name} {curie(ends[p][0])} {curie(ends[p][1])})"
                 for name, p in sorted((curie(p), p) for p in properties)]
    constants = [f"(def-individual {name} {curie(individuals[i])})"
                 for name, i in sorted((curie(i), i) for i in individuals)]
    sections = [
        ("Classes", classes),
        ("Further parents (def-concept takes one)",
         [f'(def-axiom "subclass {a} {b}" (forall (x) (implies ({a} x) ({b} x))))' for a, b in extra]),
        ("Object properties the rules use", relations),
        ("Disjoint classes, as the OWL files state them",
         [f'(def-axiom "disjoint {a} {b}" (forall (x) (implies ({a} x) (not ({b} x)))))'
          for a, b in sorted(disjoint)]),
        ("Individuals", constants),
        ("Different individuals",
         [f'(def-axiom "different {a} {b}" (not (= {a} {b})))' for a, b in sorted(different)]),
    ]
    head = [f"; Generated by: ocat logic {module_id}. Do not edit.",
            f"; Declarations of the {module_id} module and what it needs from its imports.",
            "; OntoLogic needs a domain and a range for each relation. Where the OWL files give no single class as",
            "; the domain or range, obo:BFO_0000001 (entity) is written."]
    spaces = [f'(namespace {p} "{used[p]}")' for p in sorted(used)]
    blocks = ["\n".join(head), "\n".join(spaces)]
    blocks += ["\n".join([f";; {title}", "", *lines]) for title, lines in sections if lines]
    return "\n\n".join(blocks) + "\n"
