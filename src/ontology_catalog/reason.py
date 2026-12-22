"""Run the HermiT reasoner (bundled with owlready2, needs Java) over the catalog.

Reports whether the merged modules, optionally with the tier 4 examples, are consistent, and which
named classes are unsatisfiable. A class that can have no instances is almost always a placement
that contradicts a BFO or CCO disjointness.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from rdflib import Graph

from .catalog import Catalog


@dataclass
class ReasonResult:
    consistent: bool
    unsatisfiable: list[str] = field(default_factory=list)
    error: str = ""


def reason(cat: Catalog, with_examples: bool = True, workdir: Path | None = None) -> ReasonResult:
    try:
        import owlready2
    except ImportError as exc:
        return ReasonResult(False, error=f"owlready2 is not installed ({exc}); run: uv sync --extra reason")
    g = cat.load()
    if with_examples:
        for p in sorted((cat.root / "examples/tier4").glob("*.ttl")):
            g.parse(p, format="turtle")
    # Imports are already merged; drop them so owlready2 does not fetch anything.
    from rdflib import OWL
    g.remove((None, OWL.imports, None))
    workdir = workdir or (cat.root / "output/reason")
    workdir.mkdir(parents=True, exist_ok=True)
    owl_file = workdir / "merged.owl"
    g.serialize(owl_file, format="xml")

    world = owlready2.World()
    onto = world.get_ontology(owl_file.resolve().as_uri()).load()
    try:
        with onto:
            owlready2.sync_reasoner_hermit(world, infer_property_values=False, debug=0)
    except owlready2.OwlReadyInconsistentOntologyError as exc:
        return ReasonResult(False, error=str(exc).strip().splitlines()[-1] if str(exc).strip() else "inconsistent")
    except Exception as exc:  # Java missing, HermiT crash
        return ReasonResult(False, error=f"{type(exc).__name__}: {exc}")
    unsat = sorted(c.iri for c in world.inconsistent_classes()
                   if c.iri.startswith(cat.base) or "game-factory-lines" in c.iri)
    return ReasonResult(not unsat, unsatisfiable=unsat)
