import json

import pytest
from rdflib import OWL, RDF, RDFS, Graph, Namespace, URIRef

from ontology_catalog.checks import rdfs_entail, shacl_report
from conftest import ROOT

SH = Namespace("http://www.w3.org/ns/shacl#")
CA = Namespace("https://bsommers.github.io/ontology-catalog/tier3/control-assurance#")
ASSESS = Namespace("https://bsommers.github.io/ontology-catalog/tier2/assessment#")
RULES = "https://bsommers.github.io/ontology-catalog/shapes/control-assurance#"
SHAPES = ROOT / "shapes/control-assurance.shacl.ttl"
FIXTURES = sorted((ROOT / "examples/fixtures/control-assurance").glob("*.ttl"))
QUERIES = sorted((ROOT / "queries/control-assurance").glob("*.rq"))
EXPECTED = json.loads((ROOT / "queries/control-assurance/expected.json").read_text())
EXAMPLE = ROOT / "examples/tier4/control-review.ttl"
WARNINGS = {RULES + "OverlaysAgree"}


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
    assert conforms == (_rule_of(path) in WARNINGS), text  # a warning is reported and does not fail
    assert {str(o) for o in results.objects(None, SH.sourceShape)} == {_rule_of(path)}, text


def test_example_conforms_with_no_result_at_all(cat, merged):
    conforms, results, text = shacl_report(cat, Graph().parse(EXAMPLE, format="turtle"), merged)
    assert conforms and not list(results.objects(None, SH.result)), text


@pytest.fixture(scope="module")
def data(merged) -> Graph:
    return rdfs_entail(Graph().parse(EXAMPLE, format="turtle"), merged)


def test_every_competency_question_has_a_query():
    assert [p.stem for p in QUERIES] == sorted(EXPECTED)
    assert len(QUERIES) == 5


def _rows(graph: Graph, path) -> list[list]:
    return [[None if v is None else str(v) for v in row] for row in graph.query(path.read_text())]


@pytest.mark.parametrize("path", QUERIES, ids=lambda p: p.stem)
def test_competency_question(data, path):
    assert _rows(data, path) == EXPECTED[path.stem]


def test_example_uses_every_class_and_property(graphs, data):
    g = graphs["control-assurance"]
    classes = {s for s in g.subjects(RDF.type, OWL.Class) if str(s).startswith(str(CA))}
    assert classes <= set(data.objects(None, RDF.type))
    properties = {s for t in (OWL.ObjectProperty, OWL.DatatypeProperty) for s in g.subjects(RDF.type, t)
                  if str(s).startswith(str(CA))}
    assert properties <= set(data.predicates())


def test_controls_verdicts_and_reviews_are_assessment_terms(graphs):
    g = graphs["control-assurance"]
    assert (CA.Control, RDFS.subClassOf, ASSESS.Criterion) in g
    assert (CA.ControlFamily, RDFS.subClassOf, ASSESS.CriterionSet) in g
    assert (CA.MappingReview, RDFS.subClassOf, ASSESS.ActOfAssessment) in g
    assert (CA.RemediationItem, RDFS.subClassOf, ASSESS.Suppression) not in g


@pytest.mark.parametrize("name", ["Overlay", "ControlCatalog"])
def test_a_set_whose_parts_are_not_criteria_is_not_a_criterion_set(graphs, name):
    """An overlay holds tailoring rules and a catalog holds families."""
    parents = set(graphs["control-assurance"].objects(CA[name], RDFS.subClassOf))
    assert parents == {URIRef("https://www.commoncoreontologies.org/ont00000965")}


def test_module_is_small(cat, graphs):
    classes = [s for s in graphs["control-assurance"].subjects(RDF.type, OWL.Class)
               if str(s).startswith(cat.prefixes["ca"])]
    assert 10 <= len(classes) <= 20


# The queries on data unlike the example.

HEAD = """
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix cco: <https://www.commoncoreontologies.org/> .
@prefix ia: <https://bsommers.github.io/ontology-catalog/tier2/information-asset#> .
@prefix sd: <https://bsommers.github.io/ontology-catalog/tier2/software-development#> .
@prefix assess: <https://bsommers.github.io/ontology-catalog/tier2/assessment#> .
@prefix ca: <https://bsommers.github.io/ontology-catalog/tier3/control-assurance#> .
@prefix ex: <https://example.org/t/> .
ex:ledger a sd:Software ; rdfs:label "Harbor Ledger" .
ex:other a sd:Software ; rdfs:label "another system" .
ex:ac-7 a ca:Control ; ca:controlId "AC-7" .
ex:ac-8 a ca:Control ; ca:controlId "AC-8" .
ex:ann a cco:ont00001262 ; rdfs:label "Ann" .
ex:bo a cco:ont00001262 ; rdfs:label "Bo" .
ex:tool a sd:Software ; rdfs:label "a checker" .
"""


