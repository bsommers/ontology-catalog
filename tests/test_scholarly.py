import json
import re

import pytest
from rdflib import OWL, RDF, RDFS, Graph, Namespace, URIRef

from ontology_catalog.checks import rdfs_entail, shacl_report
from conftest import ROOT

SH = Namespace("http://www.w3.org/ns/shacl#")
SCH = Namespace("https://bsommers.github.io/ontology-catalog/tier3/scholarly#")
IA = Namespace("https://bsommers.github.io/ontology-catalog/tier2/information-asset#")
CCO = Namespace("https://www.commoncoreontologies.org/")
RULES = "https://bsommers.github.io/ontology-catalog/shapes/scholarly#"
SHAPES = ROOT / "shapes/scholarly.shacl.ttl"
FIXTURES = sorted((ROOT / "examples/fixtures/scholarly").glob("*.ttl"))
QUERIES = sorted((ROOT / "queries/scholarly").glob("*.rq"))
EXPECTED = json.loads((ROOT / "queries/scholarly/expected.json").read_text())
EXAMPLE = ROOT / "examples/tier4/reading-shelf.ttl"
WARNINGS = {RULES + n for n in ("NoIdentifier", "NoCredit", "WeakCredit", "DateMatchesArxiv", "LaterTarget",
                                "UncitedStatement", "UncheckedSource")}


def _declared_rules() -> set[str]:
    g = Graph().parse(SHAPES, format="turtle")
    rules = set(g.objects(None, SH.property))
    rules |= set(g.subjects(SH.sparql, None))
    return {str(r) for r in rules}


def _rule_of(path) -> str:
    first = path.read_text().splitlines()[0]
    assert first.startswith("# breaks: "), f"{path.name} does not name the rule it breaks"
    return RULES + first.removeprefix("# breaks: ").strip()


def _broken(results) -> set[str]:
    return {str(o) for o in results.objects(None, SH.sourceShape)}


def test_every_rule_has_a_fixture():
    assert {_rule_of(p) for p in FIXTURES} == _declared_rules()
    assert len(FIXTURES) == len(_declared_rules())


def test_the_warnings_are_these():
    g = Graph().parse(SHAPES, format="turtle")
    assert {str(s) for s in g.subjects(SH.severity, SH.Warning)} == WARNINGS


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
def test_fixture_breaks_its_rule_and_only_that(cat, merged, path):
    """Checked against every shapes file of the catalog, so a fixture cannot break another module's rule."""
    conforms, results, text = shacl_report(cat, Graph().parse(path, format="turtle"), merged)
    assert conforms == (_rule_of(path) in WARNINGS), text  # a warning is reported and does not fail
    assert _broken(results) == {_rule_of(path)}, text


def test_example_conforms_and_shows_only_the_warnings_it_means_to(cat, merged):
    conforms, results, text = shacl_report(cat, Graph().parse(EXAMPLE, format="turtle"), merged)
    assert conforms, text
    shown = ("NoIdentifier", "WeakCredit", "UncitedStatement", "UncheckedSource")
    assert _broken(results) == {RULES + n for n in shown}, text


@pytest.mark.parametrize("path", [EXAMPLE, *FIXTURES], ids=lambda p: p.stem)
def test_committed_data_is_invented(path):
    """Every address is under example.org, no arXiv style identifier has a real month, and no DOI."""
    text = path.read_text()
    prefixes = ("https://bsommers.github.io/", "http://www.w3.org/", "https://www.commoncoreontologies.org/")
    for address in re.findall(r"https?://[^\s<>\"]+", text):
        assert address.startswith(prefixes + ("https://example.org/",)), address
    for found in re.findall(r"(?<![\d.])(\d{4})\.\d{4,5}", text):
        assert found[2:] == "13", found
    assert not re.search(r"10\.\d{4,9}/", text)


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


def _declared(g: Graph, *types) -> set:
    return {s for t in types for s in g.subjects(RDF.type, t) if str(s).startswith(str(SCH))}


def test_example_uses_every_class_and_property(graphs, data):
    g = graphs["scholarly"]
    assert _declared(g, OWL.Class) <= set(data.objects(None, RDF.type))
    assert _declared(g, OWL.ObjectProperty, OWL.DatatypeProperty) <= set(data.predicates())


def test_the_classes_of_version_one(graphs):
    names = {str(c).removeprefix(str(SCH)) for c in _declared(graphs["scholarly"], OWL.Class)}
    assert names == {"Work", "Note", "Statement", "WorkKind", "ScholarlyIdentifier", "IdentifierScheme",
                     "AuthorCredit", "ReadingList", "Topic", "TopicAssignment", "WorkLink", "ReadingRecord",
                     "ReadingStatus", "LinkRelation", "LinkBasis"}


def test_a_work_is_content_and_not_a_managed_asset(graphs):
    g = graphs["scholarly"]
    assert set(g.objects(SCH.Work, RDFS.subClassOf)) == {CCO.ont00000958}
    assert set(g.objects(SCH.ReadingList, RDFS.subClassOf)) == {CCO.ont00000853}
    assert set(g.objects(SCH.ScholarlyIdentifier, RDFS.subClassOf)) == {CCO.ont00000649}
    assert not list(g.objects(SCH.publicationDate, RDFS.range))


