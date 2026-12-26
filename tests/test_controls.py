import copy
import json

import pytest
from rdflib import RDF, RDFS, Graph, Namespace

from ontology_catalog import cli
from ontology_catalog.checks import shacl_report
from ontology_catalog.controls import FAMILIES, convert_controls, convert_controls_file, reduce_index
from conftest import ROOT

CA = Namespace("https://bsommers.github.io/ontology-catalog/tier3/control-assurance#")
IA = Namespace("https://bsommers.github.io/ontology-catalog/tier2/information-asset#")
VENDORED = ROOT / "vendor/nist/sp800-53-r5-index.json"
OUTPUT = ROOT / "data/tier4/sp800-53-r5.ttl"
BASE = "https://example.org/nist/"

SMALL = {
    "version": "5.1.1",
    "source_url": "https://example.org/sp800-53",
    "controls": [
        {"id": "AC-2", "family": "AC", "title": "Account Management"},
        {"id": "AC-2(1)", "family": "AC", "title": "Automated Management", "base": "AC-2"},
        {"id": "AT-1", "family": "AT", "title": "Policy"},
    ],
    "withdrawn_ids": ["AC-13", "AC-2(10)"],
}


@pytest.fixture(scope="module")
def index() -> dict:
    return json.loads(VENDORED.read_text())


@pytest.fixture(scope="module")
def output() -> Graph:
    return Graph().parse(OUTPUT, format="turtle")


def _graph(text: str) -> Graph:
    return Graph().parse(data=text, format="turtle")


def test_committed_output_is_current(cat):
    text, errors = convert_controls_file(cat, VENDORED)
    assert errors == []
    assert text == OUTPUT.read_text()


def test_committed_output_conforms_to_every_shape(cat, merged, output):
    conforms, _, report = shacl_report(cat, output, merged)
    assert conforms, report


def test_vendored_file_holds_only_the_facts(cat, index):
    assert set(index) == {"version", "source_url", "controls", "withdrawn_ids"}
    assert {k for c in index["controls"] for k in c} == {"id", "family", "title", "base"}
    assert reduce_index(index) == (VENDORED.read_text(), [])


def test_counts_equal_those_of_the_vendored_file(index, output):
    controls = index["controls"]
    enhancements = [c for c in controls if "base" in c]
    assert len(set(output.subjects(CA.controlId, None))) == len(controls)
    assert len(set(output.subjects(RDF.type, CA.ControlEnhancement))) == len(enhancements)
    assert len(set(output.subjects(RDF.type, CA.Control))) == len(controls) - len(enhancements)
    assert len(set(output.subjects(RDF.type, CA.ControlFamily))) == len({c["family"] for c in controls}) == 20
    assert len(set(output.subjects(RDF.type, CA.ControlCatalog))) == 1
    assert sorted(map(str, output.objects(None, CA.withdrawnControlId))) == sorted(index["withdrawn_ids"])


def test_every_enhancement_points_at_a_base_control(output):
    for enhancement in output.subjects(RDF.type, CA.ControlEnhancement):
        base = output.value(enhancement, CA.enhances)
        assert (base, RDF.type, CA.Control) in output
        assert str(output.value(enhancement, CA.controlId)).startswith(f"{output.value(base, CA.controlId)}(")


def test_no_identifier_appears_twice(output):
    ids = [str(o) for o in output.objects(None, CA.controlId)]
    ids += [str(o) for o in output.objects(None, CA.withdrawnControlId)]
    assert len(ids) == len(set(ids))


def test_controls_are_individuals_never_classes(output):
    assert not list(output.subjects(RDFS.subClassOf, None))


def test_family_table_covers_the_codes_in_the_index(index):
    codes = {c["family"] for c in index["controls"]} | {i[:2] for i in index["withdrawn_ids"]}
    assert codes == set(FAMILIES)
    assert len(FAMILIES) == 20


def test_output_does_not_depend_on_the_order_of_the_input(cat):
    shuffled = copy.deepcopy(SMALL)
    shuffled["controls"].reverse()
    shuffled["withdrawn_ids"].reverse()
    assert convert_controls(cat, shuffled, "x.json") == convert_controls(cat, SMALL, "x.json")


def test_identifiers_are_in_number_order(cat):
    doc = copy.deepcopy(SMALL)
    doc["controls"] += [{"id": "AC-10", "family": "AC", "title": "Ten"}]
    text, errors = convert_controls(cat, doc, "x.json", base=BASE)
    assert errors == []
    assert text.index("control/AC-2>") < text.index("control/AC-10>")


def test_a_small_index_conforms(cat, merged):
    text, errors = convert_controls(cat, SMALL, "x.json", base=BASE)
    assert errors == []
    conforms, _, report = shacl_report(cat, _graph(text), merged)
    assert conforms, report
    assert {str(o) for o in _graph(text).objects(None, CA.familyCode)} == {"AC", "AT"}


def test_fields_that_are_not_written_are_counted(cat):
    doc = copy.deepcopy(SMALL)
    doc["controls"][0] |= {"summary": "words", "params": []}
    doc["controls"][1] |= {"summary": "words"}
    text, errors = convert_controls(cat, doc, "x.json")
    assert errors == []
    assert "words" not in text
    assert "#   1 x params" in text and "#   2 x summary" in text


