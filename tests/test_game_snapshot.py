"""The game snapshot, the terms it brought, and the pack terms the catalog leaves unmodelled."""
import json

import pytest
from rdflib import OWL, RDF, RDFS, Graph, Literal, URIRef
from rdflib.collection import Collection

from ontology_catalog import generate, sources
from ontology_catalog.catalog import Catalog
from ontology_catalog.checks import shacl_validate
from conftest import GACT, GAME, GPROD, ROOT

EX = "https://example.org/test#"
NEW_CLASSES = [GAME.StoryBeat, GAME.GameplayLoop, GPROD.DesignTask]
NEW_PROPERTIES = [GAME.features, GAME.nextBeat, GAME.leadsTo, GAME.usesAction, GAME.setIn,
                  GPROD.requiresForDelivery]


def test_inputs_come_from_the_two_source_repositories():
    repos = {repo for repo, _, _ in sources.INPUTS} | {sources.VOCAB_REPO}
    assert repos == {"game-factory", "game-factory-lines"}


def test_lock_names_the_repositories_and_no_local_path():
    text = (ROOT / sources.LOCK).read_text()
    entries = json.loads(text)["entries"]
    assert {e["repo"] for e in entries} == {"game-factory", "game-factory-lines"}
    assert all(e["commit"] and not e["modified"] and e["tracked"] for e in entries)
    assert not any(e["path"].startswith("/") or e["snapshot"].startswith("/") for e in entries)
    assert '"/' not in text


def test_new_terms_are_declared(merged):
    for c in NEW_CLASSES:
        assert (c, RDF.type, OWL.Class) in merged
    for p in NEW_PROPERTIES:
        assert (p, RDF.type, OWL.ObjectProperty) in merged


def _disjoint_groups(g):
    for axiom in g.subjects(RDF.type, OWL.AllDisjointClasses):
        yield set(Collection(g, g.value(axiom, OWL.members)))


def test_a_prop_can_be_a_hazard_and_both_stay_apart_from_the_rest(merged):
    """The gm pack's unstable platform is a walkable surface (a prop) and a hazard."""
    groups = list(_disjoint_groups(merged))
    assert not any({GAME.Prop, GAME.Hazard} <= m for m in groups)
    for kind in (GAME.Character, GAME.Item, GAME.Projectile, GAME.Faction, GAME.GamePlace):
        for other in (GAME.Prop, GAME.Hazard):
            assert any({kind, other} <= m for m in groups), (kind, other)
    for new in (GAME.StoryBeat, GAME.GameplayLoop):
        assert any({new, GAME.GameEntity, GAME.Ability} <= m for m in groups)


def test_pack_terms_not_modelled_are_reported_with_a_reason(cat):
    mapping = json.loads((ROOT / "mappings/game-factory-lines.json").read_text())
    report = (ROOT / "docs/reports/game-factory-alignment.md").read_text()
    assert mapping["notModelled"]
    for m in mapping["notModelled"]:
        assert f"| `{m['term']}` | {m['note']} |" in report


@pytest.mark.parametrize("entry, message", [
    ({"term": "gm:NoSuchThing", "note": "x"}, "not a term of the vocabulary packs"),
    ({"term": "gm:StoryBeat", "note": "x"}, "both mapped and not modelled"),
    ({"term": "gm:Biome", "note": ""}, "needs a reason"),
])
def test_bad_not_modelled_entry_is_rejected(catalog_copy, entry, message):
    path = catalog_copy / "mappings/game-factory-lines.json"
    data = json.loads(path.read_text())
    data["notModelled"] = [m for m in data["notModelled"] if m["term"] != entry["term"]] + [entry]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match=message):
        generate.outputs(Catalog(catalog_copy))


@pytest.mark.parametrize("subject_type, prop, message", [
    (GAME.StoryBeat, GAME.features, "must point to a character"),
    (GAME.StoryBeat, GAME.nextBeat, "must point to a story beat"),
    (GAME.StoryBeat, GAME.setIn, "must point to a game place"),
    (GAME.GamePlace, GAME.leadsTo, "must point to a game place"),
    (GAME.GameplayLoop, GAME.usesAction, "must name an action type"),
    (GAME.StoryBeat, GPROD.requiresForDelivery, "a game asset or a design task"),
])
def test_new_relations_are_checked(cat, merged, subject_type, prop, message):
    g = Graph()
    s, o = URIRef(EX + "s"), URIRef(EX + "o")
    for node, cls in ((s, subject_type), (o, GAME.Faction)):
        g.add((node, RDF.type, cls))
        g.add((node, RDFS.label, Literal("x")))
    g.add((s, prop, o))
    ok, text = shacl_validate(cat, g, merged)
    assert not ok and message in text


def test_loop_using_an_unimplemented_action_warns(cat, merged):
    status = URIRef(cat.prefixes["ocat"] + "implementationStatus")
    g = Graph()
    loop = URIRef(EX + "loop")
    g.add((loop, RDF.type, GAME.GameplayLoop))
    g.add((loop, RDFS.label, Literal("x")))
    g.add((loop, GAME.usesAction, GACT["ai.face"]))
    ont = Graph() + merged
    ont.set((GACT["ai.face"], status, Literal("gap")))
    ok, text = shacl_validate(cat, g, ont)
    assert ok and "no factory module fully implements" in text


@pytest.mark.parametrize("term, pack_term", [(GPROD.Approval, "gw:Approval"), (GPROD.GatewayJob, "gw:Job")])
def test_gateway_definitions_say_which_source_they_follow(cat, merged, term, pack_term):
    notes = [str(n) for n in merged.objects(term, URIRef("http://www.w3.org/2004/02/skos/core#scopeNote"))]
    assert len(notes) == 1
    assert pack_term in notes[0] and "game-factory-gateway" in notes[0]
