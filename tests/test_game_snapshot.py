"""The game snapshot, the terms it brought, and the pack terms the catalog leaves unmodelled."""
import json

import pytest
from rdflib import OWL, RDF, RDFS, Graph, Literal, Namespace, URIRef
from rdflib.collection import Collection

from ontology_catalog import generate, sources
from ontology_catalog.catalog import Catalog
from ontology_catalog.checks import shacl_validate
from conftest import GACT, GAME, GPROD, ROOT

EX = "https://example.org/test#"
GASSET = Namespace("https://bsommers.github.io/ontology-catalog/tier3/game-asset#")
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


SKOS_DEFINITION = URIRef("http://www.w3.org/2004/02/skos/core#definition")
SKOS_SCOPE = URIRef("http://www.w3.org/2004/02/skos/core#scopeNote")


@pytest.mark.parametrize("module, version", [
    ("game-core", "0.2.0"), ("game-production", "0.2.0"), ("game-action", "0.2.0"),
    ("game-factory-lines", "0.2.0"), ("bridge-game-factory-lines", "0.2.0"),
    ("game-asset", "0.1.0"), ("bridge-action-catalog", "0.1.0"),
])
def test_modules_that_gained_terms_raised_their_version(cat, graphs, module, version):
    mod = cat.modules[module]
    assert str(graphs[module].value(URIRef(mod.iri), OWL.versionInfo)) == version


def _node(g, name, cls):
    n = URIRef(EX + name)
    g.add((n, RDF.type, cls))
    g.add((n, RDFS.label, Literal("x")))
    return n


@pytest.mark.parametrize("prop, object_type, message", [
    (GAME.setIn, GAME.GamePlace, "game:setIn is for a story beat or a gameplay loop"),
    (GAME.nextBeat, GAME.StoryBeat, "game:nextBeat is for a story beat"),
    (GAME.features, GAME.Character, "game:features is for a story beat"),
    (GAME.usesAction, None, "game:usesAction is for a gameplay loop"),
    (GAME.leadsTo, GAME.GamePlace, "game:leadsTo is for a game place"),
])
def test_a_wrong_subject_is_refused(cat, merged, prop, object_type, message):
    g = Graph()
    s = _node(g, "s", GAME.Character)
    g.add((s, prop, GACT["ai.face"] if object_type is None else _node(g, "o", object_type)))
    ok, text = shacl_validate(cat, g, merged)
    assert not ok and message in text


def _requires(cat, merged, subject_type, object_type):
    g = Graph()
    g.add((_node(g, "s", subject_type), GPROD.requiresForDelivery, _node(g, "o", object_type)))
    return shacl_validate(cat, g, merged)


@pytest.mark.parametrize("subject_type", [
    GAME.StoryBeat, GAME.Character, GAME.PlayerCharacter, GAME.GamePlace, GAME.Level, GAME.GameplayLoop,
    GPROD.DesignTask,
])
def test_what_can_require_something_for_delivery(cat, merged, subject_type):
    ok, text = _requires(cat, merged, subject_type, GPROD.DesignTask)
    assert ok, text


@pytest.mark.parametrize("subject_type", [GAME.Faction, GAME.Item, GAME.Move])
def test_what_cannot_require_something_for_delivery(cat, merged, subject_type):
    ok, text = _requires(cat, merged, subject_type, GPROD.DesignTask)
    assert not ok and "gprod:requiresForDelivery is for" in text


@pytest.mark.parametrize("object_type, conforms", [
    (GPROD.DesignTask, True), (GASSET.GameAsset, True),
    (GAME.Faction, False), (GAME.Character, False),
])
def test_what_can_be_required_for_delivery(cat, merged, object_type, conforms):
    ok, text = _requires(cat, merged, GAME.StoryBeat, object_type)
    assert ok is conforms, text
    assert conforms or "must point to a game asset or a design task" in text


@pytest.mark.parametrize("prop, side, members", [
    (GAME.setIn, RDFS.domain, {GAME.StoryBeat, GAME.GameplayLoop}),
    (GPROD.requiresForDelivery, RDFS.domain,
     {GAME.StoryBeat, GAME.Character, GAME.GamePlace, GAME.GameplayLoop, GPROD.DesignTask}),
    (GPROD.requiresForDelivery, RDFS.range,
     {GASSET.GameAsset, GPROD.DesignTask}),
])
def test_an_end_of_several_classes_is_a_named_union(merged, prop, side, members):
    union = merged.value(prop, side)
    assert isinstance(union, URIRef)
    listed = merged.value(merged.value(union, OWL.equivalentClass), OWL.unionOf)
    assert set(Collection(merged, listed)) == members


