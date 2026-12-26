import copy
import json

import pytest
from rdflib import RDF, Graph, Namespace

from ontology_catalog import cli
from ontology_catalog.checks import rdfs_entail, shacl_report
from ontology_catalog.sarif import COMPUTED_FINGERPRINT, convert_sarif
from conftest import ROOT

CW = Namespace("https://bsommers.github.io/ontology-catalog/tier3/code-weakness#")
ASSESS = Namespace("https://bsommers.github.io/ontology-catalog/tier2/assessment#")
SAMPLE = ROOT / "examples/sarif/alphascan.sarif.json"
SOURCE = "examples/sarif/alphascan.sarif.json"
BASE = "https://example.org/shop/"


@pytest.fixture(scope="module")
def sample() -> dict:
    return json.loads(SAMPLE.read_text())


def _convert(cat, doc, **options):
    options.setdefault("base", BASE)
    return convert_sarif(cat, doc, source=SOURCE, **options)


def _graph(text: str) -> Graph:
    return Graph().parse(data=text, format="turtle")


def _minimal(result: dict, rule: dict | None = None) -> dict:
    driver = {"name": "alphascan", "rules": [rule] if rule else []}
    return {"version": "2.1.0", "runs": [{"tool": {"driver": driver}, "results": [result]}]}


def _at(line: int, uri: str = "app/orders.py") -> list:
    return [{"physicalLocation": {"artifactLocation": {"uri": uri}, "region": {"startLine": line}}}]


def test_sample_converts_to_committed_example(cat, sample):
    text, errors = _convert(cat, sample)
    assert errors == []
    assert text == (ROOT / "examples/tier4/alphascan-import.ttl").read_text()


def test_result_conforms_to_every_shape(cat, merged, sample):
    text, _ = _convert(cat, sample)
    conforms, _, report = shacl_report(cat, _graph(text), merged)
    assert conforms, report


def test_weakness_identifiers_lose_their_padding_and_rule_identifiers_do_not(cat, sample):
    g = _graph(_convert(cat, sample)[0])
    assert {str(o) for o in g.objects(None, CW.weaknessId)} == {"CWE-79", "CWE-89"}
    assert {str(o) for o in g.objects(None, CW.ruleId)} == {"CWE-089", "page-output"}


def test_what_is_left_out_is_counted_in_the_header(cat, sample):
    header = [line for line in _convert(cat, sample)[0].splitlines() if line.startswith("#")]
    assert header[2:] == [
        "#   1 x code flows with fewer than two located steps",
        "#   1 x references to taxonomies other than CWE",
        "#   1 x results without a location",
        "#   1 x suppressions without a justification",
        "#   1 x tool versions",
    ]


def test_a_suppression_is_written_only_with_its_justification(cat, sample):
    g = _graph(_convert(cat, sample)[0])
    suppressions = list(g.subjects(RDF.type, ASSESS.Suppression))
    assert len(suppressions) == 1
    assert str(g.value(suppressions[0], ASSESS.reason)) == "the page is only served to signed-in staff"


def test_no_severity_is_invented(cat):
    """SARIF says an absent level means warning. That is a default, not something the tool said."""
    text, errors = _convert(cat, _minimal({"ruleId": "r1", "message": {"text": "m"}, "locations": _at(3)}))
    assert errors == []
    g = _graph(text)
    assert not list(g.subjects(RDF.type, ASSESS.SeverityRating))
    assert len(list(g.subjects(RDF.type, CW.WeaknessFinding))) == 1


def test_the_default_level_of_a_rule_is_something_the_tool_said(cat):
    rule = {"id": "r1", "defaultConfiguration": {"level": "error"}}
    g = _graph(_convert(cat, _minimal({"ruleId": "r1", "message": {"text": "m"}, "locations": _at(3)}, rule))[0])
    assert set(g.objects(None, ASSESS.hasLevel)) == {CW.errorLevel, ASSESS.highSeverity}


