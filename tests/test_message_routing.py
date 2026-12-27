"""The message-routing module: its placements, rules, example and queries."""
import pytest
from rdflib import OWL, RDF, RDFS, Graph, Namespace
from rdflib.collection import Collection

from ontology_catalog import checks
from ontology_catalog.checks import shacl_report
from conftest import ROOT

MR = Namespace("https://bsommers.github.io/ontology-catalog/tier3/message-routing#")
ASSESS = Namespace("https://bsommers.github.io/ontology-catalog/tier2/assessment#")
CCO = Namespace("https://www.commoncoreontologies.org/")
SH = Namespace("http://www.w3.org/ns/shacl#")
RULES = "https://bsommers.github.io/ontology-catalog/shapes/message-routing#"
SHAPES = ROOT / "shapes/message-routing.shacl.ttl"
FIXTURES = sorted((ROOT / "examples/fixtures/message-routing").glob("*.ttl"))
WARNINGS = {RULES + n for n in ("DenyPatternWellFormed", "DuplicateRoute", "RouteUnderDeny", "RouteLoop",
                                "WildcardInTargetTopic")}
ERRORS = {RULES + n for n in (
    "SourceFilterWellFormed", "RouteShape", "RouteBrokersRegistered", "ConfigurationShape", "ScreeningShape",
    "VerdictOnlyWhenRefused", "RefusalNamesCategory", "ActionIsTheRules", "CategoryFitsRuleType",
    "ForbiddenTopicHasADenyMatch", "AllowedNotDenied", "UnroutedOutcomeFits", "UnroutedHasNoMatch")}


def test_the_catalog_checks_pass(cat):
    assert [str(f) for f in checks.run_all(cat)] == []


def test_the_module_imports_only_what_it_uses(cat):
    assert list(cat.modules["message-routing"].imports) == ["assessment"]


def test_there_are_twelve_classes(graphs):
    classes = [s for s in graphs["message-routing"].subjects(RDF.type, OWL.Class) if str(s).startswith(str(MR))]
    assert len(classes) == 12


@pytest.mark.parametrize("name, parent", [
    ("BrokerConnection", CCO.ont00000965), ("TopicFilter", CCO.ont00000965), ("Route", CCO.ont00001324),
    ("RoutingConfiguration", CCO.ont00001324), ("RuleChain", ASSESS.CriterionSet),
    ("IngressRule", ASSESS.Criterion), ("Message", CCO.ont00000958), ("MessageScreening", ASSESS.Assessment),
    ("DeliveryRecord", CCO.ont00000853), ("IngressAction", CCO.ont00000853),
    ("RefusalCategory", CCO.ont00000853), ("UnroutableAction", CCO.ont00000853),
])
def test_parents(graphs, name, parent):
    assert set(graphs["message-routing"].objects(MR[name], RDFS.subClassOf)) == {parent}


@pytest.mark.parametrize("name, members", [
    ("IngressAction", ["allowAction", "dropAction", "rejectAction"]),
    ("RefusalCategory", ["oversizeCategory", "malformedCategory", "rateExceededCategory", "forbiddenTopicCategory",
                         "schemaMismatchCategory", "cooledCategory", "ruleErrorCategory"]),
    ("UnroutableAction", ["nackUnroutable", "deadLetterUnroutable", "dropUnroutable"]),
])
def test_closed_sets(graphs, name, members):
    g = graphs["message-routing"]
    union = g.value(MR[name], OWL.equivalentClass)
    assert list(Collection(g, g.value(union, OWL.oneOf))) == [MR[m] for m in members]
    assert set(g.subjects(RDF.type, MR[name])) == {MR[m] for m in members}
    distinct = [list(Collection(g, g.value(d, OWL.distinctMembers))) for d in g.subjects(RDF.type, OWL.AllDifferent)]
    assert [MR[m] for m in members] in distinct


# Rules and their broken examples.

def _shapes() -> Graph:
    return Graph().parse(SHAPES, format="turtle")


def _rule_of(path) -> str:
    first = path.read_text().splitlines()[0]
    assert first.startswith("# breaks: "), f"{path.name} does not name the rule it breaks"
    return RULES + first.removeprefix("# breaks: ").strip()


def test_the_rules_and_their_severities():
    g = _shapes()
    assert {str(s) for s in g.subjects(SH.sparql, None)} == ERRORS | WARNINGS
    assert {str(s) for s in g.subjects(SH.severity, SH.Warning)} == WARNINGS


def test_every_rule_has_one_fixture():
    assert sorted(_rule_of(p) for p in FIXTURES) == sorted(ERRORS | WARNINGS)


def test_rules_target_only_this_module():
    targets = list(_shapes().objects(None, SH.targetClass))
    assert targets and all(str(t).startswith(str(MR)) for t in targets)