def _ask(merged, stem: str, turtle: str) -> list[list]:
    data = rdfs_entail(Graph().parse(data=HEAD + turtle, format="turtle"), merged)
    return _rows(data, ROOT / f"queries/control-assurance/{stem}.rq")


SELECTIONS = """
    ex:base a ca:Baseline ; rdfs:label "base" ; ia:hasPart ex:ac-7 .
    ex:more a ca:Baseline ; rdfs:label "more" ; ia:hasPart ex:ac-7 , ex:ac-8 .
    ex:empty a ca:Overlay ; rdfs:label "empty overlay" .
    ex:s1 a ca:ControlSelection ; ca:selectionFor ex:ledger ; ca:selectsBaseline ex:base ; ca:selectsOverlay ex:empty .
    ex:s2 a ca:ControlSelection ; ca:selectionFor ex:other ; ca:selectsBaseline ex:more .
"""


def test_applicable_controls_are_those_of_the_asked_system_and_need_no_title(merged):
    rows = _ask(merged, "cq1-applicable-controls", SELECTIONS)
    assert rows == [["AC-7", None, "base", "baseline", None]]


def test_a_gap_is_per_system_and_listed_once(merged):
    """Two sources select one control, and another system's claim does not close the gap."""
    rows = _ask(merged, "cq2-unaddressed-controls", SELECTIONS + """
        ex:o a ca:Overlay ; rdfs:label "extra" ; ca:hasRule ex:r .
        ex:r a ca:TailoringRule ; ca:tailors ex:ac-7 .
        ex:s1 ca:selectsOverlay ex:o .
        ex:claim a ca:ImplementationClaim ; ca:aboutControl ex:ac-7 ; ca:concernsSubject ex:other .
    """)
    assert rows == [["AC-7", None]]


def test_a_person_only_control_judged_by_software_or_by_nobody_is_shown(merged):
    rows = _ask(merged, "cq3-person-only", """
        ex:p a ca:HumanAssessmentRequirement ; ca:restrictsControl ex:ac-7 , ex:ac-8 .
        ex:q a ca:HumanAssessmentRequirement ; ca:restrictsControl ex:ac-7 .
        ex:v1 a assess:Verdict ; assess:hasSubject ex:ledger ; assess:againstCriterion ex:ac-7 ; assess:hasValue assess:met .
        ex:v2 a assess:Verdict ; assess:hasSubject ex:ledger ; assess:againstCriterion ex:ac-8 ; assess:hasValue assess:met .
        ex:v3 a assess:Verdict ; assess:hasSubject ex:other ; assess:againstCriterion ex:ac-8 ; assess:hasValue assess:notMet .
        ex:run a assess:Assessment , sd:SoftwareExecution ; sd:executesSoftware ex:tool ; cco:ont00001986 ex:v1 , ex:v3 .
    """)
    assert rows == [["AC-7", "Harbor Ledger", "a checker", "not a person"],
                    ["AC-8", "Harbor Ledger", None, "not a person"]]


def test_two_verdicts_at_the_latest_time_are_both_latest(merged):
    """Times in different zones are compared as times; a start stands in for a missing end."""
    rows = _ask(merged, "cq4-verdict-history", """
        ex:v1 a assess:Verdict ; assess:hasSubject ex:ledger ; assess:againstCriterion ex:ac-7 ; assess:hasValue assess:met .
        ex:v2 a assess:Verdict ; assess:hasSubject ex:ledger ; assess:againstCriterion ex:ac-7 ; assess:hasValue assess:notMet .
        ex:v3 a assess:Verdict ; assess:hasSubject ex:ledger ; assess:againstCriterion ex:ac-7 ; assess:hasValue assess:partlyMet .
        ex:v4 a assess:Verdict ; assess:hasSubject ex:other ; assess:againstCriterion ex:ac-7 ; assess:hasValue assess:met .
        ex:a1 a assess:ActOfAssessment ; cco:ont00001833 ex:ann ; cco:ont00001986 ex:v1 ;
            assess:endedAt "2026-05-01T12:00:00Z"^^xsd:dateTime .
        ex:a2 a assess:ActOfAssessment ; cco:ont00001833 ex:bo ; cco:ont00001986 ex:v2 ;
            assess:startedAt "2026-05-01T14:00:00+02:00"^^xsd:dateTime .
        ex:a3 a assess:ActOfAssessment ; cco:ont00001833 ex:bo ; cco:ont00001986 ex:v3 ;
            assess:endedAt "2026-04-01T12:00:00Z"^^xsd:dateTime .
        ex:a4 a assess:ActOfAssessment ; cco:ont00001833 ex:ann ; cco:ont00001986 ex:v4 ;
            assess:endedAt "2026-12-01T12:00:00Z"^^xsd:dateTime .
    """)
    assert [[r[2], r[3], r[5]] for r in rows] == [["partly met", "Bo", "earlier"],
                                                 ["met", "Ann", "latest"],
                                                 ["not met", "Bo", "latest"]]


