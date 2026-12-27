"""The message-routing module: its placements, rules, example and queries."""
import json

import pytest
from rdflib import OWL, RDF, RDFS, Graph, Namespace, URIRef
from pyshacl import validate
from rdflib.collection import Collection

from ontology_catalog import checks
from ontology_catalog.checks import rdfs_entail, shacl_report
from conftest import ROOT

MR = Namespace("https://bsommers.github.io/ontology-catalog/tier3/message-routing#")
ASSESS = Namespace("https://bsommers.github.io/ontology-catalog/tier2/assessment#")
CCO = Namespace("https://www.commoncoreontologies.org/")
SH = Namespace("http://www.w3.org/ns/shacl#")
RULES = "https://bsommers.github.io/ontology-catalog/shapes/message-routing#"
SHAPES = ROOT / "shapes/message-routing.shacl.ttl"
FIXTURES = sorted((ROOT / "examples/fixtures/message-routing").glob("*.ttl"))
WARNINGS = {RULES + n for n in ("DenyPatternWellFormed", "DuplicateRoute", "RouteUnderDeny", "RouteLoop",
                                "WildcardInTargetTopic", "RouteBrokersRegistered")}
ERRORS = {RULES + n for n in (
    "SourceFilterWellFormed", "RouteShape", "ConfigurationShape", "ScreeningShape", "VerdictOnlyWhenRefused",
    "RefusalNamesCategory", "ActionIsTheRules", "CategoryFitsRuleType", "ForbiddenTopicHasADenyMatch",
    "AllowedNotDenied", "UnroutedOutcomeFits", "UnroutedHasNoMatch", "RuleShape", "FilterShape", "MessageShape",
    "RecordShape", "BrokerShape", "RefusalIsByAnApplyingRule", "VerdictBelongsToItsScreening",
    "RefusedIsNotRouted", "RecordedMatchFits", "RecordActionIsTheConfigurations")}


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
    ("IngressRule", ASSESS.Criterion), ("TopicMessage", CCO.ont00002010), ("MessageScreening", ASSESS.Assessment),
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
    assert {str(s) for s in g.subjects(RDF.type, SH.NodeShape)} == ERRORS | WARNINGS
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
@prefix cco: <https://www.commoncoreontologies.org/> .
@prefix ia: <https://bsommers.github.io/ontology-catalog/tier2/information-asset#> .
@prefix assess: <https://bsommers.github.io/ontology-catalog/tier2/assessment#> .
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
    ("+/#", "#", True), ("+/#", "a/+", True), ("+/#", "$SYS/x", False), ("#", "a/#/b", False),
    ("a/#", "a/b+", False), ("#", "a#", False), ("#", "+a", False),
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


# The example and the queries.

EXAMPLE = ROOT / "examples/tier4/message-bridge.ttl"
QUERIES = sorted((ROOT / "queries/message-routing").glob("*.rq"))
EX = "https://example.org/message-bridge/"


@pytest.fixture(scope="module")
def example() -> Graph:
    return Graph().parse(EXAMPLE, format="turtle")


@pytest.fixture(scope="module")
def data(example, merged) -> Graph:
    return rdfs_entail(example, merged)


def rows(graph: Graph, path) -> list[list]:
    return [[None if v is None else str(v) for v in row] for row in graph.query(path.read_text())]


def test_example_conforms_with_no_result_at_all(cat, merged, example):
    conforms, results, text = shacl_report(cat, example, merged)
    assert conforms and not list(results.objects(None, SH.result)), text


def test_example_uses_every_class_and_property(graphs, data):
    g = graphs["message-routing"]
    classes = {s for s in g.subjects(RDF.type, OWL.Class) if str(s).startswith(str(MR))}
    assert classes <= set(data.objects(None, RDF.type))
    properties = {s for t in (OWL.ObjectProperty, OWL.DatatypeProperty) for s in g.subjects(RDF.type, t)
                  if str(s).startswith(str(MR))}
    assert properties <= set(data.predicates())


def test_example_names_only_example_resources_and_vocabulary_terms(example, merged):
    named = {t for triple in example for t in triple if isinstance(t, URIRef)}
    own = {t for t in named if str(t).startswith(EX)}
    declared = set(merged.subjects()) | set(merged.predicates()) | {RDF.type, RDFS.label}
    assert named - own <= declared


