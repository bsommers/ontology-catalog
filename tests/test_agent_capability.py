"""The agent-capability module: its placements, rules, example and queries."""
import json

import pytest
from rdflib import OWL, RDF, RDFS, Graph, Namespace, URIRef
from rdflib.collection import Collection

from ontology_catalog import checks
from ontology_catalog.checks import rdfs_entail, shacl_report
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


# The example and the queries.

EXAMPLE = ROOT / "examples/tier4/tool-gateway.ttl"
QUERIES = sorted((ROOT / "queries/agent-capability").glob("*.rq"))
EXPECTED = json.loads((ROOT / "queries/agent-capability/expected.json").read_text())
UNUSED = {CAP.riskWhenFake, CAP.riskWhenOffline}  # no source of the example's shape uses them


@pytest.fixture(scope="module")
def example() -> Graph:
    return Graph().parse(EXAMPLE, format="turtle")


@pytest.fixture(scope="module")
def data(example, merged) -> Graph:
    return rdfs_entail(example, merged)


def _rows(graph: Graph, path) -> list[list]:
    return [[None if v is None else str(v) for v in row] for row in graph.query(path.read_text())]


def test_example_conforms_with_no_result_at_all(cat, merged, example):
    conforms, results, text = shacl_report(cat, example, merged)
    assert conforms and not list(results.objects(None, SH.result)), text


def test_example_uses_every_class_and_property(graphs, data):
    g = graphs["agent-capability"]
    classes = {s for s in g.subjects(RDF.type, OWL.Class) if str(s).startswith(str(CAP))}
    assert classes <= set(data.objects(None, RDF.type))
    properties = {s for t in (OWL.ObjectProperty, OWL.DatatypeProperty) for s in g.subjects(RDF.type, t)
                  if str(s).startswith(str(CAP))}
    assert properties - set(data.predicates()) == UNUSED


def test_example_names_only_example_resources_and_vocabulary_terms(example, merged):
    named = {t for triple in example for t in triple if isinstance(t, URIRef)}
    own = {t for t in named if str(t).startswith("https://example.org/tool-gateway/")}
    declared = set(merged.subjects()) | set(merged.predicates()) | {URIRef(str(RDF.type)), RDFS.label}
    assert named - own <= declared


def test_every_competency_question_has_a_query():
    assert [p.stem for p in QUERIES] == sorted(EXPECTED)
    assert len(QUERIES) == 5


@pytest.mark.parametrize("path", QUERIES, ids=lambda p: p.stem)
def test_competency_question(data, path):
    assert _rows(data, path) == EXPECTED[path.stem]


# The queries on data unlike the example.

HEAD = """
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix cap: <https://bsommers.github.io/ontology-catalog/tier3/agent-capability#> .
@prefix ex: <https://example.org/t/> .
ex:a a cap:Service ; cap:serviceId "a" ; cap:offers ex:a-go , ex:a-never , ex:a-later .
ex:b a cap:Service ; cap:serviceId "b" ; cap:offers ex:b-go .
ex:a-go a cap:Capability ; cap:qualifiedName "a.go" ; cap:risk cap:writeRisk ; cap:logicalName "do.it" .
ex:a-never a cap:Capability ; cap:qualifiedName "a.never" ; cap:risk cap:netRisk ;
    cap:approvalNeed cap:approvalNever .
ex:a-later a cap:Capability ; cap:qualifiedName "a.later" ; cap:risk cap:netRisk ; cap:proposed true ;
    cap:logicalName "do.it" .
ex:b-go a cap:Capability ; cap:qualifiedName "b.go" ; cap:risk cap:netRisk ; cap:conceptTag "do.it" .
ex:p a cap:Policy ; rdfs:label "p" ; cap:defaultMode cap:fakeMode ;
    cap:allowsRisk cap:writeRisk , cap:netRisk ; cap:approvalForRisk cap:netRisk ; cap:approvalForMode cap:realMode ;
    cap:approvalPattern "a.*" .
"""


def _ask(merged, stem: str, extra: str = "", **replace) -> list[list]:
    data = rdfs_entail(Graph().parse(data=HEAD + extra, format="turtle"), merged)
    text = (ROOT / f"queries/agent-capability/{stem}.rq").read_text()
    for old, new in replace.items():
        assert f'"{old}"' in text
        text = text.replace(f'"{old}"', f'"{new}"')
    return [[None if v is None else str(v) for v in row] for row in data.query(text)]


def test_approval_without_modes_by_pattern_and_under_never(merged):
    """A declared "never" switches off the risk rule, and a named pattern still applies."""
    rows = _ask(merged, "cq2-approval", **{"project policy": "p"})
    assert rows == [["a.go", None, "policy names it"],
                    ["a.later", None, "policy risk net"],
                    ["a.later", None, "policy names it"],
                    ["a.never", None, "policy names it"],
                    ["b.go", None, "policy risk net"]]


def test_a_mode_has_its_own_risk(merged):
    rows = _ask(merged, "cq2-approval", """
        ex:c a cap:Service ; cap:serviceId "c" ; cap:offers ex:c-go .
        ex:c-go a cap:Capability ; cap:qualifiedName "c.go" ; cap:risk cap:writeRisk ;
            cap:riskWhenReal cap:netRisk ; cap:supportsMode cap:fakeMode , cap:realMode .
    """, **{"project policy": "p"})
    assert [r for r in rows if r[0] == "c.go"] == [["c.go", "real", "policy mode real"],
                                                   ["c.go", "real", "policy risk net"]]


def test_a_proposed_capability_is_not_callable_and_a_denied_one_is_left_out(merged):
    rows = _ask(merged, "cq4-surfaces", **{"base policy": "p"})
    assert [r[1] for r in rows if r[0] == "mcp"] == ["a.go", "a.never", "b.go"]
    rows = _ask(merged, "cq4-surfaces", "ex:p cap:deniesService ex:a .", **{"base policy": "p"})
    assert [r[1] for r in rows] == ["b.go", "b.go"]


def test_two_services_may_use_one_capability_name_and_tags_count(merged):
    rows = _ask(merged, "cq5-providers", **{"labels.render": "do.it"})
    assert rows == [["do.it", "a", "a.go", "false"], ["do.it", "a", "a.later", "true"],
                    ["do.it", "b", "b.go", "false"]]