def test_a_design_task_claims_no_station(merged):
    assert "station" not in str(merged.value(GPROD.DesignTask, SKOS_DEFINITION))
    note = str(merged.value(GPROD.DesignTask, SKOS_SCOPE))
    for words in ("design plan", "done", "art or audio"):
        assert words in note


def test_the_gateway_job_note_speaks_of_dispatched_calls(merged):
    assert "one job for each capability call it dispatches" in str(merged.value(GPROD.GatewayJob, SKOS_SCOPE))


def test_why_an_entrance_is_a_prop_is_written_down():
    text = (ROOT / "docs/modeling-decisions.md").read_text()
    for term in ("gm:Entrance", "gm:Exit", "gm:WalkableSurface"):
        assert term in text


REPORT = ROOT / "docs/reports/game-factory-alignment.md"


def test_the_report_names_the_descriptions_written_from_a_template():
    section = REPORT.read_text().split("## Source descriptions written from a template")[1].split("\n## ")[0]
    listed = {line.split("`")[1] for line in section.splitlines() if line.startswith("| `")}
    assert listed == {"gm:nextBeat", "gm:featuresCharacter", "gm:occursInLevel", "gm:usesAction",
                      "gf:tracksStation", "gf:hasLaunchProfile"}


def test_the_report_names_every_scheme_that_is_not_mapped(cat):
    report = REPORT.read_text()
    mapping = json.loads((ROOT / "mappings/game-factory-lines.json").read_text())
    mapped = {r["scheme"] for r in mapping["schemeMembersTyped"] + mapping["schemeUsage"]} | {"gm:ActionType"}
    unmapped = 0
    for pack in generate.read_inputs(cat).packs:
        for s in pack.get("schemes", []):
            name = f"{pack['prefix']}:{s['id']}"
            row = f"| `{name}` | {len(s['concepts'])} | "
            assert (row in report) == (name not in mapped), name
            unmapped += name not in mapped
    assert unmapped > 3
    for m in mapping["schemesNotModelled"]:
        assert f"| {m['note']} |" in report


@pytest.mark.parametrize("entry, message", [
    ({"scheme": "gm:NoSuchScheme", "note": "x"}, "not a scheme of the vocabulary packs"),
    ({"scheme": "gm:Genre", "note": "x"}, "both mapped and not modelled"),
    ({"scheme": "gm:HazardType", "note": ""}, "needs a reason"),
])
def test_bad_scheme_entry_is_rejected(catalog_copy, entry, message):
    path = catalog_copy / "mappings/game-factory-lines.json"
    data = json.loads(path.read_text())
    data["schemesNotModelled"] = [entry]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match=message):
        generate.outputs(Catalog(catalog_copy))


EXAMPLES = {
    "isometric-builder": "sources/game-factory/action-catalog/examples/isometric-builder.ontology.json",
    "lantern-ferry": "examples/game/lantern-ferry.ontology.json",
}


@pytest.mark.parametrize("name, source", EXAMPLES.items())
def test_the_other_game_examples_are_generated_and_conform(cat, merged, name, source):
    rel = f"examples/tier4/{name}.ttl"
    text = (ROOT / rel).read_text()
    assert generate.outputs(cat)[rel] == text and source in text
    assert ("Invented for this catalog" in text) == (name == "lantern-ferry")
    ok, report = shacl_validate(cat, Graph().parse(data=text, format="turtle"), merged)
    assert ok, report


def test_the_invented_game_is_small():
    assert len((ROOT / EXAMPLES["lantern-ferry"]).read_text().splitlines()) < 40


@pytest.mark.parametrize("prop", NEW_PROPERTIES)
def test_each_new_shape_has_a_focus_node_in_the_examples(prop):
    shapes = Graph().parse(ROOT / "shapes/game.shacl.ttl")
    assert (None, URIRef("http://www.w3.org/ns/shacl#targetSubjectsOf"), prop) in shapes
    data = Graph()
    for path in (ROOT / "examples/tier4").glob("*.ttl"):
        data.parse(path, format="turtle")
    assert list(data.subjects(prop, None))