@pytest.mark.parametrize("result, expected", [
    ({"level": "none"}, "informationalSeverity"),
    ({"level": "note"}, "lowSeverity"),
    ({"level": "warning"}, "mediumSeverity"),
    ({"level": "error"}, "highSeverity"),
    ({"properties": {"security-severity": "9.0"}}, "criticalSeverity"),
    ({"properties": {"security-severity": "8.9"}}, "highSeverity"),
    ({"properties": {"security-severity": 4}}, "mediumSeverity"),
    ({"properties": {"security-severity": "0.1"}}, "lowSeverity"),
    ({"level": "error", "properties": {"security-severity": "2.0"}}, "lowSeverity"),
    ({"level": "error", "properties": {"security-severity": "0"}}, "highSeverity"),
])
def test_mapping_to_the_five_levels(cat, result, expected):
    """The score is used before the level; a score of 0 says nothing, so the level is used."""
    doc = _minimal({"ruleId": "r1", "message": {"text": "m"}, "locations": _at(3), **result})
    g = _graph(_convert(cat, doc)[0])
    mapped = [r for r in g.subjects(ASSESS.onScale, ASSESS.fiveLevelScale)]
    assert len(mapped) == 1
    assert g.value(mapped[0], ASSESS.hasLevel) == ASSESS[expected]
    native = g.value(mapped[0], ASSESS.derivedFrom)
    assert native is not None and g.value(native, ASSESS.onScale) != ASSESS.fiveLevelScale


def test_a_fingerprint_is_computed_only_when_the_tool_gave_none(cat, sample):
    g = _graph(_convert(cat, sample)[0])
    by_finding = {str(f).rsplit("/", 1)[1]: {str(g.value(p, CW.fingerprintAlgorithm)) for p in g.objects(f, CW.hasFingerprint)}
                  for f in g.subjects(RDF.type, CW.WeaknessFinding)}
    assert by_finding == {"0": {"partial/primaryLocationLineHash"}, "1": {COMPUTED_FINGERPRINT},
                          "2": {COMPUTED_FINGERPRINT}}


def test_two_scans_of_the_same_code_answer_what_changed(cat, merged, sample):
    """Imported with one base, two files share their files, regions and fingerprints, so the query
    for competency question 5 works on imported data as it does on the hand-written example."""
    earlier = copy.deepcopy(sample)
    results = earlier["runs"][0]["results"]
    results[0]["locations"][0]["physicalLocation"]["region"]["startLine"] = 42
    earlier["runs"][0]["results"] = [results[0], {
        "ruleId": "page-output", "message": {"text": "request data reaches an old page"},
        "locations": _at(77, "app/render.py")}]
    first, errors = _convert(cat, earlier, scan="monday")
    assert errors == []
    second, errors = _convert(cat, sample, scan="tuesday", baseline=f"{BASE}scan/monday")
    assert errors == []
    data = rdfs_entail(_graph(first) + _graph(second), merged)
    query = (ROOT / "queries/code-weakness/cq5-since-baseline.rq").read_text()
    rows = [[str(v) for v in row] for row in data.query(query)]
    assert [row[:3] for row in rows] == [
        ["alphascan scan tuesday", "gone", "request data reaches an old page"],
        ["alphascan scan tuesday", "new", "request data reaches a debug page"],
        ["alphascan scan tuesday", "new", "request data reaches a page"],
        ["alphascan scan tuesday", "still there", "request data reaches a query"],
    ]
    # The last column names the finding: the one that is gone is the earlier scan's.
    assert [row[3].startswith(f"{BASE}scan/monday/") for row in rows] == [True, False, False, False]
    assert all(row[3].startswith(f"{BASE}scan/") for row in rows)


def test_conversion_is_deterministic(cat, sample):
    assert _convert(cat, sample) == _convert(cat, copy.deepcopy(sample))