def test_every_way_a_second_review_can_fail_is_named(merged):
    def m(name, to, extra):
        return f"""ex:{name} a ca:RequirementMapping ; ca:mapsFrom ex:ac-7 ; ca:mapsTo ex:{to} ;
            ca:hasPredicate ca:equal ; ca:requiresDualReview true ; ca:authoredBy ex:bo {extra} .\n"""
    rows = _ask(merged, "cq5-second-review", """
        ex:by-ann a ca:MappingReview ; cco:ont00001833 ex:ann ; ca:hasDecision ca:accept .
        ex:again-ann a ca:MappingReview ; cco:ont00001833 ex:ann ; ca:hasDecision ca:accept .
        ex:by-bo a ca:MappingReview ; cco:ont00001833 ex:bo ; ca:hasDecision ca:accept .
        ex:ac-1 a ca:Control ; ca:controlId "AC-1" . ex:ac-2 a ca:Control ; ca:controlId "AC-2" .
        ex:ac-3 a ca:Control ; ca:controlId "AC-3" . ex:ac-4 a ca:Control ; ca:controlId "AC-4" .
    """ + m("m1", "ac-1", "") + m("m2", "ac-2", "; ca:firstReview ex:by-ann")
        + m("m3", "ac-3", "; ca:firstReview ex:by-ann ; ca:secondReview ex:again-ann")
        + m("m4", "ac-4", "; ca:firstReview ex:by-ann ; ca:secondReview ex:by-bo")
        + """ex:m5 a ca:RequirementMapping ; ca:mapsFrom ex:ac-7 ; ca:mapsTo ex:ac-8 ;
            ca:hasPredicate ca:relatedOnly ; ca:requiresDualReview true .""")
    assert [[r[2], r[5]] for r in rows] == [["AC-1", "no first review"],
                                            ["AC-2", "no second review"],
                                            ["AC-3", "second reviewer is the first"],
                                            ["AC-4", "second reviewer is the author"]]


def test_a_person_only_verdict_on_an_unlabelled_subject_is_shown(merged):
    rows = _ask(merged, "cq3-person-only", """
        ex:p a ca:HumanAssessmentRequirement ; ca:restrictsControl ex:ac-7 .
        ex:v a assess:Verdict ; assess:hasSubject ex:nameless ; assess:againstCriterion ex:ac-7 ; assess:hasValue assess:met .
    """)
    assert rows == [["AC-7", "https://example.org/t/nameless", None, "not a person"]]


def test_an_unlabelled_baseline_or_overlay_still_selects_its_controls(merged):
    rows = _ask(merged, "cq1-applicable-controls", """
        ex:base a ca:Baseline ; ia:hasPart ex:ac-7 .
        ex:o a ca:Overlay ; ca:hasRule ex:r .
        ex:r a ca:TailoringRule ; ca:tailors ex:ac-8 .
        ex:s a ca:ControlSelection ; ca:selectionFor ex:ledger ; ca:selectsBaseline ex:base ; ca:selectsOverlay ex:o .
    """)
    assert rows == [["AC-7", None, "https://example.org/t/base", "baseline", None],
                    ["AC-8", None, "https://example.org/t/o", "overlay", None]]


def test_the_same_identifier_in_two_catalogs_is_told_apart(merged):
    rows = _ask(merged, "cq4-verdict-history", """
        ex:one a ca:ControlCatalog ; rdfs:label "first list" ; ia:hasPart ex:f1 .
        ex:f1 a ca:ControlFamily ; ia:hasPart ex:ac-7 .
        ex:two a ca:ControlCatalog ; ia:hasPart ex:f2 .
        ex:f2 a ca:ControlFamily ; ia:hasPart ex:ac-7b .
        ex:ac-7b a ca:Control ; ca:controlId "AC-7" .
        ex:v1 a assess:Verdict ; assess:hasSubject ex:ledger ; assess:againstCriterion ex:ac-7 ; assess:hasValue assess:met .
        ex:v2 a assess:Verdict ; assess:hasSubject ex:ledger ; assess:againstCriterion ex:ac-7b ; assess:hasValue assess:notMet .
        ex:a1 a assess:ActOfAssessment ; cco:ont00001986 ex:v1 ; assess:endedAt "2026-05-01T12:00:00Z"^^xsd:dateTime .
        ex:a2 a assess:ActOfAssessment ; cco:ont00001986 ex:v2 ; assess:endedAt "2026-04-01T12:00:00Z"^^xsd:dateTime .
    """)
    assert [[r[0], r[2], r[5]] for r in rows] == [["first list", "met", "latest"],
                                                  ["https://example.org/t/two", "not met", "latest"]]


