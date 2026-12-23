import json

import pytest
from rdflib import OWL, RDF, RDFS, Graph, Namespace
from rdflib.collection import Collection

from ontology_catalog.checks import rdfs_entail, shacl_report
from conftest import ROOT

SH = Namespace("http://www.w3.org/ns/shacl#")
RECO = Namespace("https://bsommers.github.io/ontology-catalog/tier3/repo-ecosystem#")
RULES = "https://bsommers.github.io/ontology-catalog/shapes/repo#"
SHAPES = ROOT / "shapes/repo.shacl.ttl"
FIXTURES = sorted((ROOT / "examples/fixtures/repo").glob("*.ttl"))
QUERIES = sorted((ROOT / "queries/repo").glob("*.rq"))
EXPECTED = json.loads((ROOT / "queries/repo/expected.json").read_text())
EXAMPLE = ROOT / "examples/tier4/repo-fleet.ttl"


def _shapes() -> Graph:
    return Graph().parse(SHAPES, format="turtle")


def _declared_rules() -> set[str]:
    g = _shapes()
    rules = set(g.objects(None, SH.property))
    rules |= set(g.subjects(SH.sparql, None))
    return {str(r) for r in rules}


def _rule_of(path) -> str:
    first = path.read_text().splitlines()[0]
    assert first.startswith("# breaks: "), f"{path.name} does not name the rule it breaks"
    return RULES + first.removeprefix("# breaks: ").strip()


def _listed(rule: str) -> set:
    g = _shapes()
    return set(Collection(g, g.value(Namespace(RULES)[rule], SH["in"])))


def _below(g: Graph, top) -> set:
    """Every property under `top`, at any depth."""
    found, todo = set(), [top]
    while todo:
        for sub in g.subjects(RDFS.subPropertyOf, todo.pop()):
            if sub not in found:
                found.add(sub)
                todo.append(sub)
    return found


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
    assert len(QUERIES) == 6


@pytest.mark.parametrize("path", QUERIES, ids=lambda p: p.stem)
def test_competency_question(data, path):
    rows = [[None if v is None else str(v) for v in row] for row in data.query(path.read_text())]
    assert rows == EXPECTED[path.stem]


def test_example_uses_every_relation_and_level(data):
    """The example is the pattern other data follows, so it has to show all of it."""
    assert set(data.objects(None, RECO.supportsRelation)) == _listed("EvidenceRelation")
    assert set(data.objects(None, RECO.hasEvidenceLevel)) == _listed("EvidenceLevel")


def test_shape_names_exactly_the_specific_relations(graphs):
    """Evidence supports one of the relations that have no narrower relation under them."""
    g = graphs["repo-ecosystem"]
    relations = _below(g, RECO.relatesToRepository)
    specific = {p for p in relations if not set(g.subjects(RDFS.subPropertyOf, p))}
    assert _listed("EvidenceRelation") == specific
    assert len(specific) == 7


def test_dependency_relations_are_the_declared_and_manifest_ones(graphs):
    g = graphs["repo-ecosystem"]
    assert _below(g, RECO.dependsOnRepository) == {
        RECO.declaresDependencyOn, RECO.dependsOnPackageOf, RECO.dependsOnSourceOf,
        RECO.includesSubmodule, RECO.usesActionFrom}


def test_shape_names_exactly_the_evidence_levels(graphs):
    g = graphs["repo-ecosystem"]
    one_of = g.value(g.value(RECO.EvidenceLevel, OWL.equivalentClass), OWL.oneOf)
    levels = set(Collection(g, one_of))
    assert _listed("EvidenceLevel") == levels == set(g.subjects(RDF.type, RECO.EvidenceLevel))


def test_levels_are_ranked_weakest_first(graphs):
    g = graphs["repo-ecosystem"]
    ranks = {str(s).removeprefix(str(RECO)): int(o) for s, o in g.subject_objects(RECO.levelRank)}
    assert ranks == {"mention": 0, "reference": 1, "manifest": 2, "declared": 3}


def test_module_is_small(cat, graphs):
    classes = [s for s in graphs["repo-ecosystem"].subjects(RDF.type, OWL.Class)
               if str(s).startswith(cat.prefixes["reco"])]
    assert 5 <= len(classes) <= 12
