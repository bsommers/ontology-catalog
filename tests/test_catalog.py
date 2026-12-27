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
                               "shapes/scholarly.shacl.ttl",
                               "shapes/agent-capability.shacl.ttl",
                               "shapes/message-routing.shacl.ttl"]
    assert all((cat.root / f).is_file() for f in cat.shape_files)


def test_missing_shapes_file_is_a_finding(catalog_copy):
    (catalog_copy / "shapes/assessment.shacl.ttl").unlink()
    _, findings = parse_modules(Catalog(catalog_copy))
    assert [f.message for f in findings] == ["file missing"]


def _with(catalog_copy, module, **fields):
    data = json.loads((catalog_copy / "catalog.json").read_text())
    next(m for m in data["modules"] if m["id"] == module).update(fields)
    (catalog_copy / "catalog.json").write_text(json.dumps(data))
    return catalog_copy


@pytest.mark.parametrize("fields", [
    {"bar": "false"}, {"bar": "no"}, {"bar": 1}, {"bar": []}, {"logic": "true"}, {"bar_hosts": "schema.org"},
    {"bar_hosts": [1]}, {"bar_hosts": ["https://schema.org"]}, {"bar_hosts": ["a b"]},
])
def test_a_bar_field_of_the_wrong_type_is_an_error(catalog_copy, fields):
    with pytest.raises(CatalogError, match="scholarly"):
        Catalog(_with(catalog_copy, "scholarly", **fields))


@pytest.mark.parametrize("value", [False, None, 0])
def test_bar_false_null_or_zero_does_not_hold_a_module(catalog_copy, value):
    assert not Catalog(_with(catalog_copy, "scholarly", bar=value)).modules["scholarly"].bar


def test_only_a_tier3_module_can_be_held_to_the_bar(catalog_copy):
    with pytest.raises(CatalogError, match="assessment.*tier 3"):
        Catalog(_with(catalog_copy, "assessment", bar=True))


@pytest.mark.parametrize("text", ["{", '{"base": "x"}', '{"base": "x", "modules": [{}]}'])
def test_a_broken_catalog_file_is_an_error_that_names_it(catalog_copy, text):
    (catalog_copy / "catalog.json").write_text(text)
    with pytest.raises(CatalogError, match="catalog.json"):
        Catalog(catalog_copy)
