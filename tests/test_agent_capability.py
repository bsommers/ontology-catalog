"""The agent-capability module: its placements, rules, example and queries."""
import pytest
from rdflib import OWL, RDF, RDFS, Graph, Namespace, URIRef
from rdflib.collection import Collection

from ontology_catalog import checks
from ontology_catalog.checks import shacl_report
from conftest import ROOT

SH = Namespace("http://www.w3.org/ns/shacl#")
CAP = Namespace("https://bsommers.github.io/ontology-catalog/tier3/agent-capability#")
ASSESS = Namespace("https://bsommers.github.io/ontology-catalog/tier2/assessment#")
SD = Namespace("https://bsommers.github.io/ontology-catalog/tier2/software-development#")
CCO = Namespace("https://www.commoncoreontologies.org/")
GPROD = Namespace("https://bsommers.github.io/ontology-catalog/tier3/game-production#")
RULES = "https://bsommers.github.io/ontology-catalog/shapes/agent-capability#"
SHAPES = ROOT / "shapes/agent-capability.shacl.ttl"
FIXTURES = sorted((ROOT / "examples/fixtures/agent-capability").glob("*.ttl"))
WARNINGS = {RULES + "NetWithoutCost", RULES + "ZeroBudgetUnknownCost"}


def test_the_catalog_checks_pass(cat):
    assert [str(f) for f in checks.run_all(cat)] == []


def test_module_is_small(graphs):
    classes = [s for s in graphs["agent-capability"].subjects(RDF.type, OWL.Class) if str(s).startswith(str(CAP))]
    assert 10 <= len(classes) <= 20


@pytest.mark.parametrize("name, parent", [
    ("Service", SD.Software), ("Capability", SD.InterfaceSpecification), ("PolicyDecision", ASSESS.Assessment),
    ("Check", ASSESS.Criterion), ("ApprovalGrant", CCO.ont00000751), ("Policy", CCO.ont00001324),
    ("ProjectPolicy", CAP.Policy), ("CallRequest", CCO.ont00000965),
])
def test_parents(graphs, name, parent):
    assert set(graphs["agent-capability"].objects(CAP[name], RDFS.subClassOf)) == {parent}


def test_a_grant_is_not_a_persons_approval(merged):
    assert GPROD.Approval not in set(merged.transitive_objects(CAP.ApprovalGrant, RDFS.subClassOf))


@pytest.mark.parametrize("name, members", [
    ("RiskClass", ["readRisk", "writeRisk", "execRisk", "netRisk"]),
    ("Mode", ["fakeMode", "offlineMode", "realMode"]),
    ("ApprovalNeed", ["approvalNever", "approvalReal", "approvalAlways"]),
    ("CostModel", ["noCost", "fixedCost", "estimatedCost", "unknownCost"]),
])
def test_closed_sets(graphs, name, members):
    g = graphs["agent-capability"]
    union = g.value(CAP[name], OWL.equivalentClass)
    assert list(Collection(g, g.value(union, OWL.oneOf))) == [CAP[m] for m in members]
    assert {s for s in g.subjects(RDF.type, CAP[name])} == {CAP[m] for m in members}


def test_surfaces_are_distinct_but_not_closed(graphs):
    g = graphs["agent-capability"]
    assert g.value(CAP.Surface, OWL.equivalentClass) is None
    assert len(set(g.subjects(RDF.type, CAP.Surface))) == 5


def test_checks_are_ranked_in_code_order(graphs):
    g = graphs["agent-capability"]
    ranked = sorted((int(g.value(c, CAP.checkRank)), str(c).removeprefix(str(CAP)))
                    for c in g.subjects(RDF.type, CAP.Check))
    names = ["service", "depth", "mode", "modeAllowed", "risk", "surface", "path", "approval", "cost", "costCap",
             "costKnown", "callBudget", "runBudget", "factoryBudget", "dayBudget"]
    assert ranked == [(i, f"{n}Check") for i, n in enumerate(names, 1)]


# Rules and their broken examples.

def _declared_rules() -> set[str]:
    g = Graph().parse(SHAPES, format="turtle")
    return {str(r) for r in set(g.objects(None, SH.property)) | set(g.subjects(SH.sparql, None))}


def _rule_of(path) -> str:
    first = path.read_text().splitlines()[0]
    assert first.startswith("# breaks: "), f"{path.name} does not name the rule it breaks"
    return RULES + first.removeprefix("# breaks: ").strip()


def test_every_rule_has_a_fixture():
    assert {_rule_of(p) for p in FIXTURES} == _declared_rules()
    assert len(FIXTURES) == len(_declared_rules()) == 28


def test_the_warnings_are_exactly_two():
    g = Graph().parse(SHAPES, format="turtle")
    assert {str(s) for s in g.subjects(SH.severity, SH.Warning)} == WARNINGS


def test_rules_target_only_this_module():
    g = Graph().parse(SHAPES, format="turtle")
    assert all(str(t).startswith(str(CAP)) for t in g.objects(None, SH.targetClass))


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
def test_fixture_breaks_its_rule_and_only_that(cat, merged, path):
    """Checked against every shapes file of the catalog, so a fixture cannot break another module's rule."""
    conforms, results, text = shacl_report(cat, Graph().parse(path, format="turtle"), merged)
    assert conforms == (_rule_of(path) in WARNINGS), text
    assert {str(o) for o in results.objects(None, SH.sourceShape)} == {_rule_of(path)}, text
