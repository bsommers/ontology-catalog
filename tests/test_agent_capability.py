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
    return {str(r) for p in (SH.sparql, SH["and"]) for r in g.subjects(p, None)}


def _rule_of(path) -> str:
    first = path.read_text().splitlines()[0]
    assert first.startswith("# breaks: "), f"{path.name} does not name the rule it breaks"
    return RULES + first.removeprefix("# breaks: ").strip()


def test_every_rule_has_a_fixture():
    assert {_rule_of(p) for p in FIXTURES} == _declared_rules()
    assert len(FIXTURES) == len(_declared_rules()) == 34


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


def test_two_services_may_use_one_capability_name_and_tags_count(cat, merged):
    rows = _ask(merged, "cq5-providers", **{"labels.render": "do.it"})
    assert rows == [["do.it", "a", "a.go", "false"], ["do.it", "a", "a.later", "true"],
                    ["do.it", "b", "b.go", "false"]]
    named = """
        ex:a-go cap:capabilityName "go" .
        ex:b-go cap:capabilityName "go" .
    """
    assert [r[2] for r in _ask(merged, "cq5-providers", named, **{"labels.render": "do.it"})] == [r[2] for r in rows]
    broken = _broken_rules(cat, merged, HEAD + named)
    assert "CapabilityNameUnique" not in broken, "a name is unique within its service only"


# The decision rules on data unlike the fixtures: each case is a request that a decision allows.

ALLOWED = """
@prefix cco: <https://www.commoncoreontologies.org/> .
@prefix assess: <https://bsommers.github.io/ontology-catalog/tier2/assessment#> .
@prefix cap: <https://bsommers.github.io/ontology-catalog/tier3/agent-capability#> .
@prefix ex: <https://example.org/t/> .
ex:svc a cap:Service ; cap:serviceId "svc" ; cap:offers ex:op .
ex:op a cap:Capability ; cap:capabilityName "op" ; cap:qualifiedName "svc.op" ; {capability} .
ex:policy a cap:Policy ; cap:defaultMode cap:fakeMode ; cap:restrictsServices false ;
    cap:allowsMode cap:fakeMode , cap:offlineMode , cap:realMode ;
    cap:allowsRisk cap:readRisk , cap:writeRisk , cap:netRisk ;
    cap:maxDepth "3"^^<http://www.w3.org/2001/XMLSchema#positiveInteger> ;
    cap:hasSurfaceLimit ex:http , ex:mcp ; {policy} .
ex:http a cap:SurfaceLimit ; cap:limitsSurface cap:httpSurface ;
    cap:surfaceAllowsRisk cap:readRisk , cap:writeRisk , cap:netRisk .
ex:mcp a cap:SurfaceLimit ; cap:limitsSurface cap:mcpSurface ; cap:surfaceAllowsRisk {mcp} .
ex:request a cap:CallRequest ; cap:requests ex:op ; {request} .
ex:decision a cap:PolicyDecision ; cap:decidesRequest ex:request ; cap:underPolicy ex:policy ; cap:allowed true ;
    cco:ont00001986 ex:v .
ex:v a assess:Verdict ; assess:hasSubject ex:request ; assess:againstCriterion cap:riskCheck ;
    assess:hasValue assess:met ; assess:hasEvidence ex:policy .
ex:grant a cap:ApprovalGrant ; cap:grantPattern "{grant}" .
"""
MODED = "cap:risk cap:writeRisk ; cap:riskWhenReal cap:execRisk ; cap:supportsMode cap:fakeMode , cap:realMode"
PLAIN = "cap:risk cap:netRisk"
NOTHING = "a cap:CallRequest"
NO_RULE = "a cap:Policy"
GRANTED = "cap:inMode cap:realMode ; cap:costCapUsd 1.0"
LIMIT = NO_RULE  # with mcp="cap:writeRisk", the MCP surface may call writes only
FIXED = ("cap:risk cap:writeRisk ; cap:supportsMode cap:realMode ; cap:costModel cap:fixedCost ; "
         "cap:fixedUsd 2.0 ; cap:billableIn cap:realMode")