def test_every_competency_question_has_a_query():
    expected = json.loads((ROOT / "queries/message-routing/expected.json").read_text())
    assert [p.stem for p in QUERIES] == sorted(expected)
    assert len(QUERIES) == 4


@pytest.mark.parametrize("number", [1, 2, 3, 4])
def test_competency_question(data, number):
    path, = (ROOT / "queries/message-routing").glob(f"cq{number}-*.rq")
    expected = json.loads((ROOT / "queries/message-routing/expected.json").read_text())
    assert rows(data, path) == expected[path.stem]


def _cq1(merged, turtle: str) -> set[tuple[str, str]]:
    path, = (ROOT / "queries/message-routing").glob("cq1-*.rq")
    data = rdfs_entail(Graph().parse(data=HEAD + turtle, format="turtle"), merged)
    return {(r[1], r[3]) for r in rows(data, path)}


def _offered(patterns: list[str], topics: list[str]) -> str:
    text = "ex:cfg a mroute:RoutingConfiguration .\n"
    for i, pattern in enumerate(patterns):
        text += (f'ex:cfg mroute:hasRoute ex:r{i} . ex:r{i} mroute:sourceFilter ex:f{i} .\n'
                 f'ex:f{i} mroute:filterText "{pattern}" .\n')
    for i, topic in enumerate(topics):
        text += f'ex:m{i} a mroute:TopicMessage ; mroute:offeredTo ex:cfg ; mroute:topicName "{topic}" .\n'
    return text


@pytest.mark.parametrize("pattern, topic, matches", [
    ("a.b", "a.b", True), ("a.b", "aXb", False), ("(a)/+", "(a)/x", True), ("a/$x/#", "a/$x", True),
    ("+", "$x", False), ("#", "$x", False), ("a/+", "a/$x", True), ("a//b", "a//b", True), ("a/+/b", "a//b", True),
    ("a/+", "a/", True), ("a/+", "a", False), ("a/b", "a/b/", False), ("/+", "/a", True), ("+/+", "/a", True),
    ("a/+", "a/#", True), ("a|b", "a", False), ("a*", "aaa", False), ("[ab]", "a", False),
    ("a/#/b", "a/x", False), ("a/#/b", "a/#/b", False), ("a#", "a#", False), ("a+", "a+", False),
    ("+a", "+a", False),
])
def test_how_a_filter_matches_a_topic(merged, pattern, topic, matches):
    assert (_cq1(merged, _offered([pattern], [topic])) == {(topic, pattern)}) is matches


def test_a_route_of_another_broker_does_not_match(merged):
    text = _offered(["a"], ["a"]) + "ex:r0 mroute:sourceBroker ex:in . ex:m0 mroute:receivedFrom ex:out ."
    assert _cq1(merged, text) == set()
    assert _cq1(merged, text.replace("receivedFrom ex:out", "receivedFrom ex:in")) == {("a", "a")}
    assert _cq1(merged, text.replace("ex:m0 mroute:receivedFrom ex:out .", "")) == set()


def test_a_route_of_another_configuration_does_not_match(merged):
    text = _offered(["#"], []) + 'ex:other a mroute:RoutingConfiguration . ex:m a mroute:TopicMessage ; mroute:offeredTo ex:other ; mroute:topicName "a" .'
    assert _cq1(merged, text) == set()


# One case for each clause of each rule: the data, the rule, and whether it fires. A case that must not fire
# guards a clause that narrows its rule.

CONFIG = """ex:cfg a mroute:RoutingConfiguration ; mroute:unroutableAction mroute:nackUnroutable ;
    mroute:screensWith ex:chain . ex:chain a mroute:RuleChain ; ia:hasPart ex:rule . """
RULE = 'ex:rule a mroute:IngressRule ; mroute:ruleType "max_payload_bytes" ; mroute:ruleAction mroute:rejectAction . '
MESSAGE = ('ex:m a mroute:TopicMessage ; mroute:topicName "a/b" ; mroute:offeredTo ex:cfg ; '
           'mroute:receivedFrom ex:in . ')