@pytest.mark.parametrize("mutate, message", [
    (lambda d: d.update(version="2.0.0"), "expected SARIF 2.1.0"),
    (lambda d: d.update(runs=[]), "at least one run"),
    (lambda d: d["runs"][0]["tool"]["driver"].pop("name"), "tool.driver.name is missing"),
    (lambda d: d["runs"][0].update(results=None), "results is not a list"),
    (lambda d: d["runs"][0]["tool"]["driver"]["rules"].append({"id": "page-output"}), "duplicate rule id"),
    (lambda d: d["runs"][0]["tool"]["driver"]["rules"].append({"name": "nameless"}), "id is missing"),
    (lambda d: d["runs"][0]["results"][0].update(level="fatal"), "level 'fatal'"),
    (lambda d: d["runs"][0]["results"][0].update(properties={"security-severity": "11"}), "security-severity"),
    (lambda d: d["runs"][0]["results"][0].update(properties={"security-severity": "high"}), "security-severity"),
    (lambda d: d["runs"][0]["results"][0].update(locations=_at(0)), "not a line number from 1"),
    (lambda d: d["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["region"].update(endLine=2),
     "before startLine"),
    (lambda d: d["runs"][0]["results"][0].update(locations=_at(5, "file:///build/src/app/orders.py")),
     "not a path inside the scanned code"),
    (lambda d: d["runs"][0]["results"][0].update(locations=_at(5, "/build/src/app/orders.py")),
     "not a path inside the scanned code"),
    (lambda d: d["runs"][0]["results"].append({"locations": _at(5)}), "neither message.text nor a rule id"),
])
def test_invalid_files_are_rejected(cat, sample, mutate, message):
    doc = copy.deepcopy(sample)
    mutate(doc)
    text, errors = _convert(cat, doc)
    assert text == ""
    assert any(message in e for e in errors), errors


@pytest.mark.parametrize("options, message", [
    ({"base": "shop"}, "base: 'shop' is not an IRI"),
    ({"base": "https://example.org/a b/"}, "is not an IRI"),
    ({"base": "https://example.org/shop> ."}, "is not an IRI"),
    ({"base": "https://example.org/shop"}, "must end with /"),
    ({"base": "https://example.org/shop#"}, "must end with /"),
    ({"base": "https://example.org/a#b/"}, "hold no #"),
    ({"baseline": "monday"}, "baseline: 'monday' is not an IRI"),
])
def test_base_and_baseline_must_be_iris(cat, sample, options, message):
    """They are written into the output as they are, so a bad one would give broken Turtle."""
    text, errors = _convert(cat, sample, **options)
    assert text == ""
    assert any(message in e for e in errors), errors


def test_strip_prefix_makes_a_machine_path_a_path_in_the_code(cat, sample):
    doc = copy.deepcopy(sample)
    doc["runs"][0]["results"][0]["locations"] = _at(43, "file:///build/src/app/orders.py")
    text, errors = _convert(cat, doc, strip_prefix="file:///build/src/")
    assert errors == []
    assert text == (ROOT / "examples/tier4/alphascan-import.ttl").read_text()
    assert "/build/" not in text


def test_command_writes_the_example_and_fails_on_a_bad_file(tmp_path, capsys):
    out = tmp_path / "out.ttl"
    assert cli.main(["convert-sarif", str(SAMPLE), "--base", BASE, "--out", str(out)]) == 0
    assert out.read_text() == (ROOT / "examples/tier4/alphascan-import.ttl").read_text()
    bad = tmp_path / "bad.sarif.json"
    bad.write_text('{"version": "1.0.0"}')
    assert cli.main(["convert-sarif", str(bad)]) == 1
    assert "expected SARIF 2.1.0" in capsys.readouterr().err
    bad.write_text("{not json")
    assert cli.main(["convert-sarif", str(bad)]) == 1


# Defects a second reader found. Each of these once raised, or wrote something that was not so.

def _result(**fields) -> dict:
    return {"ruleId": "r1", "message": {"text": "m"}, "locations": _at(3), **fields}


@pytest.mark.parametrize("result, message", [
    (_result(level=[]), "level"),
    (_result(level={}), "level"),
    (_result(properties={"security-severity": 10 ** 400}), "security-severity"),
    (_result(properties={"security-severity": "nan"}), "security-severity"),
    (_result(properties={"security-severity": True}), "security-severity"),
    (_result(properties={"security-severity": "1e-400"}), "security-severity"),
    (_result(message={"text": "half a pair \ud800"}), "cannot be written as UTF-8"),
])
def test_malformed_values_are_errors_not_exceptions(cat, result, message):
    text, errors = _convert(cat, _minimal(result))
    assert text == ""
    assert any(message in e for e in errors), errors


def test_an_absurd_weakness_identifier_is_not_a_weakness_type(cat):
    text, errors = _convert(cat, _minimal(_result(properties={"cwe": "CWE-" + "9" * 5000})))
    assert errors == []
    assert not list(_graph(text).subjects(RDF.type, CW.WeaknessType))


@pytest.mark.parametrize("result, counted", [
    (_result(kind="pass", level="none"), "results that do not report a failure (kind is not fail)"),
    (_result(kind="notApplicable"), "results that do not report a failure (kind is not fail)"),
    (_result(baselineState="absent"), "results that are absent since the baseline"),
])
def test_what_is_not_a_finding_of_this_scan_is_left_out_and_counted(cat, result, counted):
    text, errors = _convert(cat, _minimal(result))
    assert errors == []
    assert f"#   1 x {counted}" in text.splitlines()
    assert not list(_graph(text).subjects(RDF.type, CW.WeaknessFinding))


@pytest.mark.parametrize("status", ["rejected", "underReview"])
def test_a_suppression_that_was_not_accepted_does_not_silence_a_finding(cat, status):
    text, _ = _convert(cat, _minimal(_result(suppressions=[{"status": status, "justification": "we asked"}])))
    assert "#   1 x suppressions that are under review or rejected" in text.splitlines()
    assert not list(_graph(text).subjects(RDF.type, ASSESS.Suppression))


def test_a_location_given_by_its_place_in_the_artifact_list_is_found(cat):
    doc = _minimal(_result(locations=[{"physicalLocation": {"artifactLocation": {"index": 1}, "region": {"startLine": 8}}}]))
    doc["runs"][0]["artifacts"] = [{"location": {"uri": "app/a.py"}}, {"location": {"uri": "app/b.py"}}]
    g = _graph(_convert(cat, doc)[0])
    region = g.value(next(g.subjects(RDF.type, CW.WeaknessFinding)), ASSESS.hasSubject)
    assert str(region) == f"{BASE}file/app/b.py#L8"


def test_rules_of_an_extension_are_read(cat):
    """Some tools keep their rules in tool.extensions and point at them by component and position."""
    doc = _minimal({"message": {"text": "m"}, "locations": _at(3),
                    "rule": {"index": 0, "toolComponent": {"index": 0}}})
    doc["runs"][0]["tool"]["extensions"] = [{"name": "pack", "rules": [{
        "id": "py/sql", "defaultConfiguration": {"level": "error"},
        "properties": {"tags": ["external/cwe/cwe-089"], "security-severity": "8.8"}}]}]
    g = _graph(_convert(cat, doc)[0])
    finding = next(g.subjects(RDF.type, CW.WeaknessFinding))
    assert str(g.value(g.value(finding, ASSESS.againstCriterion), CW.ruleId)) == "py/sql"
    assert str(g.value(g.value(finding, CW.ofWeaknessType), CW.weaknessId)) == "CWE-89"
    assert {str(o) for o in g.objects(None, ASSESS.score)} == {"8.8"}


def test_a_percent_encoded_path_is_decoded_once(cat):
    text, errors = _convert(cat, _minimal(_result(locations=_at(3, "app/a%20b.py"))))
    assert errors == []
    assert '"app/a b.py"' in text and "file/app/a%20b.py" in text and "%2520" not in text


def test_a_score_is_kept_as_stated_and_mapped_from_that(cat):
    g = _graph(_convert(cat, _minimal(_result(properties={"security-severity": "6.96"})))[0])
    assert {str(o) for o in g.objects(None, ASSESS.score)} == {"6.96"}
    mapped = next(g.subjects(ASSESS.onScale, ASSESS.fiveLevelScale))
    assert g.value(mapped, ASSESS.hasLevel) == ASSESS.mediumSeverity


def test_a_file_that_is_not_utf8_is_refused_and_one_with_a_byte_order_mark_is_read(tmp_path, capsys):
    bad = tmp_path / "latin.sarif.json"
    bad.write_bytes('{"version": "2.1.0", "note": "caf\u00e9"}'.encode("latin-1"))
    assert cli.main(["convert-sarif", str(bad)]) == 1
    assert "not UTF-8" in capsys.readouterr().err
    marked = tmp_path / "bom.sarif.json"
    marked.write_bytes(b"\xef\xbb\xbf" + SAMPLE.read_bytes())
    assert cli.main(["convert-sarif", str(marked), "--base", BASE, "--out", str(tmp_path / "o.ttl")]) == 0


# Scan times. A scan is an assessment, so it can say when it started and ended.

def _invoked(*invocations) -> dict:
    doc = _minimal(_result())
    doc["runs"][0]["invocations"] = list(invocations)
    return doc


def test_scan_times_are_kept_when_the_file_states_them(cat, merged):
    text, errors = _convert(cat, _invoked({"startTimeUtc": "2026-03-02T09:00:00Z", "endTimeUtc": "2026-03-02T09:00:41.5Z"}))
    assert errors == []
    g = _graph(text)
    scan = next(g.subjects(RDF.type, CW.WeaknessScan))
    started, ended = g.value(scan, ASSESS.startedAt), g.value(scan, ASSESS.endedAt)
    assert str(started.datatype) == str(ended.datatype) == "http://www.w3.org/2001/XMLSchema#dateTime"
    assert (ended.toPython() - started.toPython()).total_seconds() == 41.5
    conforms, _, report = shacl_report(cat, g, merged)
    assert conforms, report


@pytest.mark.parametrize("invocations", [[], [{"executionSuccessful": True}]])
def test_no_scan_time_is_invented(cat, invocations):
    g = _graph(_convert(cat, _invoked(*invocations))[0])
    assert not list(g.subject_objects(ASSESS.startedAt)) and not list(g.subject_objects(ASSESS.endedAt))


def test_only_the_time_given_is_written(cat):
    g = _graph(_convert(cat, _invoked({"endTimeUtc": "2026-03-02T09:00:41Z"}))[0])
    assert not list(g.subject_objects(ASSESS.startedAt)) and len(list(g.subject_objects(ASSESS.endedAt))) == 1


def test_times_of_a_run_with_several_invocations_are_left_out_and_counted(cat):
    text, errors = _convert(cat, _invoked({"startTimeUtc": "2026-03-02T09:00:00Z"}, {"endTimeUtc": "2026-03-02T09:05:00Z"}))
    assert errors == []
    assert "#   1 x times of a run with several invocations" in text.splitlines()
    assert "assess:startedAt" not in text and "assess:endedAt" not in text


@pytest.mark.parametrize("invocation, message", [
    ({"startTimeUtc": "2026-03-02 09:00:00"}, "startTimeUtc"),
    ({"startTimeUtc": "2026-03-02T09:00:00+01:00"}, "startTimeUtc"),
    ({"endTimeUtc": "2026-13-02T09:00:00Z"}, "endTimeUtc"),
    ({"endTimeUtc": 1772442000}, "endTimeUtc"),
    ({"startTimeUtc": "2026-03-02T09:00:00Z", "endTimeUtc": "2026-03-02T08:59:59Z"}, "ends before it starts"),
    ({"startTimeUtc": "2026-03-02T09:00:00Z", "endTimeUtc": "2026-03-02T09:00:00.5Z\n> ."}, "endTimeUtc"),
])
def test_a_scan_time_that_is_not_a_utc_time_is_an_error(cat, invocation, message):
    text, errors = _convert(cat, _invoked(invocation))
    assert text == ""
    assert any(message in e for e in errors), errors


@pytest.mark.parametrize("stated, written", [
    ("2026-03-02", "2026-03-02T00:00:00Z"),
    ("2026-03-02Z", "2026-03-02T00:00:00Z"),
    ("2026-03-02T09Z", "2026-03-02T09:00:00Z"),
    ("2026-03-02T09:00Z", "2026-03-02T09:00:00Z"),
    ("2026-03-02T09:00:00.1234567Z", "2026-03-02T09:00:00.123456Z"),
    ("2026-03-02T09:00:00.000000000001Z", "2026-03-02T09:00:00.000000Z"),
])
def test_every_utc_form_of_a_time_is_written_as_a_date_time(cat, stated, written):
    text, errors = _convert(cat, _invoked({"startTimeUtc": stated}))
    assert errors == []
    assert f'assess:startedAt "{written}"^^xsd:dateTime' in text


@pytest.mark.parametrize("value", ["2026-03-02T24:00:00Z", "2026-03-02T24:00Z", "2016-12-31T23:59:60Z",
                                   "2016-12-31T23:59:60.5Z"])
def test_a_time_that_a_date_time_cannot_hold_is_left_out_and_counted(cat, value):
    text, errors = _convert(cat, _invoked({"startTimeUtc": "2016-01-01T00:00:00Z", "endTimeUtc": value}))
    assert errors == []
    assert "#   1 x times that xsd:dateTime cannot hold" in text.splitlines()
    assert "assess:startedAt" in text and "assess:endedAt" not in text


@pytest.mark.parametrize("value", ["2026-02-30", "2026-02-30T23:59:60Z", "2026-03-02T24:00:01Z",
                                   "2026-03-02T25:00:00Z", "2026-03-02T09:61Z", "2026-03-02T09:00:61Z",
                                   "2026-03-02T09:00", "2026-03-02T09:00+00:00", ["2026-03-02"]])
def test_a_time_that_is_nonsense_stays_an_error(cat, value):
    text, errors = _convert(cat, _invoked({"startTimeUtc": value}))
    assert text == ""
    assert any("startTimeUtc" in e for e in errors), errors


@pytest.mark.parametrize("start, end", [
    ("2026-03-02T09:00:00Z", "2026-03-02"),
    ("2026-03-02T09:00:30Z", "2026-03-02T09:00Z"),
])
def test_an_end_stated_less_precisely_than_the_start_does_not_refuse_the_file(cat, merged, start, end):
    """The end is not before the start as far as it was stated, but written out it would be."""
    text, errors = _convert(cat, _invoked({"startTimeUtc": start, "endTimeUtc": end}))
    assert errors == []
    assert "#   1 x end times stated too roughly to follow the start" in text.splitlines()
    assert "assess:startedAt" in text and "assess:endedAt" not in text
    assert shacl_report(cat, _graph(text), merged)[0]


def test_an_end_on_an_earlier_day_than_the_start_is_still_an_error(cat):
    _, errors = _convert(cat, _invoked({"startTimeUtc": "2026-03-02T09:00:00Z", "endTimeUtc": "2026-03-01"}))
    assert any("ends before it starts" in e for e in errors), errors