@pytest.mark.parametrize("capability, policy, request_, grant, broken", [
    (MODED, NO_RULE, "cap:inMode cap:fakeMode", "x.y", []),
    (MODED, NO_RULE, "cap:inMode cap:realMode", "x.y", ["AllowedByModeAndRisk"]),
    ("cap:risk cap:writeRisk ; cap:riskWhenReal cap:execRisk", NO_RULE, NOTHING, "x.y", []),
    (MODED.replace("execRisk", "netRisk"), LIMIT, "cap:inMode cap:realMode ; cap:onSurface cap:mcpSurface", "x.y",
     ["AllowedOnSurface"]),
    (MODED, LIMIT, "cap:onSurface cap:mcpSurface", "x.y", []),
    (PLAIN, NO_RULE, "cap:inMode cap:realMode", "x.y", ["AllowedModeSupported"]),
    (PLAIN, "cap:approvalForRisk cap:netRisk", NOTHING, "x.y", ["ApprovalHasGrant"]),
    (PLAIN, "cap:approvalForRisk cap:netRisk", NOTHING, "svc.op", []),
    (PLAIN, "cap:approvalForRisk cap:netRisk", NOTHING, "svc.*", []),
    (PLAIN, "cap:approvalForRisk cap:netRisk", NOTHING, "*", []),
    (PLAIN + " ; cap:approvalNeed cap:approvalNever", "cap:approvalForRisk cap:netRisk", NOTHING, "x.y", []),
    (PLAIN + " ; cap:approvalNeed cap:approvalNever", 'cap:approvalPattern "svc.*"', NOTHING, "x.y",
     ["ApprovalHasGrant"]),
    (PLAIN + " ; cap:approvalNeed cap:approvalReal", NO_RULE, NOTHING, "x.y", []),
    (MODED.replace("execRisk", "netRisk") + " ; cap:approvalNeed cap:approvalReal", NO_RULE,
     "cap:inMode cap:realMode", "x.y", ["ApprovalHasGrant"]),
    (MODED.replace("execRisk", "netRisk"), "cap:approvalForMode cap:fakeMode", NOTHING, "x.y", ["ApprovalHasGrant"]),
    (MODED.replace("execRisk", "netRisk"), "cap:approvalForRisk cap:netRisk", "cap:inMode cap:realMode", "x.y",
     ["ApprovalHasGrant"]),
    (FIXED, "cap:perCallUsd 1.0", "cap:inMode cap:realMode", "x.y", ["EstimateWithinCap"]),
    (FIXED, "cap:perCallUsd 5.0", GRANTED, "x.y", ["EstimateWithinCap"]),
    (FIXED, 'cap:unknownCostRule "deny"', "cap:inMode cap:realMode ; cap:costCapUsd 2.0", "x.y", []),
    (FIXED, "cap:perRunUsd 0.0", "cap:inMode cap:realMode ; cap:costCapUsd 2.0", "x.y", ["EstimateWithinCap"]),
    (PLAIN, "cap:deniesService ex:svc", NOTHING, "x.y", ["AllowedNotDenied"]),
])
def test_an_allowed_decision_is_checked_as_the_gateway_checks_it(cat, merged, capability, policy, request_,
                                                                 grant, broken):
    text = ALLOWED
    mcp = "cap:writeRisk" if "cap:onSurface" in request_ else "cap:readRisk , cap:writeRisk , cap:netRisk"
    for key, value in (("capability", capability), ("policy", policy), ("request", request_), ("grant", grant),
                       ("mcp", mcp)):
        text = text.replace("{" + key + "}", value)
    if grant != "x.y":
        text += "ex:decision cap:presentsGrant ex:grant .\n"
    data = Graph().parse(data=text, format="turtle")
    _, results, report = shacl_report(cat, data, merged)
    got = {str(o).removeprefix(RULES) for o in results.objects(None, SH.sourceShape)} - {"NetWithoutCost"}
    assert got == set(broken), report


# Targeted regression tests for tightened SHACL rules.

def _broken_rules(cat, merged, ttl: str) -> set[str]:
    _, results, _ = shacl_report(cat, Graph().parse(data=ttl, format="turtle"), merged)
    return {str(o).removeprefix(RULES) for o in results.objects(None, SH.sourceShape)}


