"""Write a module's declarations in OntoLogic, so that hand-written rules can be checked by solvers.

The output holds the module's classes, the classes its SHACL rules name, their ancestors, the object
properties those rules use, the individuals of those classes and the disjointness that the OWL files
state between them. It is a pure function of the Turtle and shapes files.
"""
from __future__ import annotations

import re
from itertools import combinations
from pathlib import Path

from rdflib import OWL, RDF, RDFS, Graph, Literal, URIRef
from rdflib.collection import Collection

from .catalog import Catalog, CatalogError

ENTITY = URIRef("http://purl.obolibrary.org/obo/BFO_0000001")
SH_SELECT = URIRef("http://www.w3.org/ns/shacl#select")
SKIPPED_PARENTS = (OWL.Thing, RDFS.Resource)


def default_path(cat: Catalog, module_id: str) -> Path:
    return cat.root / "logic" / module_id / "declarations.logic"


def _shape_terms(cat: Catalog, module_id: str) -> set[URIRef]:
    """Every IRI the module's shapes name, in triples or in the text of their SPARQL queries."""
    out: set[URIRef] = set()
    for f in cat.modules[module_id].shapes:
        shapes = Graph().parse(cat.root / f, format="turtle")
        out.update(t for triple in shapes for t in triple if isinstance(t, URIRef))
        for query in shapes.objects(None, SH_SELECT):
            for prefix, local in re.findall(r"\b([A-Za-z][\w-]*):(\w+)", str(query)):
                if prefix in cat.prefixes:
                    out.add(URIRef(cat.prefixes[prefix] + local))
    return out


def declarations(cat: Catalog, module_id: str) -> str:
    """The OntoLogic declarations of one module, as text."""
    if module_id not in cat.modules:
        raise CatalogError(f"unknown module {module_id}")
    g = cat.load(cat.closure(module_id))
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

    individuals: dict[URIRef, URIRef] = {}
    for s, t in g.subject_objects(RDF.type):
        if isinstance(s, URIRef) and t in parents and (s, RDF.type, OWL.NamedIndividual) in g:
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
            f"; Declarations of the {module_id} module and what it needs from its imports."]
    spaces = [f'(namespace {p} "{used[p]}")' for p in sorted(used)]
    blocks = ["\n".join(head), "\n".join(spaces)]
    blocks += ["\n".join([f";; {title}", "", *lines]) for title, lines in sections if lines]
    return "\n\n".join(blocks) + "\n"
