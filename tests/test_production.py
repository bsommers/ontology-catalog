"""The general digital-production module and the music-production module that uses it."""
import json
import re

import pytest
from rdflib import OWL, RDF, RDFS, Graph, Namespace

from ontology_catalog.checks import rdfs_entail, shacl_report
from conftest import GPROD, ROOT

SH = Namespace("http://www.w3.org/ns/shacl#")
DPROD = Namespace("https://bsommers.github.io/ontology-catalog/tier2/digital-production#")
MPROD = Namespace("https://bsommers.github.io/ontology-catalog/tier3/music-production#")
SPACES = {"digital-production": DPROD, "music-production": MPROD}
WARNINGS = {"digital-production": {"UncheckedMaker"}, "music-production": {"AskedAndNotHeard"}}
EXAMPLE = ROOT / "examples/tier4/album-forge.ttl"
FIXTURES = [(m, p) for m in SPACES for p in sorted((ROOT / "examples/fixtures" / m).glob("*.ttl"))]
QUERIES = [(m, p) for m in SPACES for p in sorted((ROOT / "queries" / m).glob("*.rq"))]


def _rules(module) -> str:
    return f"https://bsommers.github.io/ontology-catalog/shapes/{module}#"


def _rule_of(module, path) -> str:
    first = path.read_text().splitlines()[0]
    assert first.startswith("# breaks: "), f"{path.name} does not name the rule it breaks"
    return _rules(module) + first.removeprefix("# breaks: ").strip()


def _broken(results) -> set[str]:
    return {str(o) for o in results.objects(None, SH.sourceShape)}


@pytest.mark.parametrize("module", SPACES)
def test_every_rule_has_a_fixture(module):
    g = Graph().parse(ROOT / f"shapes/{module}.shacl.ttl", format="turtle")
    declared = {str(r) for r in set(g.objects(None, SH.property)) | set(g.subjects(SH.sparql, None))}
    assert sorted(_rule_of(m, p) for m, p in FIXTURES if m == module) == sorted(declared)
    assert {str(s) for s in g.subjects(SH.severity, SH.Warning)} == {_rules(module) + w for w in WARNINGS[module]}


@pytest.mark.parametrize("module,path", FIXTURES, ids=lambda v: getattr(v, "stem", v))
def test_fixture_breaks_its_rule_and_only_that(cat, merged, module, path):
    conforms, results, text = shacl_report(cat, Graph().parse(path, format="turtle"), merged)
    rule = _rule_of(module, path)
    assert conforms == (rule.split("#")[1] in WARNINGS[module]), text
    assert _broken(results) == {rule}, text


def test_example_conforms_and_shows_only_the_warnings_it_means_to(cat, merged):
    conforms, results, text = shacl_report(cat, Graph().parse(EXAMPLE, format="turtle"), merged)
    assert conforms, text
    assert _broken(results) == {_rules("digital-production") + "UncheckedMaker",
                                _rules("music-production") + "AskedAndNotHeard"}, text


@pytest.fixture(scope="module")
def data(merged) -> Graph:
    return rdfs_entail(Graph().parse(EXAMPLE, format="turtle"), merged)


@pytest.mark.parametrize("module,path", QUERIES, ids=lambda v: getattr(v, "stem", v))
def test_competency_question(data, module, path):
    expected = json.loads((ROOT / "queries" / module / "expected.json").read_text())
    rows = [[None if v is None else str(v) for v in row] for row in data.query(path.read_text())]
    assert rows == expected[path.stem]


@pytest.mark.parametrize("module", SPACES)
def test_every_query_has_an_expected_answer(module):
    expected = json.loads((ROOT / "queries" / module / "expected.json").read_text())
    assert [p.stem for m, p in QUERIES if m == module] == sorted(expected)


@pytest.mark.parametrize("module", SPACES)
def test_example_uses_every_class_and_property(graphs, data, module):
    g = graphs[module]

    def declared(*types):
        return {s for t in types for s in g.subjects(RDF.type, t) if str(s).startswith(str(SPACES[module]))}

    # The kinds of duty are individuals of the module itself, so the example names none of them.
    assert declared(OWL.Class) <= set(data.objects(None, RDF.type)) | set(g.objects(None, RDF.type))
    assert declared(OWL.ObjectProperty, OWL.DatatypeProperty) <= set(data.predicates())


def test_music_personas_cover_the_duties_a_forge_needs(graphs):
    g = graphs["music-production"]
    held = {g.value(p, DPROD.hasArchetype) for p in g.subjects(RDF.type, DPROD.PersonaSpecification)}
    # Nobody yet mines the records of a music forge, so analyst is the one duty without a persona.
    assert set(graphs["digital-production"].subjects(RDF.type, DPROD.PersonaArchetype)) - held == {DPROD.analyst}


@pytest.mark.parametrize("game,general", [
    ("GameFactory", "Factory"), ("ProductionLine", "ProductionLine"), ("Station", "Station"),
    ("ProductionTool", "ProductionTool"), ("PersonaRole", "PersonaRole"), ("ProductionRun", "ProductionRun"),
    ("StationExecution", "StationExecution")])
def test_game_production_specialises_the_general_module(graphs, game, general):
    assert (GPROD[game], RDFS.subClassOf, DPROD[general]) in graphs["game-production"]


def test_a_factory_in_the_shared_format_is_not_a_game(merged):
    flx = Namespace("https://bsommers.github.io/game-factory-lines/vocab/flx#")
    ex = Namespace("https://example.org/forge/")
    types = {}
    for node, kind in ((ex.f, flx.Factory), (ex.l, flx.Line), (ex.s, flx.Station), (ex.r, flx.Run)):
        seen, todo = set(), [kind]
        while todo:
            c = todo.pop()
            if c not in seen:
                seen.add(c)
                todo += [*merged.objects(c, RDFS.subClassOf), *merged.objects(c, OWL.equivalentClass)]
        types[node] = seen
    for prop in (flx.hasLine, flx.hasStation, flx.boundTo):
        assert not {str(o) for o in merged.objects(prop, OWL.equivalentProperty)} & {str(GPROD[n]) for n in (
            "hasLine", "hasStation", "boundTo")}
    assert DPROD.Factory in types[ex.f] and DPROD.Station in types[ex.s]
    assert not any(str(c).startswith(str(GPROD)) for seen in types.values() for c in seen)


def test_the_general_module_names_no_domain():
    text = (ROOT / "ontologies/tier2/digital-production.ttl").read_text()
    body = "\n".join(line for line in text.splitlines() if "skos:scopeNote" not in line)
    assert not re.search(r"\b(game|music|album|song|track)\b", body, re.I)


def test_committed_data_is_invented():
    prefixes = ("https://bsommers.github.io/", "http://www.w3.org/", "https://example.org/")
    for path in [EXAMPLE, *(p for _, p in FIXTURES)]:
        for address in re.findall(r"https?://[^\s<>\"]+", path.read_text()):
            assert address.startswith(prefixes), address