def test_allowed_string_literal_rejected(cat, merged):
    ttl = """
    @prefix cco: <https://www.commoncoreontologies.org/> .
    @prefix assess: <https://bsommers.github.io/ontology-catalog/tier2/assessment#> .
    @prefix cap: <https://bsommers.github.io/ontology-catalog/tier3/agent-capability#> .
    @prefix ex: <https://example.org/t/> .
    ex:svc a cap:Service ; cap:serviceId "svc" ; cap:offers ex:op .
    ex:op a cap:Capability ; cap:capabilityName "op" ; cap:qualifiedName "svc.op" ; cap:risk cap:readRisk .
    ex:p a cap:Policy ; cap:defaultMode cap:fakeMode ; cap:restrictsServices false .
    ex:r a cap:CallRequest ; cap:requests ex:op .
    ex:d a cap:PolicyDecision ; cap:decidesRequest ex:r ; cap:underPolicy ex:p ; cap:allowed "true" ;
        cco:ont00001986 ex:v .
    ex:v a assess:Verdict ; assess:hasSubject ex:r ; assess:againstCriterion cap:riskCheck ;
        assess:hasValue assess:met .
    """
    assert "DecisionShape" in _broken_rules(cat, merged, ttl)


def test_refused_by_lacking_check_rank_rejected(cat, merged):
    ttl = """
    @prefix cco: <https://www.commoncoreontologies.org/> .
    @prefix assess: <https://bsommers.github.io/ontology-catalog/tier2/assessment#> .
    @prefix cap: <https://bsommers.github.io/ontology-catalog/tier3/agent-capability#> .
    @prefix ex: <https://example.org/t/> .
    ex:svc a cap:Service ; cap:serviceId "svc" ; cap:offers ex:op .
    ex:op a cap:Capability ; cap:capabilityName "op" ; cap:qualifiedName "svc.op" ; cap:risk cap:readRisk .
    ex:p a cap:Policy ; cap:defaultMode cap:fakeMode ; cap:restrictsServices false .
    ex:r a cap:CallRequest ; cap:requests ex:op .
    ex:custom a cap:Check .
    ex:d a cap:PolicyDecision ; cap:decidesRequest ex:r ; cap:underPolicy ex:p ; cap:allowed false ;
        cap:refusedBy ex:v ; cco:ont00001986 ex:v .
    ex:v a assess:Verdict ; assess:hasSubject ex:r ; assess:againstCriterion ex:custom ;
        assess:hasValue assess:notMet .
    """
    assert "RefusedByFirstFailure" in _broken_rules(cat, merged, ttl)


def test_project_policy_omitted_max_depth_rejected(cat, merged):
    ttl = """
    @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
    @prefix cap: <https://bsommers.github.io/ontology-catalog/tier3/agent-capability#> .
    @prefix ex: <https://example.org/t/> .
    ex:base a cap:Policy ; cap:defaultMode cap:fakeMode ; cap:restrictsServices false ;
        cap:maxDepth "3"^^xsd:positiveInteger .
    ex:proj a cap:ProjectPolicy ; cap:narrows ex:base ; cap:defaultMode cap:fakeMode ;
        cap:restrictsServices false .
    """
    assert "ProjectPolicyNarrowsOnly" in _broken_rules(cat, merged, ttl)


def test_service_id_trailing_newline_rejected(cat, merged):
    ttl = """
    @prefix cap: <https://bsommers.github.io/ontology-catalog/tier3/agent-capability#> .
    @prefix ex: <https://example.org/t/> .
    ex:svc a cap:Service ; cap:serviceId "svc\\n" .
    """
    assert "ServiceShape" in _broken_rules(cat, merged, ttl)


def test_project_policy_self_narrowing_rejected(cat, merged):
    ttl = """
    @prefix cap: <https://bsommers.github.io/ontology-catalog/tier3/agent-capability#> .
    @prefix ex: <https://example.org/t/> .
    ex:proj a cap:ProjectPolicy ; cap:narrows ex:proj ; cap:defaultMode cap:fakeMode ;
        cap:restrictsServices false .
    """
    assert "ProjectPolicyNarrowsOnly" in _broken_rules(cat, merged, ttl)