@pytest.mark.parametrize("written, ok", [('"2026"', True), ('"2026-05"', True), ('"2026-05-31"', True),
                                         ('"2026-13"', False), ('"26"', False), ('"2026-5-1"', False),
                                         ('"2026-05-01T00:00:00Z"', False), ('"May 2026"', False)])
def test_the_three_written_forms_of_a_date(cat, merged, written, ok):
    turtle = (ROOT / "examples/fixtures/scholarly/date-with-slashes.ttl").read_text().replace('"2026/05"', written)
    turtle = turtle.replace('sch:inScheme sch:arxiv', 'sch:inScheme sch:openreview').replace('"2613.00001"', '"invented0001"')
    conforms, results, text = shacl_report(cat, Graph().parse(data=turtle, format="turtle"), merged)
    assert conforms is ok, text
    assert _broken(results) == (set() if ok else {RULES + "PublicationDateForm"}), text


HEAD = """
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix sch: <https://bsommers.github.io/ontology-catalog/tier3/scholarly#> .
@prefix ex: <https://example.org/t/> .
"""


def _ask(merged, stem: str, turtle: str) -> list[list]:
    data = rdfs_entail(Graph().parse(data=HEAD + turtle, format="turtle"), merged)
    return _rows(data, ROOT / f"queries/scholarly/{stem}.rq")


def test_unlabelled_works_and_lists_are_still_answered(merged):
    rows = _ask(merged, "cq4-works-on-several-lists", """
        ex:a a sch:ReadingList ; sch:listsWork ex:w . ex:b a sch:ReadingList ; sch:listsWork ex:w .
        ex:c a sch:ReadingList ; sch:listsWork ex:other .
    """)
    w, a, b = (f"https://example.org/t/{n}" for n in "wab")
    assert rows == [[w, a, None, None, w, a], [w, b, None, None, w, b]]


def test_a_note_without_identifier_is_not_listed_and_a_paper_without_title_is(merged):
    rows = _ask(merged, "cq3-works-without-identifier", "ex:n a sch:Note . ex:w a sch:Work .")
    assert rows == [["https://example.org/t/w", None, "https://example.org/t/w"]]


def test_a_topic_two_levels_down_is_on_the_asked_topic(merged):
    rows = _ask(merged, "cq1-works-on-a-topic", """
        ex:g a sch:Topic ; rdfs:label "Gardening" . ex:s a sch:Topic ; skos:broader ex:g .
        ex:c a sch:Topic ; skos:broader ex:s . ex:o a sch:Topic ; rdfs:label "Baking" .
        ex:1 a sch:TopicAssignment ; sch:assignedTopic ex:c ; sch:assignedWork ex:w ; sch:assignmentMethod "keyword" .
        ex:2 a sch:TopicAssignment ; sch:assignedTopic ex:o ; sch:assignedWork ex:x ; sch:assignmentMethod "keyword" .
    """)
    assert rows == [["https://example.org/t/w", "https://example.org/t/c", "keyword",
                     "https://example.org/t/w", "https://example.org/t/c"]]


def _nodes(rows: list[list], column: int) -> list[str]:
    return sorted(r[column].removeprefix("https://example.org/t/") for r in rows)


def test_works_and_topics_of_one_name_keep_their_rows_on_a_topic(merged):
    rows = _ask(merged, "cq1-works-on-a-topic", """
        ex:g a sch:Topic ; rdfs:label "Gardening"@en . ex:s a sch:Topic ; rdfs:label "Soil" ; skos:broader ex:g .
        ex:t a sch:Topic ; rdfs:label "Soil" ; skos:broader ex:g .
        ex:v rdfs:label "Twin" . ex:w rdfs:label "Twin" .
        ex:1 a sch:TopicAssignment ; sch:assignedTopic ex:s ; sch:assignedWork ex:v ; sch:assignmentMethod "keyword" .
        ex:2 a sch:TopicAssignment ; sch:assignedTopic ex:s ; sch:assignedWork ex:w ; sch:assignmentMethod "keyword" .
        ex:3 a sch:TopicAssignment ; sch:assignedTopic ex:t ; sch:assignedWork ex:w ; sch:assignmentMethod "keyword" .
    """)
    assert len(rows) == 3
    assert _nodes(rows, 3) == ["v", "w", "w"] and _nodes(rows, 4) == ["s", "s", "t"]


