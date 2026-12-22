from rdflib import OWL, RDF, RDFS, Graph, Literal, URIRef
from rdflib.namespace import SKOS

from ontology_catalog import checks
from conftest import GAME, GPROD


def _copy(graphs):
    return {k: (Graph() + v) for k, v in graphs.items()}


def test_catalog_passes_every_check(cat):
    assert [str(f) for f in checks.run_all(cat)] == []


def test_headers_flag_wrong_tier(cat, graphs):
    gs = _copy(graphs)
    iri = URIRef(cat.modules["game-core"].iri)
    gs["game-core"].set((iri, URIRef(cat.prefixes["ocat"] + "tier"), Literal("2")))
    assert any(f.check == "header" and "ocat:tier" in f.message for f in checks.check_headers(cat, gs))


def test_tiers_flag_tier2_using_tier3(cat, graphs):
    gs = _copy(graphs)
    sd = cat.prefixes["sd"]
    gs["software-development"].add((URIRef(sd + "Software"), RDFS.seeAlso, GAME.VideoGame))
    found = checks.check_tiers(cat, gs)
    assert any("does not import" in f.message or "tier 2 uses tier 3" in f.message for f in found)


def test_declared_flags_typo(cat, graphs):
    gs = _copy(graphs)
    gs["game-production"].add((GPROD.Station, RDFS.subClassOf, URIRef(cat.prefixes["cco"] + "ont99999999")))
    found = checks.check_declared(cat, gs)
    assert any("ont99999999" in f.message for f in found)


def test_documented_flags_missing_definition(cat, graphs):
    gs = _copy(graphs)
    gs["game-core"].add((GAME.Undocumented, RDF.type, OWL.Class))
    gs["game-core"].add((GAME.Undocumented, RDFS.label, Literal("undocumented", lang="en")))
    found = checks.check_documented(cat, gs)
    assert any(str(GAME.Undocumented) in f.message and "definitions" in f.message for f in found)


def test_grounded_flags_floating_class(cat, merged):
    g = Graph() + merged
    g.add((GAME.Floating, RDF.type, OWL.Class))
    g.add((GAME.Floating, SKOS.definition, Literal("x", lang="en")))
    assert any(str(GAME.Floating) in f.message for f in checks.check_grounded(cat, g))


def test_generated_outputs_are_current(cat):
    assert checks.check_generated(cat) == []