def test_billable_in_missing_or_outside_supports_mode_rejected(cat, merged):
    missing_ttl = """
    @prefix cap: <https://bsommers.github.io/ontology-catalog/tier3/agent-capability#> .
    @prefix ex: <https://example.org/t/> .
    ex:svc a cap:Service ; cap:serviceId "svc" ; cap:offers ex:op .
    ex:op a cap:Capability ; cap:capabilityName "op" ; cap:qualifiedName "svc.op" ;
        cap:risk cap:writeRisk ; cap:costModel cap:unknownCost ; cap:supportsMode cap:realMode .
    """
    outside_ttl = """
    @prefix cap: <https://bsommers.github.io/ontology-catalog/tier3/agent-capability#> .
    @prefix ex: <https://example.org/t/> .
    ex:svc a cap:Service ; cap:serviceId "svc" ; cap:offers ex:op .
    ex:op a cap:Capability ; cap:capabilityName "op" ; cap:qualifiedName "svc.op" ;
        cap:risk cap:writeRisk ; cap:costModel cap:unknownCost ;
        cap:supportsMode cap:fakeMode ; cap:billableIn cap:realMode .
    """
    assert "BillableDeclaresModes" in _broken_rules(cat, merged, missing_ttl)
    assert "BillableDeclaresModes" in _broken_rules(cat, merged, outside_ttl)


def test_duplicate_surface_limit_rejected(cat, merged):
    ttl = """
    @prefix cap: <https://bsommers.github.io/ontology-catalog/tier3/agent-capability#> .
    @prefix ex: <https://example.org/t/> .
    ex:p a cap:Policy ; cap:defaultMode cap:fakeMode ; cap:restrictsServices false ;
        cap:hasSurfaceLimit ex:l1 , ex:l2 .
    ex:l1 a cap:SurfaceLimit ; cap:limitsSurface cap:mcpSurface ; cap:surfaceAllowsRisk cap:readRisk .
    ex:l2 a cap:SurfaceLimit ; cap:limitsSurface cap:mcpSurface ; cap:surfaceAllowsRisk cap:writeRisk .
    """
    assert "PolicyStatesItsLists" in _broken_rules(cat, merged, ttl)


# Policies, projects and values.

PREFIXES = """
@prefix cco: <https://www.commoncoreontologies.org/> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix assess: <https://bsommers.github.io/ontology-catalog/tier2/assessment#> .
@prefix cap: <https://bsommers.github.io/ontology-catalog/tier3/agent-capability#> .
@prefix ex: <https://example.org/t/> .
"""


def _limits(name: str, http: str = "cap:readRisk , cap:writeRisk", mcp: str = "cap:readRisk , cap:writeRisk") -> str:
    return f"""
ex:{name} cap:hasSurfaceLimit ex:{name}-http , ex:{name}-mcp .
ex:{name}-http a cap:SurfaceLimit ; cap:limitsSurface cap:httpSurface ; cap:surfaceAllowsRisk {http} .
ex:{name}-mcp a cap:SurfaceLimit ; cap:limitsSurface cap:mcpSurface ; cap:surfaceAllowsRisk {mcp} .
"""


BASE = """
ex:base a cap:Policy ; cap:defaultMode cap:fakeMode ; cap:restrictsServices false ;
    cap:allowsMode cap:fakeMode , cap:realMode ; cap:allowsRisk cap:readRisk , cap:writeRisk , cap:netRisk ;
    cap:maxDepth "3"^^xsd:positiveInteger .
""" + _limits("base")


def _rules(cat, merged, body: str) -> set[str]:
    return _broken_rules(cat, merged, PREFIXES + body) - {"NetWithoutCost"}


def _decided(capability: str, request_: str, policy: str = BASE, name: str = "base", allowed: str = "true",
             verdicts: str = "") -> str:
    return policy + f"""
ex:svc a cap:Service ; cap:serviceId "svc" ; cap:offers ex:op .
ex:op a cap:Capability ; cap:capabilityName "op" ; cap:qualifiedName "svc.op" ; {capability} .
ex:request a cap:CallRequest ; cap:requests ex:op ; {request_} .
ex:decision a cap:PolicyDecision ; cap:decidesRequest ex:request ; cap:underPolicy ex:{name} ;
    cap:allowed {allowed} .
""" + verdicts


def _verdict(name: str, check: str, value: str, subject: str = "request", decision: str = "decision") -> str:
    return f"""
ex:{decision} cco:ont00001986 ex:{name} .
ex:{name} a assess:Verdict ; assess:hasSubject ex:{subject} ; assess:againstCriterion cap:{check} ;
    assess:hasValue assess:{value} ; assess:hasEvidence ex:base .
"""


ESTIMATED = ("cap:risk cap:writeRisk ; cap:supportsMode cap:realMode ; cap:costModel cap:unknownCost ; "
             "cap:billableIn cap:realMode")


