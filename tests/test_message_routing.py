"""The message-routing module: its placements, rules, example and queries."""
import pytest
from rdflib import OWL, RDF, RDFS, Namespace
from rdflib.collection import Collection

from ontology_catalog import checks

MR = Namespace("https://bsommers.github.io/ontology-catalog/tier3/message-routing#")
ASSESS = Namespace("https://bsommers.github.io/ontology-catalog/tier2/assessment#")
CCO = Namespace("https://www.commoncoreontologies.org/")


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
