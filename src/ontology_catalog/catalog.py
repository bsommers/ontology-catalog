"""The module registry (catalog.json): files, IRIs, tiers, prefixes and import closures."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

from rdflib import Graph

STANDARD_PREFIXES = {
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "owl": "http://www.w3.org/2002/07/owl#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "skos": "http://www.w3.org/2004/02/skos/core#",
    "dcterms": "http://purl.org/dc/terms/",
    "prov": "http://www.w3.org/ns/prov#",
    "sh": "http://www.w3.org/ns/shacl#",
}

TIER_RANK = {"1": 1, "2": 2, "3": 3, "4": 4}


class CatalogError(Exception):
    pass


HOST_NAME = re.compile(r"[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*")


def _flag(entry: dict, key: str) -> bool:
    """A true or false field of a module entry. Missing, null and 0 also mean false."""
    value = entry.get(key)
    if value is True or value is False:
        return value
    if value is None or (type(value) is int and value == 0):
        return False
    raise CatalogError(f'catalog.json: {entry.get("id")}: "{key}" must be true or false')


BOM = "\ufeff"
BOM_MESSAGE = "starts with a byte order mark; remove it"


def _expect(entry: dict, key: str, value: object, ok: bool, wanted: str) -> None:
    if not ok:
        raise CatalogError(f'catalog.json: {entry.get("id")}: "{key}" must be {wanted}')


def _names(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def _module(m: dict) -> "Module":
    for key in ("id", "iri", "file"):
        _expect(m, key, m[key], isinstance(m[key], str), "a string")
    _expect(m, "tier", m["tier"], type(m["tier"]) in (str, int), "a number or a string")
    prefixes, imports, shapes = m.get("prefixes", {}), m.get("imports", []), m.get("shapes", [])
    vendored, load, generated = m.get("vendored", False), m.get("load", True), m.get("generated")
    _expect(m, "prefixes", prefixes, isinstance(prefixes, dict) and _names(list(prefixes.values())),
            "an object of strings")
    _expect(m, "imports", imports, _names(imports), "a list of module ids")
    _expect(m, "shapes", shapes, _names(shapes), "a list of file names")
    _expect(m, "vendored", vendored, type(vendored) is bool, "true or false")
    _expect(m, "load", load, type(load) is bool, "true or false")
    _expect(m, "generated", generated, generated is None or isinstance(generated, str), "a string")
    hosts = m.get("bar_hosts", [])
    _expect(m, "bar_hosts", hosts, _names(hosts) and all(HOST_NAME.fullmatch(h) for h in hosts),
            "a list of host names")
    mod = Module(
        id=m["id"], tier=str(m["tier"]), iri=m["iri"], file=m["file"],
        prefixes=prefixes, imports=tuple(imports), vendored=vendored, load=load,
        generated=generated, shapes=tuple(shapes),
        bar=_flag(m, "bar"), logic=_flag(m, "logic"), bar_hosts=tuple(hosts),
    )
    if mod.bar and mod.tier != "3":
        raise CatalogError(f'catalog.json: {mod.id}: "bar": true is only for a tier 3 module; '
                           f"this one is tier {mod.tier}")
    return mod


def find_root(start: Path | None = None) -> Path:
    """The repository root: OCAT_ROOT, else the nearest directory upward holding catalog.json."""
    env = os.environ.get("OCAT_ROOT")
    if env:
        return Path(env).resolve()
    for d in [(start or Path.cwd()).resolve(), *(start or Path.cwd()).resolve().parents]:
        if (d / "catalog.json").is_file():
            return d
    here = Path(__file__).resolve().parents[2]
    if (here / "catalog.json").is_file():
        return here
    raise CatalogError("no catalog.json found here or above; run from the repository or set OCAT_ROOT")


@dataclass(frozen=True)
class Module:
    id: str
    tier: str
    iri: str
    file: str
    prefixes: dict[str, str] = field(default_factory=dict)
    imports: tuple[str, ...] = ()
    vendored: bool = False
    load: bool = True
    generated: str | None = None
    shapes: tuple[str, ...] = ()
    bar: bool = False  # held to the bar for a domain, see docs/bar.md
    logic: bool = False  # has a logic companion in logic/<id>/
    bar_hosts: tuple[str, ...] = ()  # more hosts its examples may name

    @property
    def rank(self) -> int | None:
        return TIER_RANK.get(self.tier)


class Catalog:
    def __init__(self, root: Path | None = None):
        self.root = root or find_root()
        try:
            text = (self.root / "catalog.json").read_text(encoding="utf-8")
            if text.startswith(BOM):
                raise CatalogError(f"catalog.json: {BOM_MESSAGE}")
            data = json.loads(text)
        except (OSError, ValueError, RecursionError) as exc:
            raise CatalogError(f"catalog.json: cannot be read ({type(exc).__name__}: {exc})") from exc
        self.modules: dict[str, Module] = {}
        try:
            self.base: str = data["base"]
            if not isinstance(self.base, str):
                raise CatalogError('catalog.json: "base" must be a string')
            if not isinstance(data["modules"], list):
                raise CatalogError('catalog.json: "modules" must be a list')
            for m in data["modules"]:
                mod = _module(m)
                if mod.id in self.modules:
                    raise CatalogError(f"duplicate module id {mod.id}")
                self.modules[mod.id] = mod
        except (KeyError, TypeError, AttributeError) as exc:
            raise CatalogError(f"catalog.json: malformed ({type(exc).__name__}: {exc})") from exc
        for mod in self.modules.values():
            for dep in mod.imports:
                if dep not in self.modules:
                    raise CatalogError(f"{mod.id} imports unknown module {dep}")

    def path(self, mod: Module | str) -> Path:
        m = self.modules[mod] if isinstance(mod, str) else mod
        return self.root / m.file

    @property
    def shape_files(self) -> list[str]:
        """Repository-relative SHACL files the modules declare, in catalog order, without repeats."""
        return list(dict.fromkeys(f for m in self.modules.values() for f in m.shapes))

    def closure(self, module_id: str) -> list[str]:
        """Module ids in the import closure of module_id, itself included, dependencies first."""
        seen: list[str] = []

        def visit(mid: str, stack: tuple[str, ...]) -> None:
            if mid in stack:
                raise CatalogError("import cycle: " + " -> ".join((*stack, mid)))
            if mid in seen:
                return
            for dep in self.modules[mid].imports:
                visit(dep, (*stack, mid))
            seen.append(mid)

        visit(module_id, ())
        return seen

    @cached_property
    def prefixes(self) -> dict[str, str]:
        out = dict(STANDARD_PREFIXES)
        for mod in self.modules.values():
            out.update(mod.prefixes)
        return out

    def namespace_owner(self, iri: str) -> Module | None:
        """The module whose declared prefix namespace contains iri (longest match)."""
        best: tuple[int, Module] | None = None
        for mod in self.modules.values():
            for ns in mod.prefixes.values():
                if iri.startswith(ns) and (best is None or len(ns) > best[0]):
                    best = (len(ns), mod)
        if best and best[1].id == "bfo" and not iri.startswith(best[1].prefixes["obo"] + "BFO_"):
            return None
        return best[1] if best else None

    def expand(self, curie: str) -> str:
        if curie.startswith("<") and curie.endswith(">"):
            return curie[1:-1]
        prefix, _, local = curie.partition(":")
        if prefix not in self.prefixes:
            raise CatalogError(f"unknown prefix in {curie!r}")
        return self.prefixes[prefix] + local

    def load(self, module_ids: list[str] | None = None) -> Graph:
        """One graph holding the given modules (default: all loadable modules)."""
        g = Graph()
        ids = module_ids if module_ids is not None else list(self.modules)
        for mid in ids:
            mod = self.modules[mid]
            if not mod.load:
                continue
            g.parse(self.path(mod), format="turtle")
        for p, ns in self.prefixes.items():
            g.bind(p, ns, override=True)
        return g