@pytest.mark.parametrize("budget", ["perCallUsd", "perRunUsd", "perFactoryUsd", "perDayUsd"])
@pytest.mark.parametrize("capability, request_", [
    (FIXED.replace("2.0", "50.0"), "cap:inMode cap:realMode ; cap:costCapUsd 100.0"),
    (ESTIMATED, "cap:inMode cap:realMode ; cap:costCapUsd 100.0 ; cap:estimatedUsd 50.0"),
])
def test_a_known_cost_above_any_budget_is_refused(cat, merged, budget, capability, request_):
    within = _decided(capability, request_, BASE + f"ex:base cap:{budget} 60.0 .")
    above = _decided(capability, request_, BASE + f"ex:base cap:{budget} 20.0 .")
    assert _rules(cat, merged, within) == set()
    assert _rules(cat, merged, above) == {"EstimateWithinCap"}


def test_a_cost_model_with_no_billable_mode_is_not_free(cat, merged):
    capability = ("cap:risk cap:writeRisk ; cap:supportsMode cap:realMode ; cap:costModel cap:fixedCost ; "
                  "cap:fixedUsd 50.0")
    assert _rules(cat, merged, _decided(capability, "cap:inMode cap:realMode")) == {"BillableDeclaresModes"}


PROJECT = BASE + BASE.replace("ex:base", "ex:project").replace("a cap:Policy ;", "a cap:ProjectPolicy ; cap:narrows ex:base ;")


def _project(old: str, new: str) -> str:
    """The base policy and a project policy that states the same, but for one text of its own."""
    own = PROJECT[len(BASE):]
    assert old in own
    return BASE + own.replace(old, new, 1)


def test_a_project_policy_may_state_what_its_base_states(cat, merged):
    assert _rules(cat, merged, PROJECT) == set()


@pytest.mark.parametrize("who", ["base", "project"])
@pytest.mark.parametrize("stated", [
    ' ;\n    cap:maxDepth "3"^^xsd:positiveInteger',
    "cap:allowsMode cap:fakeMode , cap:realMode ; ",
    "cap:allowsRisk cap:readRisk , cap:writeRisk , cap:netRisk ;",
    "-http ,", ", ex:{who}-mcp",
])
def test_a_policy_states_every_compared_field(cat, merged, who, stated):
    old = stated.replace("{who}", who)
    if old == "-http ,":
        old = f"ex:{who}-http , "
    alone = BASE if who == "base" else PROJECT[len(BASE):]
    assert old in alone
    body = alone.replace(old, "", 1)
    body = body if who == "base" else BASE + body
    assert "PolicyStatesWhatIsCompared" in _rules(cat, merged, body)


@pytest.mark.parametrize("old, new", [
    ("cap:defaultMode cap:fakeMode", "cap:defaultMode cap:realMode"),
    ("cap:allowsMode cap:fakeMode", "cap:allowsMode cap:offlineMode , cap:fakeMode"),
    ("cap:allowsRisk cap:readRisk", "cap:allowsRisk cap:execRisk , cap:readRisk"),
    ('"3"^^xsd:positiveInteger', '"4"^^xsd:positiveInteger'),
    ("cap:surfaceAllowsRisk cap:readRisk", "cap:surfaceAllowsRisk cap:execRisk , cap:readRisk"),
])
def test_a_project_policy_states_no_more_than_its_base(cat, merged, old, new):
    assert _rules(cat, merged, _project(old, new)) == {"ProjectPolicyNarrowsOnly"}


def test_a_project_limit_on_a_surface_its_base_does_not_limit_allows_nothing(cat, merged):
    own = "ex:own a cap:SurfaceLimit ; cap:limitsSurface cap:wsSurface"
    body = PROJECT + f"ex:project cap:hasSurfaceLimit ex:own . {own}"
    assert _rules(cat, merged, body + " .") == set()
    assert _rules(cat, merged, body + " ; cap:surfaceAllowsRisk cap:readRisk .") == {"ProjectPolicyNarrowsOnly"}


@pytest.mark.parametrize("base, own, broken", [
    (None, None, False), (2.0, 2.0, False), (2.0, 1.0, False),
    (2.0, 3.0, True), (2.0, None, True), (None, 1.0, True),
])
def test_a_project_budget_per_call_is_not_above_its_base(cat, merged, base, own, broken):
    body = PROJECT + "".join(f"ex:{who} cap:perCallUsd {amount} . "
                             for who, amount in (("base", base), ("project", own)) if amount is not None)
    assert _rules(cat, merged, body) == ({"ProjectPolicyPerCallBudget"} if broken else set())