def _screening(action="reject", verdict="v", name="s", message="m") -> str:
    out = f"ex:{name} a mroute:MessageScreening ; mroute:screens ex:{message} ; mroute:action mroute:{action}Action . "
    return out + (f"ex:{name} cco:ont00001986 ex:{verdict} . " if verdict else "")


def _verdict(category="oversize", value="notMet", name="v", rule="rule", message="m") -> str:
    return (f"ex:{name} a assess:Verdict ; assess:hasSubject ex:{message} ; assess:againstCriterion ex:{rule} ; "
            f"assess:hasValue assess:{value} ; assess:hasEvidence ex:{message} ; "
            f"mroute:category mroute:{category}Category . ")


REFUSED = CONFIG + RULE + MESSAGE + _screening() + _verdict()


def _route(name="r", text="a/b", more="") -> str:
    return (f'ex:{name} a mroute:Route ; mroute:sourceFilter ex:{name}-f . {more}'
            f'ex:{name}-f a mroute:TopicFilter ; mroute:filterText "{text}" . ')


def _matched(text="a/b", topic="a/b", more="", received="ex:in") -> str:
    came = f" ; mroute:receivedFrom {received}" if received else ""
    return (CONFIG + _route(text=text, more=more) + "ex:cfg mroute:hasRoute ex:r . "
            f'ex:m a mroute:TopicMessage ; mroute:topicName "{topic}" ; mroute:offeredTo ex:cfg{came} ; '
            "mroute:recordedMatch ex:r . ")


def _record(body: str) -> str:
    return f"ex:d a mroute:DeliveryRecord ; mroute:records ex:m ; {body} . "


def _pair(one="", two="", text=("a", "a"), config2="cfg") -> str:
    return ("ex:cfg a mroute:RoutingConfiguration ; mroute:unroutableAction mroute:nackUnroutable . "
            + _route("one", text[0], f"ex:one {one} . " if one else "")
            + _route("two", text[1], f"ex:two {two} . " if two else "")
            + f"ex:cfg mroute:hasRoute ex:one . ex:{config2} mroute:hasRoute ex:two . ")


def _deny(topic: str, pattern: str, action="allow", more="", verdict=True) -> str:
    text = (CONFIG + 'ex:rule a mroute:IngressRule ; mroute:ruleType "topic_shape" ; '
            f'mroute:ruleAction mroute:rejectAction ; mroute:denies ex:p . {more}'
            f'ex:p a mroute:TopicFilter ; mroute:filterText "{pattern}" . '
            f'ex:m a mroute:TopicMessage ; mroute:topicName "{topic}" ; mroute:offeredTo ex:cfg ; '
            'mroute:receivedFrom ex:in . ')
    if action == "allow":
        return text + _screening("allow", None)
    return text + _screening() + _verdict("forbiddenTopic")


def _self_loop(pattern: str, topic: str, target="in") -> str:
    return _route("r", pattern, f'ex:r mroute:sourceBroker ex:in ; mroute:targetBroker ex:{target} ; '
                  f'mroute:targetTopic "{topic}" . ')


def _fits(kind: str, category: str) -> str:
    value = "inconclusive" if category == "ruleError" else "notMet"
    return REFUSED.replace("max_payload_bytes", kind).replace(_verdict(), _verdict(category, value))


BOTH = 'ex:r mroute:sourceBroker ex:in ; mroute:targetBroker ex:out . '
TOPIC = _route(more=BOTH + 'ex:r mroute:targetTopic "t" . ')

CLAUSES = []


@pytest.fixture(scope="module")
def rule_shapes() -> Graph:
    return _shapes()


def _case(rule: str, label: str, turtle: str, fires: bool = True) -> None:
    CLAUSES.append(pytest.param(rule, turtle, fires, id=f"{rule}-{label}"))


for _text in ("#/a", "a#", "a+", "+a"):
    _case("SourceFilterWellFormed", _text, _route(text=_text))
    _case("DenyPatternWellFormed", _text, f'ex:rule a mroute:IngressRule ; mroute:denies ex:p . ex:p mroute:filterText "{_text}" .')