def test_reducing_drops_every_other_field(cat):
    doc = copy.deepcopy(SMALL) | {"group_count": 20}
    doc["controls"][0] |= {"summary": "words", "baselines": ["low"]}
    text, errors = reduce_index(doc)
    assert errors == []
    assert json.loads(text) == SMALL | {"withdrawn_ids": ["AC-2(10)", "AC-13"]}
    assert reduce_index(json.loads(text)) == (text, [])


def _with(change):
    doc = copy.deepcopy(SMALL)
    change(doc)
    return doc


def _control(i, **fields):
    return _with(lambda d: d["controls"][i].update(fields))


BAD = {
    "a list": [SMALL],
    "a string": "controls",
    "null": None,
    "no version": _with(lambda d: d.pop("version")),
    "source url is not an IRI": _with(lambda d: d.update(source_url="not an iri")),
    "controls is not a list": _with(lambda d: d.update(controls={})),
    "no controls": _with(lambda d: d.update(controls=[])),
    "control is not an object": _with(lambda d: d["controls"].append("AC-3")),
    "missing identifier": _with(lambda d: d["controls"][0].pop("id")),
    "identifier is not text": _control(0, id=["AC-2"]),
    "identifier of the wrong form": _control(0, id="ac-2"),
    "identifier with a line break": _control(2, id="AT-1\n"),
    "identifier with a very long number": _control(2, id="AT-" + "1" * 5000),
    "duplicate identifier": _with(lambda d: d["controls"].append(dict(d["controls"][0]))),
    "enhancement of a missing control": _control(1, id="AC-3(1)", base="AC-3"),
    "enhancement of another control": _control(1, base="AT-1"),
    "enhancement without a base": _with(lambda d: d["controls"][1].pop("base")),
    "base on a base control": _control(0, base="AT-1"),
    "base is not text": _control(1, base=7),
    "non-string title": _control(0, title=5),
    "blank title": _control(0, title=" "),
    "unknown family code": _control(2, id="ZZ-1", family="ZZ"),
    "family does not match identifier": _control(0, family="AT"),
    "family is not text": _control(0, family={}),
    "no withdrawn list": _with(lambda d: d.pop("withdrawn_ids")),
    "withdrawn identifier of the wrong form": _with(lambda d: d["withdrawn_ids"].append(13)),
    "withdrawn identifier of an unknown family": _with(lambda d: d["withdrawn_ids"].append("ZZ-1")),
    "withdrawn twice": _with(lambda d: d["withdrawn_ids"].append("AC-13")),
    "withdrawn and active": _with(lambda d: d["withdrawn_ids"].append("AT-1")),
    "half a surrogate pair": _control(0, title="\ud800"),
}


@pytest.mark.parametrize("doc", BAD.values(), ids=BAD.keys())
def test_bad_input_gives_errors_and_no_output(cat, doc):
    for text, errors in (convert_controls(cat, doc, "x.json"), reduce_index(doc)):
        assert text == ""
        assert errors and all(isinstance(e, str) for e in errors)


@pytest.mark.parametrize("value", [None, True, 0, 1.5, float("nan"), 10 ** 5000, "", [], {}, [None], {"a": 1}],
                         ids=["null", "true", "zero", "float", "nan", "huge", "empty text", "list", "object",
                              "list of null", "keyed"])
def test_nothing_raises_on_odd_values(cat, value):
    docs = [value]
    docs += [_with(lambda d: d.update({key: value})) for key in (*SMALL, "extra")]
    docs += [_control(1, **{key: value}) for key in ("id", "family", "title", "base", "extra")]
    docs += [_with(lambda d: d["controls"].append(value)), _with(lambda d: d["withdrawn_ids"].append(value))]
    for doc in docs:
        for text, errors in (convert_controls(cat, doc, "x.json"), reduce_index(doc)):
            assert bool(text) != bool(errors)


def test_a_base_that_is_not_an_iri_prefix_is_refused(cat):
    for base in ("nist/", "https://example.org/nist", "https://example.org/a#/"):
        text, errors = convert_controls(cat, SMALL, "x.json", base=base)
        assert text == "" and errors


@pytest.mark.parametrize("content", [b"{", b"\xff\xfe", b"[" * 100_000, b"1" * 5000],
                         ids=["not json", "not utf-8", "too deep", "huge number"])
def test_unreadable_files_give_errors(cat, tmp_path, content):
    path = tmp_path / "index.json"
    path.write_bytes(content)
    text, errors = convert_controls_file(cat, path)
    assert text == "" and errors


def test_cli_exit_codes(tmp_path, capsys):
    good, bad, out = tmp_path / "good.json", tmp_path / "bad.json", tmp_path / "out.ttl"
    good.write_text(json.dumps(SMALL))
    bad.write_text("[]")
    assert cli.main(["convert-controls", str(good), "--out", str(out), "--validate"]) == 0
    assert "ca:ControlCatalog" in out.read_text()
    assert cli.main(["convert-controls", str(bad)]) == 1
    assert "error:" in capsys.readouterr().err
    assert cli.main(["convert-controls", str(tmp_path / "none.json")]) == 2
    reduced = tmp_path / "reduced.json"
    assert cli.main(["convert-controls", str(good), "--reduce", "--out", str(reduced)]) == 0
    assert json.loads(reduced.read_text())["controls"] == SMALL["controls"]
    assert cli.main(["convert-controls", str(VENDORED)]) == 0
    assert capsys.readouterr().out.endswith(OUTPUT.read_text())