def test_a_project_pattern_is_compared_as_text(cat, merged):
    body = PROJECT + 'ex:base cap:approvalPattern "svc.op" . ex:project cap:approvalPattern "*" .'
    assert _rules(cat, merged, body) == {"ProjectPolicyKeepsApproval"}


def test_a_project_policy_narrower_than_its_base_holds(cat, merged):
    body = _project("cap:allowsRisk cap:readRisk , cap:writeRisk , cap:netRisk", "cap:allowsRisk cap:readRisk")
    decided = _decided("cap:risk cap:writeRisk", "a cap:CallRequest", body, "project")
    assert _rules(cat, merged, decided) == {"AllowedByModeAndRisk"}


def test_a_refusal_names_its_own_verdict(cat, merged):
    body = _decided("cap:risk cap:writeRisk", "a cap:CallRequest", allowed="false",
                    verdicts=_verdict("v", "riskCheck", "notMet")) + """
ex:decision cap:refusedBy ex:w .
ex:other a cap:PolicyDecision ; cap:decidesRequest ex:request ; cap:underPolicy ex:base ; cap:allowed false ;
    cap:refusedBy ex:w .
""" + _verdict("w", "serviceCheck", "notMet", decision="other")
    assert _rules(cat, merged, body) == {"DecisionShape"}


@pytest.mark.parametrize("allowed, verdicts, broken", [
    ("true", "", set()),
    ("true", _verdict("v", "serviceCheck", "met"), set()),
    ("false", _verdict("v", "riskCheck", "notMet") + "ex:decision cap:refusedBy ex:v .", set()),
    ("false", "", {"AllowedHasNoFailedCheck", "RefusedByFirstFailure"}),
    ("true", _verdict("v", "riskCheck", "inconclusive"), {"DecisionShape"}),
    ("true", _verdict("v", "riskCheck", "notAssessed") + 'ex:v assess:reason "none" .', {"DecisionShape"}),
    ("true", _verdict("v", "riskCheck", "partlyMet"), {"DecisionShape"}),
    ("false", _verdict("v", "costCheck", "notMet") + "ex:decision cap:refusedBy ex:v .", {"DecisionShape"}),
    ("true", _verdict("v", "riskCheck", "met", subject="another"), {"DecisionShape"}),
])
def test_what_a_decision_holds(cat, merged, allowed, verdicts, broken):
    body = _decided("cap:risk cap:writeRisk", "a cap:CallRequest", allowed=allowed, verdicts=verdicts)
    assert _rules(cat, merged, body) == broken


CAPABILITY = """
ex:svc a cap:Service ; cap:serviceId "svc" ; cap:offers ex:op .
ex:op a cap:Capability ; cap:capabilityName "op" ; cap:qualifiedName "svc.op" ; cap:risk cap:writeRisk .
"""
LIMITED = "ex:l a cap:SurfaceLimit ; cap:limitsSurface cap:mcpSurface ; cap:surfaceAllowsRisk cap:readRisk ."
GRANT = 'ex:g a cap:ApprovalGrant ; cap:grantPattern "svc.*" .'
REQUEST = CAPABILITY + "ex:r a cap:CallRequest ; cap:requests ex:op ."


