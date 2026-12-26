import json

import pytest
from rdflib import OWL, RDF, RDFS, Graph, Namespace

from ontology_catalog.checks import rdfs_entail, shacl_report
from conftest import ROOT

SH = Namespace("http://www.w3.org/ns/shacl#")
CW = Namespace("https://bsommers.github.io/ontology-catalog/tier3/code-weakness#")
ASSESS = Namespace("https://bsommers.github.io/ontology-catalog/tier2/assessment#")
RULES = "https://bsommers.github.io/ontology-catalog/shapes/code-weakness#"
SHAPES = ROOT / "shapes/code-weakness.shacl.ttl"
FIXTURES = sorted((ROOT / "examples/fixtures/code-weakness").glob("*.ttl"))
QUERIES = sorted((ROOT / "queries/code-weakness").glob("*.rq"))
EXPECTED = json.loads((ROOT / "queries/code-weakness/expected.json").read_text())
EXAMPLE = ROOT / "examples/tier4/weakness-scans.ttl"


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
    assert len(QUERIES) == 5


@pytest.mark.parametrize("path", QUERIES, ids=lambda p: p.stem)
def test_competency_question(data, path):
    rows = [[None if v is None else str(v) for v in row] for row in data.query(path.read_text())]
    assert rows == EXPECTED[path.stem]


def test_example_shows_every_outcome_and_every_state(data):
    """The example is the pattern other data follows, so it has to show all the answers."""
    def column(name, i):
        return {row[i] for row in EXPECTED[name]}
    assert column("cq4-declared-and-missed", 4) == {"found", "missed", "flagged though safe", "clean, as labelled"}
    assert column("cq5-since-baseline", 1) == {"new", "still there", "gone"}
    assert column("cq1-scan-report", 6) == {"as reported", "mapped"}


def test_example_uses_every_class_and_property(graphs, data):
    g = graphs["code-weakness"]
    classes = {s for s in g.subjects(RDF.type, OWL.Class) if str(s).startswith(str(CW))}
    assert classes <= set(data.objects(None, RDF.type))
    properties = {s for t in (OWL.ObjectProperty, OWL.DatatypeProperty) for s in g.subjects(RDF.type, t)
                  if str(s).startswith(str(CW))}
    assert properties <= set(data.predicates())


def test_a_mapped_rating_names_the_rating_it_came_from(data):
    """A value on the five-level scale that a detector did not state is marked as mapped."""
    five = set(data.subjects(ASSESS.onScale, ASSESS.fiveLevelScale)) & set(data.objects(None, ASSESS.hasSeverity))
    assert five and all(data.value(r, ASSESS.derivedFrom) is not None for r in five)


def test_result_levels_are_ranked_least_serious_first(graphs):
    g = graphs["code-weakness"]
    ranks = {str(s).removeprefix(str(CW)): int(g.value(s, ASSESS.levelRank))
             for s in g.subjects(ASSESS.onScale, CW.resultLevelScale)}
    assert ranks == {"noneLevel": 0, "noteLevel": 1, "warningLevel": 2, "errorLevel": 3}


def test_findings_rules_and_scans_are_assessment_terms(graphs):
    """The module adds no finding, criterion or assessment of its own kind."""
    g = graphs["code-weakness"]
    assert (CW.WeaknessFinding, RDFS.subClassOf, ASSESS.Finding) in g
    assert (CW.DetectionRule, RDFS.subClassOf, ASSESS.Criterion) in g
    assert (CW.WeaknessScan, RDFS.subClassOf, ASSESS.Assessment) in g
    assert (CW.hasCodeFlow, RDFS.subPropertyOf, ASSESS.hasEvidence) in g


def test_module_is_small(cat, graphs):
    classes = [s for s in graphs["code-weakness"].subjects(RDF.type, OWL.Class)
               if str(s).startswith(cat.prefixes["cw"])]
    assert 10 <= len(classes) <= 20


# The queries on data unlike the example. A second reader found each of these giving a wrong answer.