def test_one_verdict_given_by_two_assessments_is_told_apart(merged):
    rows = _ask(merged, "cq4-verdict-history", """
        ex:v a assess:Verdict ; assess:hasSubject ex:ledger ; assess:againstCriterion ex:ac-7 ; assess:hasValue assess:met .
        ex:a1 a assess:ActOfAssessment ; rdfs:label "spring review" ; cco:ont00001986 ex:v .
        ex:a2 a assess:ActOfAssessment ; cco:ont00001986 ex:v .
    """)
    assert sorted(r[4] for r in rows) == ["https://example.org/t/a2", "spring review"]


def test_a_reviewer_who_is_no_person_or_does_not_accept_is_named(merged):
    def m(to, first, second):
        return f"""ex:m{to} a ca:RequirementMapping ; ca:mapsFrom ex:ac-7 ; ca:mapsTo ex:c{to} ;
            ca:hasPredicate ca:equal ; ca:requiresDualReview true ; ca:firstReview ex:{first} ; ca:secondReview ex:{second} .
            ex:c{to} a ca:Control ; ca:controlId "AC-{to}" .\n"""
    rows = _ask(merged, "cq5-second-review", """
        ex:firm a cco:ont00001180 ; rdfs:label "a firm" .
        ex:ann-yes a ca:MappingReview ; cco:ont00001833 ex:ann ; ca:hasDecision ca:accept .
        ex:ann-no a ca:MappingReview ; cco:ont00001833 ex:ann ; ca:hasDecision ca:reject .
        ex:bo-yes a ca:MappingReview ; cco:ont00001833 ex:bo ; ca:hasDecision ca:accept .
        ex:bo-no a ca:MappingReview ; cco:ont00001833 ex:bo ; ca:hasDecision ca:reject .
        ex:bo-open a ca:MappingReview ; cco:ont00001833 ex:bo .
        ex:ann-open a ca:MappingReview ; cco:ont00001833 ex:ann .
        ex:firm-yes a ca:MappingReview ; cco:ont00001833 ex:firm ; ca:hasDecision ca:accept .
    """ + m(1, "ann-yes", "firm-yes") + m(2, "firm-yes", "bo-yes") + m(3, "ann-yes", "bo-no")
        + m(4, "ann-no", "bo-yes") + m(5, "ann-yes", "bo-open") + m(6, "ann-open", "bo-yes"))
    assert [[r[1 + 1], r[5]] for r in rows] == [["AC-1", "second reviewer is not a person"],
                                                ["AC-2", "first reviewer is not a person"],
                                                ["AC-3", "second review rejects"],
                                                ["AC-4", "first review rejects"],
                                                ["AC-5", "second review has no decision"],
                                                ["AC-6", "first review has no decision"]]


@pytest.mark.parametrize("first, second, broken", [
    ("reject", None, {"AcceptedMappingReviewed"}),
    ("accept", "reject", {"SecondReviewer"}),
    ("reject", "accept", {"SecondReviewer"}),
])
def test_a_rejecting_review_does_not_count(cat, merged, first, second, broken):
    reviews = f"""ex:m a ca:RequirementMapping ; ca:mapsFrom ex:ac-7 ; ca:mapsTo ex:ac-8 ; ca:hasPredicate ca:equal ;
            ca:firstReview ex:one .
        ex:one a ca:MappingReview ; cco:ont00001833 ex:ann ; ca:rationale "read" ; ca:hasDecision ca:{first} .\n"""
    if second:
        reviews += f"""ex:m ca:requiresDualReview true ; ca:secondReview ex:two .
        ex:two a ca:MappingReview ; cco:ont00001833 ex:bo ; ca:rationale "read" ; ca:hasDecision ca:{second} ."""
    family = 'ex:f a ca:ControlFamily ; ca:familyCode "AC" ; ia:hasPart ex:ac-7 , ex:ac-8 .\n'
    _, results, text = shacl_report(cat, Graph().parse(data=HEAD + family + reviews, format="turtle"), merged)
    assert {str(o).removeprefix(RULES) for o in results.objects(None, SH.sourceShape)} == broken, text