_case("RouteShape", "no-filter", "ex:r a mroute:Route .")
_case("RouteShape", "two-filters", _route(more="ex:r mroute:sourceFilter ex:other . "))
_case("RouteShape", "two-source-brokers", _route(more="ex:r mroute:sourceBroker ex:in , ex:out . "))
_case("RouteShape", "two-target-brokers", _route(more="ex:r mroute:targetBroker ex:in , ex:out . "))
_case("RouteShape", "two-target-topics", _route(more=BOTH + 'ex:r mroute:targetTopic "t" , "u" . '))
_case("RouteShape", "two-content-marks", _route(more="ex:r mroute:hasContentFilter true , false . "))
_case("RouteShape", "topic-no-source", _route(more='ex:r mroute:targetBroker ex:out ; mroute:targetTopic "t" . '))
_case("RouteShape", "topic-no-target", _route(more='ex:r mroute:sourceBroker ex:in ; mroute:targetTopic "t" . '))
_case("RouteShape", "whole", TOPIC, False)

for _end in ("source", "target"):
    _case("RouteBrokersRegistered", _end, "ex:cfg mroute:hasRoute ex:r . "
          + _route(more=f"ex:r mroute:{_end}Broker ex:gone . "))

_case("DuplicateRoute", "same", _pair())
_case("DuplicateRoute", "alone", "ex:cfg mroute:hasRoute ex:one . " + _route("one"), False)
_case("DuplicateRoute", "other-config", _pair(config2="cfg2"), False)
_case("DuplicateRoute", "other-filter", _pair(text=("a", "b")), False)
for _label, _body in (("source", "mroute:sourceBroker ex:in"), ("target", "mroute:targetBroker ex:in"),
                      ("topic", 'mroute:targetTopic "t"'), ("content", "mroute:hasContentFilter true")):
    _case("DuplicateRoute", f"{_label}-on-one", _pair(one=_body), False)

_CFG = "ex:cfg a mroute:RoutingConfiguration "
_case("ConfigurationShape", "no-action", _CFG + ".")
for _label, _value in (("two", "mroute:nackUnroutable , mroute:dropUnroutable"), ("typo", "mroute:dropUnroutble"),
                       ("string", '"drop"')):
    _case("ConfigurationShape", _label, _CFG + f"; mroute:unroutableAction {_value} .")
_case("ConfigurationShape", "two-chains",
      _CFG + "; mroute:unroutableAction mroute:nackUnroutable ; mroute:screensWith ex:a , ex:b .")

_S = "ex:s a mroute:MessageScreening "
_case("ScreeningShape", "no-message", _S + "; mroute:action mroute:allowAction .")
_case("ScreeningShape", "two-messages", _S + "; mroute:screens ex:a , ex:b ; mroute:action mroute:allowAction .")
_case("ScreeningShape", "no-action", _S + "; mroute:screens ex:m .")
for _label, _value in (("two", "mroute:allowAction , mroute:dropAction"), ("typo", "mroute:alowAction"),
                       ("string", '"allow"')):
    _case("ScreeningShape", _label, _S + f"; mroute:screens ex:m ; mroute:action {_value} .")

_case("VerdictOnlyWhenRefused", "allow-with", _screening("allow") + _verdict())
for _action in ("drop", "reject"):
    _case("VerdictOnlyWhenRefused", f"{_action}-without", _screening(_action, None))
    _case("VerdictOnlyWhenRefused", f"{_action}-two",
          _screening(_action) + "ex:s cco:ont00001986 ex:w . " + _verdict() + _verdict(name="w"))

_case("RefusalNamesCategory", "none", REFUSED.replace("mroute:category mroute:oversizeCategory . ", "") + ".")
_case("RefusalNamesCategory", "two", REFUSED + "ex:v mroute:category mroute:cooledCategory .")
_case("RefusalNamesCategory", "typo", REFUSED.replace("oversizeCategory", "oversiseCategory"))
_case("RefusalNamesCategory", "string", REFUSED.replace("mroute:oversizeCategory", '"oversize"'))
_case("RefusalNamesCategory", "met", REFUSED.replace("assess:notMet", "assess:met"))
_case("RefusalNamesCategory", "inconclusive", REFUSED.replace("assess:notMet", "assess:inconclusive"))
_case("RefusalNamesCategory", "not-met-error", REFUSED.replace("oversizeCategory", "ruleErrorCategory"))

