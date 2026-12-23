import json

import pytest
from rdflib import OWL, RDF, Graph, Namespace

from ontology_catalog.checks import rdfs_entail, shacl_report
from conftest import ROOT

SH = Namespace("http://www.w3.org/ns/shacl#")
RULES = "https://bsommers.github.io/ontology-catalog/shapes/assessment#"
FIXTURES = sorted((ROOT / "examples/fixtures").glob("*.ttl"))
QUERIES = sorted((ROOT / "queries/assessment").glob("*.rq"))
EXPECTED = json.loads((ROOT / "queries/assessment/expected.json").read_text())
EXAMPLES = ("build-check", "code-scan")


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
    assert len(QUERIES) == 5


@pytest.mark.parametrize("path", QUERIES, ids=lambda p: p.stem)
def test_competency_question(data, path):
    rows = [[None if v is None else str(v) for v in row] for row in data.query(path.read_text())]
    assert rows == EXPECTED[path.stem]


def test_module_is_small(cat, graphs):
    classes = [s for s in graphs["assessment"].subjects(RDF.type, OWL.Class)
               if str(s).startswith(cat.prefixes["assess"])]
    assert 8 <= len(classes) <= 15
