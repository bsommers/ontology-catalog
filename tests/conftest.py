from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from rdflib import Graph, Namespace

from ontology_catalog.catalog import Catalog
from ontology_catalog.checks import parse_modules

ROOT = Path(__file__).resolve().parents[1]
GAME = Namespace("https://bsommers.github.io/ontology-catalog/tier3/game-core#")
GACT = Namespace("https://bsommers.github.io/ontology-catalog/tier3/game-action#")
GPROD = Namespace("https://bsommers.github.io/ontology-catalog/tier3/game-production#")
CCO = Namespace("https://www.commoncoreontologies.org/")
OCAT = Namespace("https://bsommers.github.io/ontology-catalog/meta#")


@pytest.fixture(scope="session")
def cat() -> Catalog:
    return Catalog(ROOT)


@pytest.fixture(scope="session")
def graphs(cat):
    graphs, findings = parse_modules(cat)
    assert findings == []
    return graphs


@pytest.fixture(scope="session")
def merged(cat, graphs) -> Graph:
    g = Graph()
    for mid, mg in graphs.items():
        if cat.modules[mid].load:
            g += mg
    return g


@pytest.fixture(scope="session")
def knights_json() -> dict:
    return json.loads((ROOT / "sources/game-factory/action-catalog/examples/knights.ontology.json").read_text())


@pytest.fixture
def catalog_copy(tmp_path) -> Path:
    """A writable copy of the catalog, without the virtualenv and build output."""
    dest = tmp_path / "catalog"
    shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns(".venv", "output", "__pycache__",
                                                              ".pytest_cache", "tests"))
    return dest