_case("ActionIsTheRules", "drop", REFUSED.replace(_screening(), _screening("drop")))
_case("ActionIsTheRules", "allow", REFUSED.replace(_screening(), _screening("allow")), False)
_case("ActionIsTheRules", "error", _fits("max_payload_bytes", "ruleError").replace(_screening(), _screening("drop")),
      False)

_case("CategoryFitsRuleType", "wrong", _fits("rate_limit", "oversize"))
for _kind, _category in (("max_payload_bytes", "oversize"), ("topic_shape", "malformed"),
                         ("topic_shape", "forbiddenTopic"), ("rate_limit", "rateExceeded"),
                         ("content_guard", "oversize"), ("content_guard", "malformed"),
                         ("content_guard", "schemaMismatch"), ("cooldown", "cooled"), ("rate_limit", "ruleError")):
    _case("CategoryFitsRuleType", f"{_kind}-{_category}", _fits(_kind, _category), False)

for _label, _topic, _pattern, _hit in (("other", "a/b", "c/#", False), ("match", "a/b", "a/#", True),
                                       ("literal-dot", "aXb", "a.b", False), ("dollar-hash", "$x", "#", False),
                                       ("dollar-plus", "$s/x", "+/x", False), ("dollar-named", "$s/x", "$s/#", True)):
    _case("ForbiddenTopicHasADenyMatch", _label, _deny(_topic, _pattern, "reject"), not _hit)
    _case("AllowedNotDenied", _label, _deny(_topic, _pattern), _hit)
_case("AllowedNotDenied", "allowing-rule",
      _deny("a/b", "a/#").replace("ruleAction mroute:rejectAction", "ruleAction mroute:allowAction"), False)
_case("AllowedNotDenied", "other-broker", _deny("a/b", "a/#", more="ex:rule mroute:appliesTo ex:out . "), False)
_case("AllowedNotDenied", "its-broker", _deny("a/b", "a/#", more="ex:rule mroute:appliesTo ex:in . "))
_case("AllowedNotDenied", "rule-of-no-chain", _deny("a/b", "a/#").replace("ia:hasPart ex:rule", "ia:hasPart ex:x"),
      False)

for _label, _body, _fires in (
        ("both", "mroute:acknowledged true ; mroute:negativelyAcknowledged true", True),
        ("nack-ack", "mroute:unroutableAction mroute:nackUnroutable ; mroute:acknowledged true", True),
        ("nack-letter", "mroute:unroutableAction mroute:nackUnroutable ; mroute:deadLetterCount 1", True),
        ("drop-nack", "mroute:unroutableAction mroute:dropUnroutable ; mroute:negativelyAcknowledged true", True),
        ("drop-letter", "mroute:unroutableAction mroute:dropUnroutable ; mroute:deadLetterCount 1", True),
        ("dlq-two", "mroute:unroutableAction mroute:deadLetterUnroutable ; mroute:deadLetterCount 2", True),
        ("dlq-oversize", "mroute:unroutableAction mroute:deadLetterUnroutable ; mroute:acknowledged false ; "
                         "mroute:negativelyAcknowledged true ; mroute:deadLetterCount 1", False)):
    _case("UnroutedOutcomeFits", _label, _record(_body), _fires)

_case("UnroutedHasNoMatch", "matched",
      "ex:m mroute:recordedMatch ex:r . " + _record("mroute:unroutableAction mroute:dropUnroutable"))


def _under(pattern: str, source: str, **swap) -> str:
    text = _guarded(pattern, source, swap.get("extra", ""))
    return text.replace("ruleAction mroute:rejectAction", f"ruleAction mroute:{swap.get('action', 'reject')}Action")


_case("RouteUnderDeny", "covered", _under("a/#", "a/b"))
_case("RouteUnderDeny", "allowing-rule", _under("a/#", "a/b", action="allow"), False)
_case("RouteUnderDeny", "other-broker", _under("a/#", "a/b", extra="; mroute:appliesTo ex:out "), False)
_case("RouteUnderDeny", "dollar-plus", _under("+/x", "$s/x"), False)

