import json

import pytest

from ontology_catalog.catalog import Catalog, CatalogError
from ontology_catalog.checks import parse_modules


def test_every_module_file_exists(cat):
    for mod in cat.modules.values():
        assert cat.path(mod).is_file(), mod.file


def test_closure_follows_imports(cat):
    closure = cat.closure("game-production")
    for mid in ("game-asset", "game-core", "game-action", "software-development", "information-asset",
                "cco", "meta"):
        assert mid in closure


def test_import_cycle_is_rejected(catalog_copy):
    data = json.loads((catalog_copy / "catalog.json").read_text())
    for m in data["modules"]:
        if m["id"] == "information-asset":
            m["imports"].append("software-development")
    (catalog_copy / "catalog.json").write_text(json.dumps(data))
    with pytest.raises(CatalogError):
        Catalog(catalog_copy).closure("software-development")


def test_namespace_owner_prefers_longest_match(cat):
    assert cat.namespace_owner(cat.prefixes["game"] + "Character").id == "game-core"
    assert cat.namespace_owner("http://purl.obolibrary.org/obo/BFO_0000001").id == "bfo"
    assert cat.namespace_owner("http://purl.obolibrary.org/obo/IAO_0000030") is None


def test_tiers_never_import_upward(cat):
    for mod in cat.modules.values():
        for dep in mod.imports:
            other = cat.modules[dep]
            if mod.rank is not None and other.rank is not None:
                assert other.rank <= mod.rank, f"{mod.id} imports higher-tier {dep}"


def test_declared_shapes_exist(cat):
    assert cat.shape_files == ["shapes/assessment.shacl.ttl", "shapes/digital-production.shacl.ttl",
                               "shapes/game.shacl.ttl", "shapes/music-production.shacl.ttl",
                               "shapes/repo.shacl.ttl", "shapes/code-mapping.shacl.ttl",
                               "shapes/code-weakness.shacl.ttl",
                               "shapes/control-assurance.shacl.ttl",
                               "shapes/scholarly.shacl.ttl"]
    assert all((cat.root / f).is_file() for f in cat.shape_files)


def test_missing_shapes_file_is_a_finding(catalog_copy):
    (catalog_copy / "shapes/assessment.shacl.ttl").unlink()
    _, findings = parse_modules(Catalog(catalog_copy))
    assert [f.message for f in findings] == ["file missing"]