HEAD = """
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix cco: <https://www.commoncoreontologies.org/> .
@prefix ia: <https://bsommers.github.io/ontology-catalog/tier2/information-asset#> .
@prefix sd: <https://bsommers.github.io/ontology-catalog/tier2/software-development#> .
@prefix assess: <https://bsommers.github.io/ontology-catalog/tier2/assessment#> .
@prefix cw: <https://bsommers.github.io/ontology-catalog/tier3/code-weakness#> .
@prefix ex: <https://example.org/t/> .
"""
EX = "https://example.org/t/"


def _ask(merged, stem: str, turtle: str) -> list[list]:
    data = rdfs_entail(Graph().parse(data=HEAD + turtle, format="turtle"), merged)
    query = (ROOT / f"queries/code-weakness/{stem}.rq").read_text()
    return [[None if v is None else str(v) for v in row] for row in data.query(query)]


def test_scan_report_lists_a_finding_about_a_whole_file(merged):
    """A finding may be about a file with no line; the importer writes such findings."""
    rows = _ask(merged, "cq1-scan-report", """
        ex:scan a cw:WeaknessScan ; rdfs:label "alphascan run 2" ; cco:ont00001986 ex:f1 , ex:f2 .
        ex:f1 a cw:WeaknessFinding ; rdfs:label "a key is kept in the file" ; assess:hasSubject ex:keys .
        ex:f2 a cw:WeaknessFinding ; rdfs:label "a key is printed" ; assess:hasSubject ex:keys-7 .
        ex:keys a ia:DigitalFile ; rdfs:label "app/keys.py" .
        ex:keys-7 a cw:CodeRegion ; rdfs:label "app/keys.py line 7" ; cw:inFile ex:keys ; cw:startLine 7 .
    """)
    assert rows == [["app/keys.py", None, None, None, None, None, None],
                    ["app/keys.py", "7", None, None, None, None, None]]


SAME_DEFECT = """
    ex:alpha a cw:Detector ; rdfs:label "alphascan" .
    ex:beta a cw:Detector ; rdfs:label "betascan" .
    ex:sql a cw:WeaknessType ; cw:weaknessId "CWE-89" .
    ex:orders a ia:DigitalFile ; rdfs:label "app/orders.py" .
    ex:r42 a cw:CodeRegion ; cw:inFile ex:orders ; cw:startLine 42 .
    ex:r42-45 a cw:CodeRegion ; cw:inFile ex:orders ; cw:startLine 42 ; cw:endLine 45 .
    ex:r44 a cw:CodeRegion ; cw:inFile ex:orders ; cw:startLine 44 .
    ex:beta-run a cw:WeaknessScan ; sd:executesSoftware ex:beta ; cco:ont00001986 ex:g .
    ex:g a cw:WeaknessFinding ; rdfs:label "two" ; cw:ofWeaknessType ex:sql ; assess:hasSubject ex:r44 .
"""


def test_same_defect_gives_one_row_when_two_places_start_on_one_line(merged):
    rows = _ask(merged, "cq2-same-defect", SAME_DEFECT + """
        ex:alpha-run a cw:WeaknessScan ; sd:executesSoftware ex:alpha ; cco:ont00001986 ex:f .
        ex:f a cw:WeaknessFinding ; rdfs:label "one" ; cw:ofWeaknessType ex:sql ; assess:hasSubject ex:r42 , ex:r42-45 .
    """)
    assert rows == [["app/orders.py", "alphascan", "one", "42", "betascan", "two", "44"]]


def test_same_defect_keeps_two_findings_that_read_alike(merged):
    rows = _ask(merged, "cq2-same-defect", SAME_DEFECT + """
        ex:alpha-run-1 a cw:WeaknessScan ; sd:executesSoftware ex:alpha ; cco:ont00001986 ex:f1 .
        ex:alpha-run-2 a cw:WeaknessScan ; sd:executesSoftware ex:alpha ; cco:ont00001986 ex:f2 .
        ex:f1 a cw:WeaknessFinding ; rdfs:label "one" ; cw:ofWeaknessType ex:sql ; assess:hasSubject ex:r42 .
        ex:f2 a cw:WeaknessFinding ; rdfs:label "one" ; cw:ofWeaknessType ex:sql ; assess:hasSubject ex:r42 .
    """)
    assert rows == [["app/orders.py", "alphascan", "one", "42", "betascan", "two", "44"]] * 2


