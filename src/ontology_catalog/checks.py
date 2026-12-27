"""Structural checks over the catalog. Each returns a list of findings; empty means it passed."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from rdflib import OWL, RDF, RDFS, BNode, Graph, Literal, URIRef
from rdflib.collection import Collection
from rdflib.namespace import SKOS

from .catalog import BOM, BOM_MESSAGE, Catalog, CatalogError, Module

CATALOG_OWNED_TIERS = {"2", "3", "meta", "bridge"}
DECLARATION_TYPES = {OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty, OWL.AnnotationProperty,
                     OWL.NamedIndividual, OWL.Ontology, SKOS.Concept, SKOS.ConceptScheme}
BFO_ROOT = URIRef("http://purl.obolibrary.org/obo/BFO_0000001")


@dataclass(frozen=True)
class Finding:
    check: str
    where: str
    message: str

    def __str__(self) -> str:
        return f"[{self.check}] {self.where}: {self.message}"


def has_bom(path: Path) -> bool:
    try:
        with path.open("rb") as f:
            return f.read(3) == BOM.encode("utf-8")
    except OSError:
        return False  # the read that follows reports it


def _looping_lists(graphs: dict[str, Graph]) -> list[str]:
    """The files that hold a list which leads back into itself. Reading such a list cannot end."""
    edges: dict = {}
    for rel, g in graphs.items():
        for node, rest in g.subject_objects(RDF.rest):
            edges.setdefault(node, []).append((rest, rel))
    looping: set[str] = set()
    done: set = set()
    for start in edges:
        if start in done:
            continue
        path, todo = {start}, [(start, iter(edges[start]))]
        while todo:
            node, ahead = todo[-1]
            step = next(ahead, None)
            if step is None:
                todo.pop()
                path.discard(node)
                done.add(node)
            elif step[0] in path:
                looping.add(step[1])
            elif step[0] not in done:
                path.add(step[0])
                todo.append((step[0], iter(edges.get(step[0], ()))))
    return sorted(looping)


def parse_modules(cat: Catalog) -> tuple[dict[str, Graph], list[Finding]]:
    graphs, findings = {}, []
    by_file: dict[str, Graph] = {}

    def parse(rel: str) -> Graph | None:
        path = cat.root / rel
        try:
            if not path.is_file():
                findings.append(Finding("parse", rel, "file missing"))
            elif has_bom(path):
                findings.append(Finding("parse", rel, BOM_MESSAGE))
            else:
                by_file[rel] = Graph().parse(path, format="turtle")
                return by_file[rel]
        except Exception as exc:  # rdflib raises several parser exception types
            findings.append(Finding("parse", rel, f"{type(exc).__name__}: {exc}"))
        return None

    for mod in cat.modules.values():
        if (g := parse(mod.file)) is not None:
            graphs[mod.id] = g
    for rel in cat.shape_files:
        parse(rel)
    findings += [Finding("parse", rel, "a list loops back on itself (rdf:rest)")
                 for rel in _looping_lists(by_file)]
    return graphs, findings


def check_headers(cat: Catalog, graphs: dict[str, Graph]) -> list[Finding]:
    out = []
    for mid, g in graphs.items():
        mod = cat.modules[mid]
        iri = URIRef(mod.iri)
        if (iri, RDF.type, OWL.Ontology) not in g:
            if mod.id == "bfo":
                continue
            out.append(Finding("header", mod.file, f"no owl:Ontology {mod.iri}"))
            continue
        if mod.vendored:
            continue
        declared = {str(o) for o in g.objects(iri, OWL.imports)}
        expected = {cat.modules[d].iri for d in mod.imports}
        if declared != expected:
            out.append(Finding("header", mod.file, f"owl:imports {sorted(declared)} but catalog.json says {sorted(expected)}"))
        tier = g.value(iri, URIRef(cat.prefixes["ocat"] + "tier"))
        if str(tier) != mod.tier:
            out.append(Finding("header", mod.file, f"ocat:tier {tier} but catalog.json says {mod.tier}"))
    return out


def _iris(g: Graph):
    for s, p, o in g:
        for t in (s, p, o):
            if isinstance(t, URIRef):
                yield t
        if isinstance(o, Literal) and o.datatype is not None:
            yield o.datatype


def check_tiers(cat: Catalog, graphs: dict[str, Graph]) -> list[Finding]:
    """A module may use terms only from modules in its import closure, and never from a higher tier.
    Bridges may use any tier but still only what they import."""
    out = []
    for mid, g in graphs.items():
        mod = cat.modules[mid]
        if mod.vendored:
            continue
        closure = set(cat.closure(mid))
        if "cco" in closure:
            closure.add("bfo")
        seen: set[tuple[str, str]] = set()
        for iri in _iris(g):
            owner = cat.namespace_owner(str(iri))
            if owner is None or owner.id == mid or (owner.id, str(iri)) in seen:
                continue
            seen.add((owner.id, str(iri)))
            if owner.id not in closure:
                out.append(Finding("tiers", mod.file, f"uses {iri} from {owner.id}, which it does not import"))
            elif mod.rank is not None and owner.rank is not None and owner.rank > mod.rank:
                out.append(Finding("tiers", mod.file, f"tier {mod.tier} uses tier {owner.tier} term {iri}"))
    return out


def check_declared(cat: Catalog, graphs: dict[str, Graph]) -> list[Finding]:
    """Every term used from a catalog-known namespace is declared somewhere (catches typos such as a
    wrong CCO number)."""
    declared: set[URIRef] = set()
    for g in graphs.values():
        for s, o in g.subject_objects(RDF.type):
            if isinstance(s, URIRef):
                declared.add(s)
    namespaces = {ns for m in cat.modules.values() for ns in m.prefixes.values()}
    out = []
    for mid, g in graphs.items():
        mod = cat.modules[mid]
        if mod.vendored:
            continue
        missing = sorted({str(i) for i in _iris(g) if cat.namespace_owner(str(i)) and i not in declared
                          and str(i) != mod.iri and str(i) not in namespaces})
        out += [Finding("declared", mod.file, f"{i} is used but declared nowhere") for i in missing]
    return out


def _owned(cat: Catalog, mod: Module) -> bool:
    return mod.tier in CATALOG_OWNED_TIERS and not mod.vendored


def check_documented(cat: Catalog, graphs: dict[str, Graph]) -> list[Finding]:
    """Each class and property a catalog module declares in its own namespace has one English label
    and one definition."""
    out = []
    for mid, g in graphs.items():
        mod = cat.modules[mid]
        if not _owned(cat, mod) or not mod.prefixes:
            continue
        namespaces = tuple(mod.prefixes.values())
        for t in (OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty, OWL.AnnotationProperty):
            for s in g.subjects(RDF.type, t):
                if not isinstance(s, URIRef) or not str(s).startswith(namespaces):
                    continue
                labels = [l for l in g.objects(s, RDFS.label) if getattr(l, "language", None) == "en"]
                defs = [d for d in g.objects(s, SKOS.definition) if getattr(d, "language", None) == "en"]
                if len(labels) != 1:
                    out.append(Finding("documented", mod.file, f"{s} has {len(labels)} English labels"))
                if len(defs) != 1:
                    out.append(Finding("documented", mod.file, f"{s} has {len(defs)} English definitions"))
    return out


def _superclasses(g: Graph, c: URIRef, seen: set[URIRef]) -> set[URIRef]:
    if c in seen:
        return set()
    seen.add(c)
    result = {c}
    for o in list(g.objects(c, RDFS.subClassOf)) + list(g.objects(c, OWL.equivalentClass)):
        if isinstance(o, URIRef):
            result |= _superclasses(g, o, seen)
        elif isinstance(o, BNode) and (members := g.value(o, OWL.unionOf)) is not None:
            shared = None
            for m in Collection(g, members):
                a = _superclasses(g, m, set(seen))
                shared = a if shared is None else shared & a
            result |= shared or set()
    return result


def check_grounded(cat: Catalog, merged: Graph) -> list[Finding]:
    """Every class in a tier 2 or tier 3 catalog namespace reaches a BFO class."""
    out = []
    for mod in cat.modules.values():
        if mod.tier not in {"2", "3"} or mod.vendored:
            continue
        for ns in mod.prefixes.values():
            if not ns.startswith(cat.base):
                continue
            for s in merged.subjects(RDF.type, OWL.Class):
                if isinstance(s, URIRef) and str(s).startswith(ns):
                    if BFO_ROOT not in _superclasses(merged, s, set()):
                        out.append(Finding("grounded", mod.file, f"{s} does not reach bfo:entity"))
    return out


def check_generated(cat: Catalog) -> list[Finding]:
    from .generate import stale_outputs
    from .sources import verify_snapshot
    out: list[Finding] = []
    try:
        out += [Finding("generated", p, "snapshot changed") for p in verify_snapshot(cat)]
        out += [Finding("generated", p, "stale; run: ocat generate") for p in stale_outputs(cat)]
    except CatalogError as exc:
        where, _, message = str(exc).partition(": ")
        out.append(Finding("generated", where, message))
    except Exception as exc:  # an input that reads but is not what is expected
        name = getattr(exc, "filename", None)
        where = Path(name).relative_to(cat.root).as_posix() if name else "sources/ or mappings/"
        out.append(Finding("generated", where, f"cannot be used ({type(exc).__name__}: {exc})"))
    return out


def _upward(edges: dict, start) -> set:
    seen, todo = set(), [start]
    while todo:
        x = todo.pop()
        if x not in seen:
            seen.add(x)
            todo.extend(edges.get(x, ()))
    return seen


def rdfs_entail(data: Graph, ont: Graph) -> Graph:
    """data, plus what ont states about the nodes data mentions, plus the super-property statements
    and the superclasses of the stated types of both.

    pyshacl mixes ont_graph into the data only when it runs inference, which costs over a minute
    on the CCO closure, so this does the part the shapes need. Types are not inferred from rdfs:domain or rdfs:range: game:canPerform has range gact:ActionType,
    so a faction given as its value would be typed an action type and pass the sh:class check that
    exists to catch it."""
    both = ont + data
    sub_c: dict = {}
    sub_p: dict = {}
    for s, o in both.subject_objects(RDFS.subClassOf):
        sub_c.setdefault(s, set()).add(o)
    for s, o in both.subject_objects(RDFS.subPropertyOf):
        sub_p.setdefault(s, set()).add(o)
    out = Graph()
    for prefix, ns in data.namespaces():
        out.bind(prefix, ns)
    stated = Graph()
    stated += data
    nodes = {n for t in data for n in (t[0], t[2]) if isinstance(n, URIRef)}
    for n in nodes:
        for p, o in ont.predicate_objects(n):
            stated.add((n, p, o))
    types: set = set()
    for s, p, o in stated:
        for q in _upward(sub_p, p):
            out.add((s, q, o))
            if q == RDF.type:
                types.add((s, o))
    for s, c in types:
        for d in _upward(sub_c, c):
            out.add((s, RDF.type, d))
    return out


def shacl_report(cat: Catalog, data: Graph, ontology: Graph | None = None) -> tuple[bool, Graph, str]:
    """Validate data against every shapes file the catalog declares: conforms, results graph, text."""
    from pyshacl import validate
    shapes = Graph()
    for rel in cat.shape_files:
        shapes.parse(cat.root / rel, format="turtle")
    ont = ontology if ontology is not None else cat.load()
    conforms, results, text = validate(rdfs_entail(data, ont), shacl_graph=shapes, ont_graph=ont,
                                       inference="none", advanced=True, allow_warnings=True)
    return bool(conforms), results, text


def shacl_validate(cat: Catalog, data: Graph, ontology: Graph | None = None) -> tuple[bool, str]:
    conforms, _, text = shacl_report(cat, data, ontology)
    return conforms, text


def check_examples(cat: Catalog, merged: Graph) -> list[Finding]:
    out = []
    for path in sorted((cat.root / "examples/tier4").glob("*.ttl")):
        rel = str(path.relative_to(cat.root))
        if has_bom(path):
            out.append(Finding("encoding", rel, BOM_MESSAGE))
            continue
        try:
            data = Graph().parse(path, format="turtle")
            ok, text = shacl_validate(cat, data, merged)
        except Exception as exc:  # parser and validator raise several exception types
            out.append(Finding("examples", rel, f"cannot be validated ({type(exc).__name__}: {exc})"))
            continue
        if not ok:
            out.append(Finding("shacl", rel, text.strip()))
    return out


def run_all(cat: Catalog, state: dict | None = None) -> list[Finding]:
    """Every check. A state dict, if given, gets the merged graph and the notices."""
    graphs, findings = parse_modules(cat)
    if findings:
        return findings
    findings += check_headers(cat, graphs)
    findings += check_tiers(cat, graphs)
    findings += check_declared(cat, graphs)
    findings += check_documented(cat, graphs)
    merged = Graph()
    for mid, g in graphs.items():
        if cat.modules[mid].load:
            merged += g
    findings += check_grounded(cat, merged)
    findings += check_generated(cat)
    examples = check_examples(cat, merged)
    findings += examples
    from .bar import check_bar, notices  # bar imports Finding from here
    findings += check_bar(cat, graphs, examples)
    if state is not None:
        state.update(merged=merged, notices=notices(cat, graphs))
    return findings