def _results(cat, merged, data: Graph) -> tuple[bool, set[str], str]:
    conforms, results, text = shacl_report(cat, data, merged)
    return conforms, {str(o) for o in results.objects(None, SH.sourceShape)}, text


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
def test_fixture_breaks_its_rule_and_only_that(cat, merged, path):
    """Checked against every shapes file of the catalog, so a fixture cannot break another module's rule."""
    conforms, broken, text = _results(cat, merged, Graph().parse(path, format="turtle"))
    assert conforms == (_rule_of(path) in WARNINGS), text
    assert broken == {_rule_of(path)}, text


HEAD = """
@prefix mroute: <https://bsommers.github.io/ontology-catalog/tier3/message-routing#> .
@prefix ex: <https://example.org/t/> .
ex:in a mroute:BrokerConnection . ex:out a mroute:BrokerConnection .
"""


def _broken(cat, merged, turtle: str) -> set[str]:
    _, broken, _ = _results(cat, merged, Graph().parse(data=HEAD + turtle, format="turtle"))
    return {r.removeprefix(RULES) for r in broken}


def _guarded(deny: str, source: str, extra: str = "") -> str:
    return f"""
ex:cfg a mroute:RoutingConfiguration ; mroute:unroutableAction mroute:nackUnroutable ;
    mroute:hasBroker ex:in , ex:out ; mroute:hasRoute ex:r ; mroute:screensWith ex:chain .
ex:chain a mroute:RuleChain ; <https://bsommers.github.io/ontology-catalog/tier2/information-asset#hasPart> ex:rule .
ex:rule a mroute:IngressRule ; mroute:ruleType "topic_shape" ; mroute:ruleAction mroute:rejectAction ;
    mroute:denies ex:d {extra}.
ex:d a mroute:TopicFilter ; mroute:filterText "{deny}" .
ex:r a mroute:Route ; mroute:sourceBroker ex:in ; mroute:sourceFilter ex:s .
ex:s a mroute:TopicFilter ; mroute:filterText "{source}" .
"""


@pytest.mark.parametrize("deny, source, covered", [
    ("a/#", "a", True), ("a/+", "a/#", False), ("#", "$SYS/x", False), ("+/x", "+/x", True),
    ("a/+", "a/+", True), ("a/+", "a", False), ("a", "a/b", False), ("a/b", "a/+", False),
    ("$SYS/#", "$SYS/+/load", True), ("#", "+/x", True), ("a.b", "aXb", False), ("a/+/#", "a/#", False),
])
def test_when_a_deny_pattern_covers_a_route(cat, merged, deny, source, covered):
    assert ("RouteUnderDeny" in _broken(cat, merged, _guarded(deny, source))) is covered


def test_a_rule_of_another_broker_does_not_cover_a_route(cat, merged):
    assert _broken(cat, merged, _guarded("#", "a", "; mroute:appliesTo ex:out ")) == set()
    assert _broken(cat, merged, _guarded("#", "a", "; mroute:appliesTo ex:in ")) == {"RouteUnderDeny"}


@pytest.mark.parametrize("filter_text, good", [
    ("#", True), ("+", True), ("+/+/#", True), ("a//b", True), ("/a/+", True), ("a/", True), ("$SYS/#", True),
    ("a/#/b", False), ("a/+b", False), ("a/b+", False), ("a/#b", False), ("a#", False), ("##", False),
])
def test_where_wildcards_may_stand(cat, merged, filter_text, good):
    text = f'ex:r a mroute:Route ; mroute:sourceFilter ex:s . ex:s a mroute:TopicFilter ; mroute:filterText "{filter_text}" .'
    assert (_broken(cat, merged, text) == set()) is good


def _two(first: tuple, second: tuple) -> str:
    text = ""
    for name, (source, pattern, target, topic) in (("one", first), ("two", second)):
        text += f"""
ex:{name} a mroute:Route ; mroute:sourceBroker ex:{source} ; mroute:sourceFilter ex:{name}-f ;
    mroute:targetBroker ex:{target} ; mroute:targetTopic "{topic}" .
ex:{name}-f a mroute:TopicFilter ; mroute:filterText "{pattern}" .
"""
    return text


@pytest.mark.parametrize("first, second, loops", [
    (("in", "x/+", "out", "y/1"), ("out", "y/#", "in", "x/2"), True),
    (("in", "x/+", "out", "y/1"), ("out", "y/#", "in", "z/2"), False),
    (("in", "x/+", "out", "y/1"), ("out", "z/#", "in", "x/2"), False),
    (("in", "x/+", "out", "x/1"), ("out", "z", "out", "w"), False),
    (("in", "x/+", "in", "x/1"), ("out", "z", "out", "w"), True),
    (("in", "#", "out", "$SYS/1"), ("out", "#", "in", "a"), False),
])
def test_when_routes_loop(cat, merged, first, second, loops):
    assert ("RouteLoop" in _broken(cat, merged, _two(first, second))) is loops