_case("RouteLoop", "self", _self_loop("a/#", "a/1"))
_case("RouteLoop", "self-elsewhere", _self_loop("a/#", "a/1", "out"), False)
_case("RouteLoop", "self-dollar-hash", _self_loop("#", "$s/1"), False)
_case("RouteLoop", "self-dollar-plus", _self_loop("+/1", "$s/1"), False)
for _label, _first, _second, _fires in (
        ("pair", ("x/+", "y/1"), ("y/#", "x/2"), True),
        ("there", ("x/+", "y/1"), ("z/#", "x/2"), False),
        ("back", ("x/+", "y/1"), ("y/#", "z/2"), False),
        ("dollar-there", ("x/+", "$s/1"), ("+/1", "x/2"), False),
        ("dollar-back", ("+/1", "y/1"), ("y/#", "$s/1"), False),
        ("dollar-there-hash", ("x/+", "$s/1"), ("#", "x/2"), False),
        ("dollar-back-hash", ("#", "y/1"), ("y/#", "$s/1"), False)):
    _case("RouteLoop", _label, _two(("in", _first[0], "out", _first[1]), ("out", _second[0], "in", _second[1])), _fires)

for _wild in ("+", "#"):
    _case("WildcardInTargetTopic", _wild, _route(more=BOTH + f'ex:r mroute:targetTopic "t/{_wild}" . '))

_case("RuleShape", "no-type", "ex:rule a mroute:IngressRule ; mroute:ruleAction mroute:rejectAction .")
_case("RuleShape", "no-action", 'ex:rule a mroute:IngressRule ; mroute:ruleType "cooldown" .')
for _label, _more in (("two-types", 'mroute:ruleType "cooldown"'), ("two-actions", "mroute:ruleAction mroute:dropAction"),
                      ("two-limits", "mroute:maxPayloadBytes 1 , 2")):
    _case("RuleShape", _label, RULE + f"ex:rule {_more} .")
_case("RuleShape", "typo-type", RULE.replace("max_payload_bytes", "max_payload_byte"))
_case("RuleShape", "typo-action", RULE.replace("rejectAction", "rejctAction"))
_case("RuleShape", "string-action", RULE.replace("mroute:rejectAction", '"reject"'))
_case("RuleShape", "whole", RULE, False)

_case("FilterShape", "no-text", "ex:f a mroute:TopicFilter .")
_case("FilterShape", "two-texts", 'ex:f a mroute:TopicFilter ; mroute:filterText "a" , "b" .')

_M = "ex:m a mroute:TopicMessage "
_case("MessageShape", "no-topic", _M + ".")
_case("MessageShape", "two-topics", _M + '; mroute:topicName "a" , "b" .')
_case("MessageShape", "two-configurations", _M + '; mroute:topicName "a" ; mroute:offeredTo ex:a , ex:b .')
_case("MessageShape", "two-brokers", _M + '; mroute:topicName "a" ; mroute:receivedFrom ex:in , ex:out .')
_case("MessageShape", "two-screenings",
      MESSAGE + _screening("allow", None) + _screening("allow", None, name="t"))

_case("RecordShape", "no-message", "ex:d a mroute:DeliveryRecord .")
_case("RecordShape", "two-messages", _record("mroute:records ex:n"))
for _label, _body in (
        ("two-actions", "mroute:unroutableAction mroute:nackUnroutable , mroute:dropUnroutable"),
        ("typo", "mroute:unroutableAction mroute:dropUnroutble"), ("string", 'mroute:unroutableAction "drop"'),
        ("two-acks", "mroute:acknowledged true , false"),
        ("two-nacks", "mroute:negativelyAcknowledged true , false"), ("two-counts", "mroute:deadLetterCount 0 , 1")):
    _case("RecordShape", _label, _record(_body))

_case("BrokerShape", "two-names", 'ex:in mroute:brokerName "a" , "b" .')

_case("RefusalIsByAnApplyingRule", "in-chain", REFUSED, False)
_case("RefusalIsByAnApplyingRule", "other-chain", REFUSED.replace("ia:hasPart ex:rule", "ia:hasPart ex:x"))
_case("RefusalIsByAnApplyingRule", "no-configuration", REFUSED.replace("mroute:offeredTo ex:cfg ; ", ""))
_case("RefusalIsByAnApplyingRule", "other-broker", REFUSED + "ex:rule mroute:appliesTo ex:out .")
_case("RefusalIsByAnApplyingRule", "its-broker", REFUSED + "ex:rule mroute:appliesTo ex:in , ex:out .", False)
_case("RefusalIsByAnApplyingRule", "no-broker",
      REFUSED.replace("mroute:receivedFrom ex:in . ", ".") + "ex:rule mroute:appliesTo ex:in .")

