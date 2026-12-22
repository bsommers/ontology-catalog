import json

import pytest

from ontology_catalog.catalog import Catalog, CatalogError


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
