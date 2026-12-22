import copy

import pytest
from rdflib import RDF, Graph, URIRef

from ontology_catalog.convert import convert_game_ontology
from conftest import GAME, ROOT


def _convert(cat, doc):
    return convert_game_ontology(cat, doc, source="test.ontology.json")


def test_knights_converts_to_committed_example(cat, knights_json):
    text, errors = convert_game_ontology(
        cat, knights_json, source="sources/game-factory/action-catalog/examples/knights.ontology.json")
    assert errors == []
    assert text == (ROOT / "examples/tier4/knights.ttl").read_text()


def test_actions_become_abilities_of_catalog_types(cat, knights_json):
    text, _ = _convert(cat, knights_json)
    g = Graph().parse(data=text, format="turtle")
    abilities = list(g.subjects(RDF.type, GAME.Ability))
    assert abilities
    for a in abilities:
        assert len(list(g.objects(a, GAME.abilityOfType))) == 1


@pytest.mark.parametrize("mutate, message", [
    (lambda d: d.update(game="Not A Slug"), "lowercase slug"),
    (lambda d: d.update(extends="other@2"), "extends"),
    (lambda d: d["entities"].append({"id": "spell.fire", "kind": "spell"}), "unknown kind"),
    (lambda d: d["entities"].append({"id": "item.Bad_ID", "kind": "item"}), "id must be"),
    (lambda d: d["entities"].append(dict(d["entities"][0])), "duplicate id"),
    (lambda d: d["entities"].append({"id": "action.defense.teleport", "kind": "action"}), "not a catalog action"),
    (lambda d: d["entities"].append({"id": "item.bad", "kind": "item", "relations": {"can": []}}), "not allowed"),
    (lambda d: d["entities"].append({"id": "item.bad", "kind": "item",
                                     "relations": {"locatedIn": ["place.nowhere"]}}), "does not exist"),
    (lambda d: d["entities"].append({"id": "item.bad", "kind": "item",
                                     "relations": {"locatedIn": ["faction.crown"]}}), "has kind"),
])
def test_invalid_documents_are_rejected(cat, knights_json, mutate, message):
    doc = copy.deepcopy(knights_json)
    mutate(doc)
    text, errors = _convert(cat, doc)
    assert text == ""
    assert any(message in e for e in errors), errors


def test_library_asset_reference_resolves_under_base(cat, knights_json):
    text, _ = convert_game_ontology(cat, knights_json, source="x", base="https://example.org/g/")
    assert "https://example.org/g/" in text
    assert f"{cat.base}data/library/" in text