@pytest.mark.parametrize("body, rule", [
    *[(CAPABILITY.replace("cap:risk cap:writeRisk", f"cap:risk {v}"), "CapabilityValues")
      for v in ("cap:fakeMode", "ex:raed", '"read"')],
    *[(CAPABILITY + f"ex:op cap:{p} ex:rael .", "CapabilityValues")
      for p in ("riskWhenFake", "riskWhenOffline", "riskWhenReal", "supportsMode", "approvalNeed", "costModel")],
    (CAPABILITY + "ex:op cap:supportsMode cap:realMode ; cap:billableIn ex:rael .", "CapabilityValues"),
    (CAPABILITY + "ex:op cap:approvalNeed ex:allways .", "CapabilityValues"),
    (CAPABILITY + "ex:op cap:approvalNeed cap:approvalReal , cap:approvalAlways .", "CapabilityValues"),
    (CAPABILITY + "ex:op cap:costModel ex:fre .", "CapabilityValues"),
    (CAPABILITY + "ex:op cap:costModel cap:noCost , cap:unknownCost ; cap:supportsMode cap:realMode ; "
     "cap:billableIn cap:realMode .", "CapabilityValues"),
    (CAPABILITY + "ex:op cap:fixedUsd -1.0 .", "CapabilityValues"),
    (CAPABILITY + "ex:op cap:fixedUsd 1 .", "CapabilityValues"),
    (CAPABILITY + 'ex:op cap:proposed "true" .', "CapabilityValues"),
    (CAPABILITY + 'ex:svc cap:serviceKind "grpc" .', "ServiceValues"),
    *[(BASE + f"ex:base cap:{p} ex:rael .", "PolicyValues")
      for p in ("allowsMode", "allowsRisk", "approvalForMode", "approvalForRisk")],
    (BASE.replace("cap:defaultMode cap:fakeMode", "cap:defaultMode ex:rael"), "PolicyValues"),
    (BASE + 'ex:base cap:unknownCostRule "Deny" .', "PolicyValues"),
    (BASE + 'ex:base cap:unknownCostRule "deny" , "reserve" .', "PolicyValues"),
    *[(BASE + f"ex:base cap:{p} -5.0 .", "PolicyValues")
      for p in ("perCallUsd", "perRunUsd", "perFactoryUsd", "perDayUsd")],
    (LIMITED.replace("cap:mcpSurface", "ex:mpc"), "SurfaceLimitValues"),
    (LIMITED.replace("cap:mcpSurface", "cap:mcpSurface , cap:httpSurface"), "SurfaceLimitValues"),
    (LIMITED.replace("cap:readRisk", "ex:raed"), "SurfaceLimitValues"),
    (GRANT.replace(' ; cap:grantPattern "svc.*"', ""), "GrantHasOnePattern"),
    (GRANT.replace('"svc.*"', '"svc.*" , "*"'), "GrantHasOnePattern"),
    *[(GRANT.replace('"svc.*"', f'"{v}"'), "GrantHasOnePattern") for v in ("svc", "*.op", "", "svc.op ", "s.*\\n")],
    (REQUEST + "ex:r cap:inMode ex:rael .", "CallRequestValues"),
    (REQUEST + "ex:r cap:costCapUsd -1.0 .", "CallRequestValues"),
    (REQUEST + "ex:r cap:estimatedUsd -1.0 .", "CallRequestValues"),
    (REQUEST + "ex:r cap:estimatedUsd 1.0 , 2.0 .", "CallRequestValues"),
])
def test_a_closed_set_is_enforced(cat, merged, body, rule):
    assert rule in _rules(cat, merged, body)


def test_no_capability_requires_confirmation(graphs):
    """Nothing public that the catalog may cite defines such a mark."""
    assert (CAP.requiresConfirmation, None, None) not in graphs["agent-capability"]


# Question 4, mode by mode.

SURFACED = BASE + """
ex:base rdfs:label "p" .
ex:s a cap:Service ; cap:offers ex:none , ex:real , ex:offline , ex:both .
ex:none a cap:Capability ; cap:qualifiedName "s.none" ; cap:risk cap:readRisk .
ex:real a cap:Capability ; cap:qualifiedName "s.real" ; cap:risk cap:readRisk ; cap:supportsMode cap:realMode .
ex:offline a cap:Capability ; cap:qualifiedName "s.offline" ; cap:risk cap:readRisk ;
    cap:supportsMode cap:offlineMode .
ex:both a cap:Capability ; cap:qualifiedName "s.both" ; cap:risk cap:writeRisk ; cap:riskWhenReal cap:netRisk ;
    cap:supportsMode cap:fakeMode , cap:realMode .
"""


def test_the_surface_query_answers_by_mode(merged):
    text = PREFIXES + "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n" + SURFACED
    data = rdfs_entail(Graph().parse(data=text, format="turtle"), merged)
    query = (ROOT / "queries/agent-capability/cq4-surfaces.rq").read_text().replace('"base policy"', '"p"')
    rows = [[None if v is None else str(v) for v in row][:3] for row in data.query(query)]
    assert rows == [[way, cap, mode] for way in ("http", "mcp")
                    for cap, mode in (("s.both", "fake"), ("s.none", None), ("s.real", "real"))]