def test_notes_and_asked_works_of_one_name_keep_their_rows(merged):
    rows = _ask(merged, "cq2-notes-on-a-work", """
        ex:v a sch:Work ; rdfs:label "Compost heat in small heaps"@en .
        ex:w a sch:Work ; rdfs:label "Compost heat in small heaps" .
        ex:m a sch:Note ; rdfs:label "Notes" . ex:n a sch:Note ; rdfs:label "Notes" .
        ex:1 a sch:WorkLink ; sch:linkFrom ex:m ; sch:linkTo ex:v ; sch:hasLinkRelation sch:reportsOn ; sch:hasLinkBasis sch:asserted .
        ex:2 a sch:WorkLink ; sch:linkFrom ex:n ; sch:linkTo ex:v ; sch:hasLinkRelation sch:reportsOn ; sch:hasLinkBasis sch:asserted .
        ex:3 a sch:WorkLink ; sch:linkFrom ex:n ; sch:linkTo ex:w ; sch:hasLinkRelation sch:reportsOn ; sch:hasLinkBasis sch:asserted .
    """)
    assert len(rows) == 3
    assert _nodes(rows, 3) == ["m", "n", "n"] and _nodes(rows, 4) == ["v", "v", "w"]


def test_works_of_one_name_without_identifier_are_each_listed(merged):
    rows = _ask(merged, "cq3-works-without-identifier",
                'ex:v a sch:Work ; rdfs:label "Twin" . ex:w a sch:Work ; rdfs:label "Twin" .')
    assert _nodes(rows, 2) == ["v", "w"]


def test_works_and_lists_of_one_name_keep_their_rows(merged):
    rows = _ask(merged, "cq4-works-on-several-lists", """
        ex:v rdfs:label "Twin" . ex:w rdfs:label "Twin" .
        ex:a a sch:ReadingList ; rdfs:label "list" ; sch:listsWork ex:v , ex:w .
        ex:b a sch:ReadingList ; rdfs:label "list" ; sch:listsWork ex:v , ex:w .
    """)
    assert len(rows) == 4
    assert _nodes(rows, 4) == ["v", "v", "w", "w"] and _nodes(rows, 5) == ["a", "a", "b", "b"]


def test_statements_and_sources_of_one_text_keep_their_rows(merged):
    rows = _ask(merged, "cq5-unsupported-statements", """
        ex:v a sch:Work ; rdfs:label "Twin" . ex:w a sch:Work ; rdfs:label "Twin" .
        ex:s a sch:Statement ; rdfs:label "Same" ; sch:citesSource ex:v , ex:w .
        ex:t a sch:Statement ; rdfs:label "Same" ; sch:citesSource ex:v .
        ex:x a sch:Statement ; rdfs:label "Same" . ex:y a sch:Statement ; rdfs:label "Same" .
    """)
    assert len(rows) == 5
    assert _nodes(rows, 3) == ["s", "s", "t", "x", "y"]
    assert sorted((r[4] or "").removeprefix("https://example.org/t/") for r in rows) == ["", "", "v", "v", "w"]


@pytest.mark.parametrize("earlier, later, warns", [
    ('"2025"', '"2026-03"', True), ('"2025-11"', '"2026"', True), ('"2025"', '"2026"', True),
    ('"2026"', '"2026-03"', False), ('"2026-03"', '"2026"', False), ('"2026-03"', '"2025"', False),
    ('"2026-03-01"', '"2026-03-09"', False),
])
def test_a_date_of_a_year_alone_is_compared_by_year(cat, merged, earlier, later, warns):
    turtle = (ROOT / "examples/fixtures/scholarly/pointer-to-a-later-paper.ttl").read_text()
    turtle = turtle.replace('"2026-01"', earlier).replace('"2026-03-09"', later)
    conforms, results, text = shacl_report(cat, Graph().parse(data=turtle, format="turtle"), merged)
    assert conforms, text
    assert _broken(results) == ({RULES + "LaterTarget"} if warns else set()), text


@pytest.mark.parametrize("scheme, written, ok", [
    ("doi", "10.55555/invented.1", True), ("doi", "10.55555/Invented.1", False),
    ("isbn", "0000000000000", True), ("isbn", "000000000X", True), ("isbn", "000-0-000000-00-0", False),
    ("isbn", "000 0000000000", False), ("isbn", "00000000000", False),
])
def test_an_identifier_is_in_the_canonical_form(cat, merged, scheme, written, ok):
    turtle = (ROOT / "examples/fixtures/scholarly/arxiv-identifier-with-a-version.ttl").read_text()
    turtle, n = re.subn(r'ia:identifierText "[^"]*"', f'ia:identifierText "{written}"', turtle)
    assert n == 1
    turtle = turtle.replace("sch:inScheme sch:arxiv", f"sch:inScheme sch:{scheme}")
    conforms, results, text = shacl_report(cat, Graph().parse(data=turtle, format="turtle"), merged)
    assert conforms is ok, text
    assert _broken(results) == (set() if ok else {RULES + "IdentifierForm"}), text


def test_the_date_rule_says_it_checks_the_written_form_only():
    g = Graph().parse(SHAPES, format="turtle")
    message = str(g.value(URIRef(RULES + "PublicationDateForm"), SH.message))
    assert "written form only" in message


def test_citing_a_source_is_not_being_about_it(graphs):
    assert not list(graphs["scholarly"].objects(SCH.citesSource, RDFS.subPropertyOf))


def test_the_example_answers_with_a_link_read_from_a_reference_list(data):
    rows = _rows(data, ROOT / "queries/scholarly/cq2-notes-on-a-work.rq")
    assert ("cites", "referenceList") in {(r[1], r[2]) for r in rows}