def test_flow_steps_keeps_a_step_with_no_words_and_tells_two_flows_apart(merged):
    """The importer writes no label for a step the tool gave no message for."""
    rows = _ask(merged, "cq3-flow-steps", """
        ex:f a cw:WeaknessFinding ; rdfs:label "request data reaches a query" ; cw:hasCodeFlow ex:flow-a , ex:flow-b .
        ex:orders a ia:DigitalFile ; rdfs:label "app/orders.py" .
        ex:r12 a cw:CodeRegion ; cw:inFile ex:orders ; cw:startLine 12 .
        ex:r20 a cw:CodeRegion ; cw:inFile ex:orders ; cw:startLine 20 .
        ex:r43 a cw:CodeRegion ; cw:inFile ex:orders ; cw:startLine 43 .
        ex:flow-a a cw:CodeFlow ; cw:hasStep ex:a0 , ex:a1 .
        ex:flow-b a cw:CodeFlow ; cw:hasStep ex:b0 , ex:b1 .
        ex:a0 a cw:FlowStep ; cw:stepIndex 0 ; cw:atRegion ex:r12 .
        ex:a1 a cw:FlowStep ; cw:stepIndex 1 ; cw:atRegion ex:r43 ; rdfs:label "the query is run" .
        ex:b0 a cw:FlowStep ; cw:stepIndex 0 ; cw:atRegion ex:r20 .
        ex:b1 a cw:FlowStep ; cw:stepIndex 1 ; cw:atRegion ex:r43 .
    """)
    assert rows == [[EX + "flow-a", "0", "app/orders.py", "12", None],
                    [EX + "flow-a", "1", "app/orders.py", "43", "the query is run"],
                    [EX + "flow-b", "0", "app/orders.py", "20", None],
                    [EX + "flow-b", "1", "app/orders.py", "43", None]]


def test_declared_and_missed_answers_for_each_scan_and_says_each_thing_once(merged):
    """Two scans of one sample may differ, and two claims may cover one weakness type."""
    rows = _ask(merged, "cq4-declared-and-missed", """
        ex:alpha a cw:Detector ; rdfs:label "alphascan" .
        ex:sql a cw:WeaknessType ; cw:weaknessId "CWE-89" .
        ex:python a sd:ProgrammingLanguage ; rdfs:label "Python" .
        ex:claim-any a cw:DeclaredCapability ; cw:capabilityOf ex:alpha ; cw:ofWeaknessType ex:sql .
        ex:claim-python a cw:DeclaredCapability ; cw:capabilityOf ex:alpha ; cw:ofWeaknessType ex:sql ;
            cw:forLanguage ex:python .
        ex:sample a ia:DigitalFile ; rdfs:label "samples/query_built.py" ; sd:writtenIn ex:python .
        ex:label a cw:GroundTruthLabel ; cw:labels ex:sample ; cw:ofWeaknessType ex:sql ; cw:isVulnerable true .
        ex:run-a a cw:WeaknessScan ; rdfs:label "run a" ; sd:executesSoftware ex:alpha ; cw:examinesFile ex:sample ;
            cco:ont00001986 ex:f .
        ex:run-b a cw:WeaknessScan ; rdfs:label "run b" ; sd:executesSoftware ex:alpha ; cw:examinesFile ex:sample .
        ex:f a cw:WeaknessFinding ; cw:ofWeaknessType ex:sql ; assess:hasSubject ex:sample .
    """)
    assert rows == [["alphascan", "CWE-89", "samples/query_built.py", "run a", "found"],
                    ["alphascan", "CWE-89", "samples/query_built.py", "run b", "missed"]]


