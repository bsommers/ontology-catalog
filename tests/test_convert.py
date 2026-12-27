import copy
import hashlib
import json
import re

import pytest
from rdflib import RDF, RDFS, Graph, Literal, URIRef

from ontology_catalog import generate
from ontology_catalog.catalog import Catalog
from ontology_catalog.checks import shacl_validate
from ontology_catalog.cli import main
from ontology_catalog.convert import convert_file, convert_game_ontology
from conftest import GACT, GAME, GPROD, ROOT

BASE = "https://example.org/g/"


def _doc(game="demo", entities=()):
    return {"version": 1, "extends": "game-factory/ontology@1", "game": game, "entities": list(entities)}


def _entity(eid, **relations):
    out = {"id": eid, "kind": eid.split(".")[0], "name": eid}
    if relations:
        out["relations"] = relations
    return out


PLANNED = [
    _entity("action.support.rest"),
    _entity("character.pilot", can=["action.support.rest"], requires=["task.rig"]),
    _entity("beat.tide", features=["character.pilot"], locatedIn=["place.pier"], nextBeat=["beat.tide"],
            requires=["asset.bell"], shownBy=["asset.bell"], dataAt=["b.json"]),
    _entity("loop.signal", usesAction=["action.support.rest"], locatedIn=["place.pier"], requires=["task.rig"]),
    _entity("place.pier", leadsTo=["place.tower"], requires=["asset.bell"]),
    _entity("place.tower"),
    _entity("asset.bell", dataAt=["bell.wav"]),
    _entity("task.rig", requires=["task.check"], dataAt=["pilot.glb"]),
    _entity("task.check"),
]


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
    (lambda d: d.update(game=""), "game"),
    (lambda d: d.update(version=2), "version"),
    (lambda d: d.pop("version"), "version"),
    (lambda d: d.update(version=True), "version"),
    (lambda d: d.update(genres=["x"]), "unknown property"),
    (lambda d: d["entities"].append({"id": "item.bad", "kind": "item"}), "name"),
    (lambda d: d["entities"].append({"id": "item.bad", "kind": "item", "name": "x", "color": "red"}), "unknown property"),
    (lambda d: d["entities"].append({"id": "item.bad", "kind": "item", "name": "x", "tags": "a"}), "tags"),
    (lambda d: d["entities"].append({"id": "item.bad", "kind": "item", "name": "x", "relations": {"dataAt": [1]}}), "relations"),
    (lambda d: d["entities"].append({"id": "item.bad", "kind": "item", "name": "x", "relations": {"dataAt": [""]}}), "empty path"),
    (lambda d: d["entities"].append({"id": "item.bad", "kind": "item", "name": "x", "relations": {"shownBy": ["asset:"]}}), "does not exist"),
    (lambda d: d["entities"].append({"id": "item.bad", "kind": "item", "name": "x", "relations": {"flies": []}}), "unknown relation"),
    (lambda d: d["entities"].append({"id": ["x"], "kind": {}, "name": "x"}), "id"),
    (lambda d: d["entities"].append("x"), "object"),
    (lambda d: d.update(entities={}), "entities"),
    (lambda d: d.update(extends="other@2"), "extends"),
    (lambda d: d["entities"].append({"id": "spell.fire", "kind": "spell", "name": "x"}), "unknown kind"),
    (lambda d: d["entities"].append({"id": "item.Bad_ID", "kind": "item", "name": "x"}), "id must be"),
    (lambda d: d["entities"].append(dict(d["entities"][0])), "duplicate id"),
    (lambda d: d["entities"].append({"id": "action.defense.teleport", "kind": "action", "name": "x"}), "not a catalog action"),
    (lambda d: d["entities"].append({"id": "item.bad", "kind": "item", "name": "x", "relations": {"can": []}}), "not allowed"),
    (lambda d: d["entities"].append({"id": "item.bad", "kind": "item", "name": "x",
                                     "relations": {"locatedIn": ["place.nowhere"]}}), "does not exist"),
    (lambda d: d["entities"].append({"id": "item.bad", "kind": "item", "name": "x",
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


def test_beats_loops_tasks_and_their_relations(cat, merged):
    text, errors = convert_game_ontology(cat, _doc(entities=PLANNED), source="x", base=BASE)
    assert errors == []
    g = Graph().parse(data=text, format="turtle")
    n = lambda local: URIRef(BASE + local)
    assert (n("beat.tide"), RDF.type, GAME.StoryBeat) in g
    assert (n("loop.signal"), RDF.type, GAME.GameplayLoop) in g
    assert (n("task.rig"), RDF.type, GPROD.DesignTask) in g
    assert (n("beat.tide"), GAME.features, n("character.pilot")) in g
    assert (n("beat.tide"), GAME.nextBeat, n("beat.tide")) in g
    assert (n("beat.tide"), GAME.setIn, n("place.pier")) in g
    assert (n("loop.signal"), GAME.setIn, n("place.pier")) in g
    assert not list(g.subjects(GAME.locatedIn, None))
    assert (n("loop.signal"), GAME.usesAction, GACT["support.rest"]) in g
    assert (n("place.pier"), GAME.leadsTo, n("place.tower")) in g
    assert (n("task.rig"), GPROD.requiresForDelivery, n("task.check")) in g
    elements = set(g.objects(URIRef(BASE), GAME.hasElement))
    assert n("beat.tide") in elements and n("task.rig") not in elements and n("asset.bell") not in elements
    assert not list(g.objects(n("task.rig"), GAME.dataPath))
    ok, report = shacl_validate(cat, g, merged)
    assert ok, report


@pytest.mark.parametrize("name, slug", [
    ("Reed Sound", "reed-sound"), ("Ch\u00e2teau: II!", "chateau-ii"), ("\u6e38\u620f", "game"),
    ("../x\ny> .", "x-y"),
])
def test_a_name_that_is_not_a_slug_is_kept_as_the_label(cat, name, slug):
    text, errors = convert_game_ontology(cat, _doc(name), source="x")
    assert errors == []
    slug = f"{slug}_{hashlib.sha256(name.encode()).hexdigest()[:8]}"
    game = URIRef(f"{cat.base}data/{slug}/")
    g = Graph().parse(data=text, format="turtle")
    assert (game, RDFS.label, Literal(name)) in g


def _identifier(cat, name):
    """The identifier segment of the game's IRI, and nothing after it."""
    text, errors = convert_game_ontology(cat, _doc(name), source="x")
    assert errors == []
    game = next(Graph().parse(data=text, format="turtle").subjects(RDF.type, GAME.GameDesign))
    return str(game).removeprefix(f"{cat.base}data/").removesuffix("/")


def test_two_names_with_one_folded_form_get_two_identifiers(cat):
    assert _identifier(cat, "Reed Sound") != _identifier(cat, "reed sound")


def test_a_derived_identifier_is_never_a_slug_name(cat):
    derived = _identifier(cat, "Reed Sound")
    look_alike = "reed-sound-" + hashlib.sha256(b"Reed Sound").hexdigest()[:8]
    assert _identifier(cat, look_alike) == look_alike
    assert derived != look_alike
    assert not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", derived)


SURROGATE = "\ud800"


@pytest.mark.parametrize("doc, where", [
    (_doc(entities=[_entity("item.a", shownBy=["asset:" + SURROGATE])]), "entities[0].relations.shownBy[0]"),
    (_doc(SURROGATE), "game"),
    ({**_doc(), SURROGATE: 1}, "key"),
    (_doc(entities=[{**_entity("item.a"), "relations": {SURROGATE: []}}]), "entities[0].relations"),
    (_doc(entities=[{**_entity("item.a"), "tags": [[{"deep": SURROGATE}]]}]), "entities[0].tags[0][0].deep"),
])
def test_text_that_cannot_be_utf8_is_an_error_that_says_where(cat, tmp_path, capsys, doc, where):
    text, errors = _convert(cat, doc)
    assert text == "" and any(where in e and "UTF-8" in e for e in errors), errors
    "".join(errors).encode("utf-8")
    path = tmp_path / "x.ontology.json"
    path.write_text(json.dumps(doc))
    assert main(["convert-game", str(path)]) == 1
    out = capsys.readouterr()
    assert out.out == "" and where in out.err and "codec" not in out.err


def _nested(depth):
    value = []
    for _ in range(depth):
        value = [value]
    return value


@pytest.mark.parametrize("change", [
    {"version": 10 ** 5000}, {"version": _nested(100_000)}, {"extends": _nested(100_000)},
    {"extends": 10 ** 5000}, {"game": ["x"]}, {1: 2},
    {"entities": [{"id": "item.a", "kind": 10 ** 5000, "name": "x"}]},
    {"entities": [{"id": "item.a", "kind": _nested(100_000), "name": "x"}]},
    {"entities": [{"id": "item.a", "kind": "item", "name": "x", "relations": {1: ["x"]}}]},
    {"entities": [{"id": "item.a", "kind": "item", "name": "x", 2: 3}]},
])
def test_no_value_of_the_wrong_type_or_shape_raises(cat, change):
    text, errors = _convert(cat, {**_doc(), **change})
    assert text == "" and errors


def test_a_base_that_is_not_a_text_is_an_error(cat):
    text, errors = convert_game_ontology(cat, _doc(), source="x", base=3)
    assert text == "" and "base" in errors[0]


@pytest.mark.parametrize("end", ["\n", "\r", "\u2028", "\u2029"])
def test_a_library_asset_needs_a_character_that_is_not_a_line_break(cat, end):
    text, errors = _convert(cat, _doc(entities=[_entity("item.a", shownBy=["asset:" + end])]))
    assert text == "" and "does not exist" in errors[0]


@pytest.mark.parametrize("found", ["game-factory/ontology-vocabulary@1", "v" * 500, ["x"] * 500, None, 2])
def test_another_kind_of_file_gets_one_message(cat, found):
    pack = {"extends": found, "prefix": "gm", "classes": [], "schemes": []}
    text, errors = convert_game_ontology(cat, pack, source="x")
    assert text == "" and len(errors) == 1 and "not a game ontology" in errors[0], errors
    assert len(errors[0]) < 200
    if isinstance(found, str):
        assert found[:80] in errors[0] and found[:81] + "v" not in errors[0]


def test_what_is_left_out_is_counted(cat):
    pilot = _entity("character.pilot", memberOf=["faction.a", "faction.a"])
    pilot["tags"] = ["enemy", "boss", "tall"]
    beat = _entity("beat.tide", dataAt=["p", "p"])
    beat["tags"] = ["act-1"]
    text, errors = convert_game_ontology(cat, _doc(entities=[pilot, beat, _entity("faction.a")]), source="x")
    assert errors == []
    assert "#   3 x tags" in text and "#   2 x repeated relation targets" in text


def test_library_ids_are_escaped_in_the_iri(cat):
    doc = _doc(entities=[_entity("item.a", shownBy=["asset:a b>c"])])
    text, errors = convert_game_ontology(cat, doc, source="x")
    assert errors == []
    assert "data/library/a%20b%3Ec>" in text
    Graph().parse(data=text, format="turtle")


def test_output_does_not_depend_on_the_order_of_the_entities(cat):
    assert (convert_game_ontology(cat, _doc(entities=PLANNED), source="x")
            == convert_game_ontology(cat, _doc(entities=PLANNED[::-1]), source="x"))


@pytest.mark.parametrize("doc", [None, [], "x", 3, {}])
def test_anything_else_is_an_error_not_an_exception(cat, doc):
    text, errors = convert_game_ontology(cat, doc, source="x")
    assert text == "" and errors


def test_a_design_plan_is_not_a_game_ontology(cat):
    plan = {"version": 1, "game": "Beacon Run", "genres": [], "entities": [], "tasks": [], "targets": []}
    text, errors = convert_game_ontology(cat, plan, source="x")
    assert text == "" and len(errors) == 1 and "not a game ontology" in errors[0]


@pytest.mark.parametrize("base", ["not an iri", "https://example.org/a b/", "https://example.org/>"])
def test_bad_base_is_an_error(cat, base):
    text, errors = convert_game_ontology(cat, _doc(), source="x", base=base)
    assert text == "" and "base" in errors[0]


def test_unwritable_text_is_an_error(cat):
    text, errors = convert_game_ontology(cat, _doc("a\ud800"), source="x")
    assert text == "" and errors


@pytest.mark.parametrize("content, message", [
    (b"{", "not JSON"), (b"\xff\xfe\x00", "not UTF-8"), (b'{"game": 1, "game": 2}', "twice"),
])
def test_unreadable_file_is_an_error(cat, tmp_path, content, message):
    path = tmp_path / "x.ontology.json"
    path.write_bytes(content)
    text, errors = convert_file(cat, path)
    assert text == "" and message in errors[0]


def test_report_names_every_kind_and_relation(cat):
    report = (ROOT / "docs/reports/game-factory-alignment.md").read_text()
    kinds = json.loads((ROOT / "sources/game-factory/action-catalog/kinds.json").read_text())
    for row in kinds["kinds"] + kinds["relations"]:
        assert f"| `{row['id']}` |" in report


def test_a_kind_the_converter_does_not_know_stops_generation(catalog_copy):
    path = catalog_copy / "sources/game-factory/action-catalog/kinds.json"
    kinds = json.loads(path.read_text())
    kinds["kinds"].append({"id": "vehicle", "summary": "x", "relations": []})
    path.write_text(json.dumps(kinds))
    with pytest.raises(ValueError, match="vehicle"):
        generate.outputs(Catalog(catalog_copy))
