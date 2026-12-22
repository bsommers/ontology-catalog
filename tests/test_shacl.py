from rdflib import RDF, Graph, Literal, URIRef
from rdflib import namespace

from ontology_catalog.checks import rdfs_entail, shacl_validate
from conftest import GACT, GAME, GPROD, ROOT

KNIGHTS = ROOT / "examples/tier4/knights.ttl"
EX = "https://example.org/test#"


def _knights() -> Graph:
    return Graph().parse(KNIGHTS, format="turtle")


def _faction(g):
    return next(g.subjects(RDF.type, GAME.Faction))


def test_knights_conforms(cat, merged):
    ok, text = shacl_validate(cat, _knights(), merged)
    assert ok, text


def test_faction_hostile_to_itself(cat, merged):
    g = _knights()
    f = _faction(g)
    g.add((f, GAME.hostileTo, f))
    ok, text = shacl_validate(cat, g, merged)
    assert not ok and "hostile to itself" in text


def test_can_perform_needs_an_action_type(cat, merged):
    """rdfs:range would type the faction an action type; the check must still fail."""
    g = _knights()
    ch = next(g.subjects(GAME.canPerform, None))
    g.add((ch, GAME.canPerform, _faction(g)))
    ok, text = shacl_validate(cat, g, merged)
    assert not ok and "must name an action type" in text


def test_ability_has_at_most_one_action_type(cat, merged):
    g = _knights()
    ab = next(g.subjects(GAME.abilityOfType, None))
    g.add((ab, GAME.abilityOfType, GACT["ai.face"]))
    ok, text = shacl_validate(cat, g, merged)
    assert not ok and "at most one action type" in text


def test_element_needs_a_label(cat, merged):
    g = _knights()
    g.add((URIRef(EX + "nameless"), RDF.type, GAME.Prop))
    ok, _ = shacl_validate(cat, g, merged)
    assert not ok


def test_unimplemented_action_only_warns(cat, merged):
    status = URIRef(cat.prefixes["ocat"] + "implementationStatus")
    planned = next((s for s, o in merged.subject_objects(status) if str(o) != "implemented"), None)
    assert planned is not None, "the action catalog has no unimplemented actions to test with"
    g = _knights()
    ch = next(g.subjects(GAME.canPerform, None))
    g.add((ch, GAME.canPerform, planned))
    ok, text = shacl_validate(cat, g, merged)
    assert ok and "no factory module fully implements" in text


def test_event_report_needs_timezone(cat, merged):
    g = Graph()
    r = URIRef(EX + "report")
    g.add((r, RDF.type, GPROD.ProductionEventReport))
    g.add((r, GPROD.reportedAt, Literal("2026-12-20T10:00:00", datatype=namespace.XSD.dateTime)))
    ok, _ = shacl_validate(cat, g, merged)
    assert not ok
    g.set((r, GPROD.reportedAt, Literal("2026-12-20T10:00:00Z", datatype=namespace.XSD.dateTime)))
    ok, text = shacl_validate(cat, g, merged)
    assert ok, text


def test_station_execution_needs_station_and_run(cat, merged):
    g = Graph()
    g.add((URIRef(EX + "exec"), RDF.type, GPROD.StationExecution))
    ok, _ = shacl_validate(cat, g, merged)
    assert not ok


def test_entailment_adds_superclasses_and_superproperties(merged):
    g = _knights()
    out = rdfs_entail(g, merged)
    boss_or_char = next(g.subjects(RDF.type, GAME.Character), None) or next(g.subjects(GAME.canPerform, None))
    assert (boss_or_char, RDF.type, GAME.GameElement) in out
    assert (boss_or_char, RDF.type, URIRef("http://purl.obolibrary.org/obo/BFO_0000001")) in out
