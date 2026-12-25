import json

import pytest
from rdflib import OWL, RDF, RDFS, Graph, Namespace

from ontology_catalog.checks import rdfs_entail, shacl_report
from conftest import ROOT

SH = Namespace("http://www.w3.org/ns/shacl#")
CW = Namespace("https://bsommers.github.io/ontology-catalog/tier3/code-weakness#")
ASSESS = Namespace("https://bsommers.github.io/ontology-catalog/tier2/assessment#")
RULES = "https://bsommers.github.io/ontology-catalog/shapes/code-weakness#"
SHAPES = ROOT / "shapes/code-weakness.shacl.ttl"
FIXTURES = sorted((ROOT / "examples/fixtures/code-weakness").glob("*.ttl"))
QUERIES = sorted((ROOT / "queries/code-weakness").glob("*.rq"))
EXPECTED = json.loads((ROOT / "queries/code-weakness/expected.json").read_text())
EXAMPLE = ROOT / "examples/tier4/weakness-scans.ttl"


def _declared_rules() -> set[str]:
    g = Graph().parse(SHAPES, format="turtle")
    rules = set(g.objects(None, SH.property))
    rules |= set(g.subjects(SH.sparql, None))
    return {str(r) for r in rules}


def _rule_of(path) -> str:
    first = path.read_text().splitlines()[0]
    assert first.startswith("# breaks: "), f"{path.name} does not name the rule it breaks"
    return RULES + first.removeprefix("# breaks: ").strip()


def test_every_rule_has_a_fixture():
    assert {_rule_of(p) for p in FIXTURES} == _declared_rules()
    assert len(FIXTURES) == len(_declared_rules())


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
def test_fixture_breaks_its_rule_and_only_that(cat, merged, path):
    """Checked against every shapes file of the catalog, so a fixture cannot break another module's rule."""
    conforms, results, text = shacl_report(cat, Graph().parse(path, format="turtle"), merged)
    assert not conforms
    assert {str(o) for o in results.objects(None, SH.sourceShape)} == {_rule_of(path)}, text


def test_example_conforms(cat, merged):
    conforms, _, text = shacl_report(cat, Graph().parse(EXAMPLE, format="turtle"), merged)
    assert conforms, text


@pytest.fixture(scope="module")
def data(merged) -> Graph:
    return rdfs_entail(Graph().parse(EXAMPLE, format="turtle"), merged)


def test_every_competency_question_has_a_query():
    assert [p.stem for p in QUERIES] == sorted(EXPECTED)
    assert len(QUERIES) == 5


@pytest.mark.parametrize("path", QUERIES, ids=lambda p: p.stem)
def test_competency_question(data, path):
    rows = [[None if v is None else str(v) for v in row] for row in data.query(path.read_text())]
    assert rows == EXPECTED[path.stem]


def test_example_shows_every_outcome_and_every_state(data):
    """The example is the pattern other data follows, so it has to show all the answers."""
    def column(name, i):
        return {row[i] for row in EXPECTED[name]}
    assert column("cq4-declared-and-missed", 3) == {"found", "missed", "flagged though safe", "clean, as labelled"}
    assert column("cq5-since-baseline", 1) == {"new", "still there", "gone"}
    assert column("cq1-scan-report", 6) == {"as reported", "mapped"}


def test_example_uses_every_class_and_property(graphs, data):
    g = graphs["code-weakness"]
    classes = {s for s in g.subjects(RDF.type, OWL.Class) if str(s).startswith(str(CW))}
    assert classes <= set(data.objects(None, RDF.type))
    properties = {s for t in (OWL.ObjectProperty, OWL.DatatypeProperty) for s in g.subjects(RDF.type, t)
                  if str(s).startswith(str(CW))}
    assert properties <= set(data.predicates())


def test_a_mapped_rating_names_the_rating_it_came_from(data):
    """A value on the five-level scale that a detector did not state is marked as mapped."""
    five = set(data.subjects(ASSESS.onScale, ASSESS.fiveLevelScale)) & set(data.objects(None, ASSESS.hasSeverity))
    assert five and all(data.value(r, ASSESS.derivedFrom) is not None for r in five)


def test_result_levels_are_ranked_least_serious_first(graphs):
    g = graphs["code-weakness"]
    ranks = {str(s).removeprefix(str(CW)): int(g.value(s, ASSESS.levelRank))
             for s in g.subjects(ASSESS.onScale, CW.resultLevelScale)}
    assert ranks == {"noneLevel": 0, "noteLevel": 1, "warningLevel": 2, "errorLevel": 3}


def test_findings_rules_and_scans_are_assessment_terms(graphs):
    """The module adds no finding, criterion or assessment of its own kind."""
    g = graphs["code-weakness"]
    assert (CW.WeaknessFinding, RDFS.subClassOf, ASSESS.Finding) in g
    assert (CW.DetectionRule, RDFS.subClassOf, ASSESS.Criterion) in g
    assert (CW.WeaknessScan, RDFS.subClassOf, ASSESS.Assessment) in g
    assert (CW.hasCodeFlow, RDFS.subPropertyOf, ASSESS.hasEvidence) in g


def test_module_is_small(cat, graphs):
    classes = [s for s in graphs["code-weakness"].subjects(RDF.type, OWL.Class)
               if str(s).startswith(cat.prefixes["cw"])]
    assert 10 <= len(classes) <= 20