def test_since_baseline_matches_findings_not_single_fingerprints(merged):
    """One shared fingerprint makes two findings the same one, and each finding has one state."""
    rows = _ask(merged, "cq5-since-baseline", """
        ex:monday a cw:WeaknessScan ; rdfs:label "monday" ; cco:ont00001986 ex:o1 , ex:o2 .
        ex:tuesday a cw:WeaknessScan ; rdfs:label "tuesday" ; cw:hasBaseline ex:monday ;
            cco:ont00001986 ex:n1 , ex:n2 , ex:n3 , ex:n4 .
        ex:o1 a cw:WeaknessFinding ; rdfs:label "moved" ; cw:hasFingerprint ex:hash-1 , ex:context-2 .
        ex:n1 a cw:WeaknessFinding ; rdfs:label "moved" ; cw:hasFingerprint ex:hash-1 , ex:context-9 .
        ex:o2 a cw:WeaknessFinding ; rdfs:label "fixed" ; cw:hasFingerprint ex:hash-5 , ex:context-5 .
        ex:n2 a cw:WeaknessFinding ; rdfs:label "same words" ; cw:hasFingerprint ex:hash-7 .
        ex:n3 a cw:WeaknessFinding ; rdfs:label "same words" ; cw:hasFingerprint ex:hash-8 .
        ex:n4 a cw:WeaknessFinding ; rdfs:label "no fingerprint, so no answer" .
        ex:hash-1 a cw:Fingerprint ; ia:identifierText "1" ; cw:fingerprintAlgorithm "partial/hash" .
        ex:hash-5 a cw:Fingerprint ; ia:identifierText "5" ; cw:fingerprintAlgorithm "partial/hash" .
        ex:hash-7 a cw:Fingerprint ; ia:identifierText "7" ; cw:fingerprintAlgorithm "partial/hash" .
        ex:hash-8 a cw:Fingerprint ; ia:identifierText "8" ; cw:fingerprintAlgorithm "partial/hash" .
        ex:context-2 a cw:Fingerprint ; ia:identifierText "2" ; cw:fingerprintAlgorithm "partial/context" .
        ex:context-5 a cw:Fingerprint ; ia:identifierText "5" ; cw:fingerprintAlgorithm "partial/context" .
        ex:context-9 a cw:Fingerprint ; ia:identifierText "9" ; cw:fingerprintAlgorithm "partial/context" .
    """)
    assert rows == [["tuesday", "gone", "fixed", EX + "o2"],
                    ["tuesday", "new", "same words", EX + "n2"],
                    ["tuesday", "new", "same words", EX + "n3"],
                    ["tuesday", "still there", "moved", EX + "n1"]]


# Numbers typed as the ontology declares them. Turtle's short form gives xsd:integer; other writers
# give the declared datatype, and both are right.

DECLARED = {CW.startLine: "positiveInteger", CW.endLine: "positiveInteger", CW.stepIndex: "nonNegativeInteger"}


def _retyped(graph: Graph) -> Graph:
    from rdflib import XSD, Literal
    out = Graph()
    for s, p, o in graph:
        out.add((s, p, Literal(str(o), datatype=XSD[DECLARED[p]]) if p in DECLARED else o))
    return out


def test_example_conforms_and_answers_alike_with_the_declared_datatypes(cat, merged):
    plain = Graph().parse(EXAMPLE, format="turtle")
    retyped = _retyped(plain)
    assert {str(o.datatype).rsplit("#")[-1] for p in DECLARED for o in retyped.objects(None, p)} == set(DECLARED.values())
    conforms, _, report = shacl_report(cat, retyped, merged)
    assert conforms, report
    data = rdfs_entail(retyped, merged)
    for path in QUERIES:
        rows = [[None if v is None else str(v) for v in row] for row in data.query(path.read_text())]
        assert rows == EXPECTED[path.stem], path.stem


@pytest.mark.parametrize("line", ['"7"', '"7"^^xsd:string', "7.0", '"0"^^xsd:nonNegativeInteger'])
def test_a_line_that_is_not_a_whole_number_from_one_is_refused(cat, merged, line):
    data = Graph().parse(data=HEAD + f"""
        ex:keys a ia:DigitalFile ; rdfs:label "app/keys.py" .
        ex:keys-7 a cw:CodeRegion ; rdfs:label "app/keys.py line 7" ; cw:inFile ex:keys ; cw:startLine {line} .
    """, format="turtle")
    conforms, results, _ = shacl_report(cat, data, merged)
    assert not conforms
    assert {str(r) for r in results.objects(None, SH.sourceShape)} == {RULES + "RegionStartLine"}
