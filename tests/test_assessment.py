import json

import pytest
from rdflib import OWL, RDF, Graph, Namespace
from rdflib.collection import Collection

from ontology_catalog.checks import rdfs_entail, shacl_report
from conftest import ROOT

SH = Namespace("http://www.w3.org/ns/shacl#")
ASSESS = Namespace("https://bsommers.github.io/ontology-catalog/tier2/assessment#")
RULES = "https://bsommers.github.io/ontology-catalog/shapes/assessment#"
FIXTURES = sorted((ROOT / "examples/fixtures").glob("*.ttl"))
QUERIES = sorted((ROOT / "queries/assessment").glob("*.rq"))
EXPECTED = json.loads((ROOT / "queries/assessment/expected.json").read_text())
OLDEST = ("build-check", "code-scan")
EXAMPLES = OLDEST + ("access-review",)


def _declared_rules() -> set[str]:
    g = Graph().parse(ROOT / "shapes/assessment.shacl.ttl", format="turtle")
    rules = set(g.objects(None, SH.property))
    rules |= set(g.subjects(SH.sparql, None))
    return {str(r).removeprefix(RULES) for r in rules}


def _rule_of(path) -> str:
    first = path.read_text().splitlines()[0]
    assert first.startswith("# breaks: "), f"{path.name} does not name the rule it breaks"
    return first.removeprefix("# breaks: ").strip()


def test_every_rule_has_a_fixture():
    assert {_rule_of(p) for p in FIXTURES} == _declared_rules()


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
def test_fixture_breaks_its_rule_and_only_that(cat, merged, path):
    conforms, results, text = shacl_report(cat, Graph().parse(path, format="turtle"), merged)
    broken = {str(o).removeprefix(RULES) for o in results.objects(None, SH.sourceShape)}
    assert not conforms
    assert broken == {_rule_of(path)}, text


@pytest.fixture(scope="module")
def data(merged) -> Graph:
    g = Graph()
    for name in EXAMPLES:
        g.parse(ROOT / f"examples/tier4/{name}.ttl", format="turtle")
    return rdfs_entail(g, merged)


def test_every_competency_question_has_a_query():
    assert [p.stem for p in QUERIES] == sorted(EXPECTED)
    assert len(QUERIES) == 7


@pytest.mark.parametrize("path", QUERIES, ids=lambda p: p.stem)
def test_competency_question(data, path):
    rows = [[None if v is None else str(v) for v in row] for row in data.query(path.read_text())]
    assert rows == EXPECTED[path.stem]


def test_five_levels_are_ranked_least_serious_first(graphs):
    g = graphs["assessment"]
    levels = set(g.subjects(ASSESS.onScale, ASSESS.fiveLevelScale))
    ranks = {str(s).removeprefix(str(ASSESS)): int(g.value(s, ASSESS.levelRank)) for s in levels}
    assert ranks == {"informationalSeverity": 0, "lowSeverity": 1, "mediumSeverity": 2,
                     "highSeverity": 3, "criticalSeverity": 4}
    assert levels == set(g.subjects(RDF.type, ASSESS.SeverityLevel))


def test_rule_names_exactly_the_proof_levels(graphs):
    g = graphs["assessment"]
    shapes = Graph().parse(ROOT / "shapes/assessment.shacl.ttl", format="turtle")
    listed = set(Collection(shapes, shapes.value(Namespace(RULES).FindingProofLevel, SH["in"])))
    one_of = set(Collection(g, g.value(g.value(ASSESS.ProofLevel, OWL.equivalentClass), OWL.oneOf)))
    assert listed == one_of == set(g.subjects(RDF.type, ASSESS.ProofLevel))


@pytest.mark.parametrize("name", OLDEST)
def test_data_written_for_version_0_1_still_conforms(cat, merged, name):
    """These two files predate severity and proof level and are kept unchanged."""
    data = Graph().parse(ROOT / f"examples/tier4/{name}.ttl", format="turtle")
    assert not set(data.subjects(ASSESS.hasSeverity, None)) and not set(data.subjects(ASSESS.hasProofLevel, None))
    conforms, _, text = shacl_report(cat, data, merged)
    assert conforms, text


def test_module_is_small(cat, graphs):
    classes = [s for s in graphs["assessment"].subjects(RDF.type, OWL.Class)
               if str(s).startswith(cat.prefixes["assess"])]
    assert 8 <= len(classes) <= 15


LEVELS = """
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix assess: <https://bsommers.github.io/ontology-catalog/tier2/assessment#> .
@prefix ex: <https://example.org/t/> .
ex:scale a assess:SeverityScale ; rdfs:label "two steps" .
ex:low a assess:SeverityLevel ; rdfs:label "low" ; assess:onScale ex:scale ; assess:levelRank 0 .
ex:high a assess:SeverityLevel ; rdfs:label "high" ; assess:onScale ex:scale ; assess:levelRank %s .
"""


def test_a_rank_may_carry_the_datatype_the_property_declares(cat, merged):
    """Turtle's short form gives xsd:integer; the declared range is xsd:nonNegativeInteger. Both are right."""
    data = Graph().parse(data=LEVELS % '"1"^^xsd:nonNegativeInteger', format="turtle")
    conforms, _, report = shacl_report(cat, data, merged)
    assert conforms, report


@pytest.mark.parametrize("rank", ['"1"', "1.5", "-1"])
def test_a_rank_that_is_not_a_whole_number_from_zero_is_refused(cat, merged, rank):
    data = Graph().parse(data=LEVELS % rank, format="turtle")
    conforms, results, _ = shacl_report(cat, data, merged)
    assert not conforms
    assert {str(r) for r in results.objects(None, SH.sourceShape)} == {RULES + "LevelRank"}


# Version 0.3.0: when an assessment was made, and two more verdict values.

def test_rule_names_exactly_the_verdict_values(graphs):
    """The class and the rule each close the set, so they must close it the same way."""
    onto = graphs["assessment"]
    listed = onto.value(onto.value(ASSESS.VerdictValue, OWL.equivalentClass), OWL.oneOf)
    declared = set(Collection(onto, listed))
    shapes = Graph().parse(ROOT / "shapes/assessment.shacl.ttl", format="turtle")
    allowed = set(Collection(shapes, shapes.value(Namespace(RULES).VerdictValue, SH["in"])))
    assert declared == allowed == set(onto.subjects(RDF.type, ASSESS.VerdictValue))
    assert {ASSESS.partlyMet, ASSESS.notApplicable} <= declared and len(declared) == 6


@pytest.mark.parametrize("name", OLDEST + ("weakness-scans",))
def test_data_written_before_version_0_3_still_conforms(cat, merged, name):
    """Adding times and verdict values must not refuse data that has neither."""
    data = Graph().parse(ROOT / f"examples/tier4/{name}.ttl", format="turtle")
    assert not set(data.subjects(ASSESS.startedAt, None)) and not set(data.subjects(ASSESS.endedAt, None))
    assert not ({ASSESS.partlyMet, ASSESS.notApplicable} & set(data.objects(None, ASSESS.hasValue)))
    conforms, _, text = shacl_report(cat, data, merged)
    assert conforms, text


def test_example_shows_every_verdict_value_and_both_times(data, graphs):
    values = set(graphs["assessment"].subjects(RDF.type, ASSESS.VerdictValue))
    assert set(data.objects(None, ASSESS.hasValue)) == values
    assert set(data.subjects(ASSESS.startedAt, None)) and set(data.subjects(ASSESS.endedAt, None))