_case("VerdictBelongsToItsScreening", "other-message",
      REFUSED.replace(_verdict(), _verdict(message="n")) + 'ex:n a mroute:TopicMessage ; mroute:topicName "c" .')
_case("VerdictBelongsToItsScreening", "shared", REFUSED + _screening(name="t"))

for _action in ("drop", "reject"):
    _case("RefusedIsNotRouted", f"{_action}-match", _screening(_action, None) + "ex:m mroute:recordedMatch ex:r .")
    _case("RefusedIsNotRouted", f"{_action}-unroutable",
          _screening(_action, None) + _record("mroute:unroutableAction mroute:nackUnroutable"))
    _case("RefusedIsNotRouted", f"{_action}-letter",
          _screening(_action, None) + _record("mroute:deadLetterCount 1"))
_case("RefusedIsNotRouted", "reject-acked", _screening("reject", None) + _record("mroute:acknowledged true"))
_case("RefusedIsNotRouted", "drop-nacked",
      _screening("drop", None) + _record("mroute:negativelyAcknowledged true"))
_case("RefusedIsNotRouted", "drop-acked", _screening("drop", None)
      + _record("mroute:acknowledged true ; mroute:negativelyAcknowledged false ; mroute:deadLetterCount 0"), False)
_case("RefusedIsNotRouted", "reject-nacked", _screening("reject", None)
      + _record("mroute:acknowledged false ; mroute:negativelyAcknowledged true"), False)
_case("RefusedIsNotRouted", "allow", _screening("allow", None) + "ex:m mroute:recordedMatch ex:r . "
      + _record("mroute:acknowledged true"), False)

_case("RecordedMatchFits", "fits", _matched(), False)
_case("RecordedMatchFits", "no-broker-named", _matched(received=None), False)
_case("RecordedMatchFits", "its-broker", _matched(more="ex:r mroute:sourceBroker ex:in . "), False)
_case("RecordedMatchFits", "other-broker", _matched(more="ex:r mroute:sourceBroker ex:out . "))
_case("RecordedMatchFits", "broker-unknown",
      _matched(more="ex:r mroute:sourceBroker ex:in . ", received=None))
_case("RecordedMatchFits", "other-config", _matched().replace("ex:cfg mroute:hasRoute", "ex:cfg2 mroute:hasRoute"))
_case("RecordedMatchFits", "no-config", _matched().replace(" ; mroute:offeredTo ex:cfg", ""))
for _label, _text, _topic in (("other-topic", "q/r", "a/b"), ("hash-inside", "a/#/b", "a/x"), ("hash-tail", "a#", "a#"),
                              ("plus-tail", "a+", "a+"), ("plus-head", "+a", "+a"), ("dollar-hash", "#", "$x"),
                              ("dollar-plus", "+/x", "$s/x")):
    _case("RecordedMatchFits", _label, _matched(_text, _topic))

for _label, _action, _fires in (("differs", "drop", True), ("same", "nack", False)):
    _case("RecordActionIsTheConfigurations", _label,
          CONFIG + MESSAGE + _record(f"mroute:unroutableAction mroute:{_action}Unroutable"), _fires)


def test_every_rule_has_a_clause_case():
    assert {RULES + p.values[0] for p in CLAUSES if p.values[2]} == ERRORS | WARNINGS


@pytest.mark.parametrize("rule, turtle, fires", CLAUSES)
def test_each_clause_of_each_rule(merged, rule_shapes, rule, turtle, fires):
    """Against this module's shapes alone and without mixing in the ontology, which is several times faster. The
    fixtures are validated the way `ocat check` does it."""
    data = rdfs_entail(Graph().parse(data=HEAD + turtle, format="turtle"), merged)
    _, results, _ = validate(data, shacl_graph=rule_shapes, inference="none", advanced=True, allow_warnings=True)
    assert (URIRef(RULES + rule) in set(results.objects(None, SH.sourceShape))) is fires
