import copy
import json
import os
import subprocess
import sys

import pytest
from rdflib import RDF, RDFS, Graph, Namespace

from ontology_catalog import cli
from ontology_catalog.checks import shacl_report
from ontology_catalog.controls import convert_controls, convert_controls_file, reduce_index, reduce_index_file
from conftest import ROOT

CA = Namespace("https://bsommers.github.io/ontology-catalog/tier3/control-assurance#")
IA = Namespace("https://bsommers.github.io/ontology-catalog/tier2/information-asset#")
VENDORED = ROOT / "vendor/nist/sp800-53-r5-index.json"
OUTPUT = ROOT / "data/tier4/sp800-53-r5.ttl"
BASE = "https://example.org/nist/"

SMALL = {
    "version": "5.1.1",
    "source_url": "https://example.org/sp800-53",
    "families": [{"code": "AC", "title": "Access Control"}, {"code": "AT", "title": "Awareness and Training"}],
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
    assert set(index) == {"version", "source_url", "families", "controls", "withdrawn_ids"}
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


def test_family_names_cover_the_codes_in_the_index(index, output):
    codes = {c["family"] for c in index["controls"]} | {i[:2] for i in index["withdrawn_ids"]}
    assert codes == {f["code"] for f in index["families"]}
    assert len(codes) == 20
    names = {str(output.value(f, RDFS.label)) for f in output.subjects(RDF.type, CA.ControlFamily)}
    assert names == {f["title"] for f in index["families"]}


def test_the_vendored_release_has_what_its_version_says(index):
    assert tuple(map(int, index["version"].split("."))) >= (5, 1, 1)
    assert "IA-13" in {c["id"] for c in index["controls"]}


def _prop(name, value, **more):
    return {"name": name, "value": value, **more}


def _oscal_control(label, title, withdrawn=False, links=(), controls=()):
    props = [_prop("label", "PADDED", **{"class": "zero-padded"}), _prop("label", label)]
    if withdrawn:
        props.append(_prop("status", "withdrawn"))
    control = {"id": label.lower(), "title": title, "props": props,
               "links": [{"href": href, "rel": rel} for rel, href in links]}
    if controls:
        control["controls"] = list(controls)
    return control


OSCAL = {"catalog": {
    "uuid": "0",
    "metadata": {"title": "t", "version": "5.2.0"},
    "groups": [
        {"id": "ac", "class": "family", "title": "Access Control", "props": [_prop("label", "AC")], "controls": [
            _oscal_control("AC-2", "Account Management", controls=[
                _oscal_control("AC-2(1)", "Automated Management"),
                _oscal_control("AC-2(10)", "Old", True, [("incorporated-into", "#ac-2")])]),
            _oscal_control("AC-13", "Gone", True, [("moved-to", "#ac-2")])]},
        {"id": "at", "class": "family", "title": "Awareness and Training", "props": [_prop("label", "AT")],
         "controls": [_oscal_control("AT-1", "Policy")]},
    ],
    "back-matter": {},
}}


def test_reducing_reads_nists_oscal_catalog():
    left_out = {}
    text, errors = reduce_index(OSCAL, source_url=SMALL["source_url"], left_out=left_out)
    assert errors == []
    assert json.loads(text) == SMALL | {"version": "5.2.0", "withdrawn_ids": ["AC-2(10)", "AC-13"]}
    assert left_out["links (incorporated-into)"] == 1 and left_out["links (moved-to)"] == 1
    assert left_out["titles of withdrawn controls"] == 2


def test_spaces_around_a_title_are_dropped():
    doc = copy.deepcopy(OSCAL)
    group = doc["catalog"]["groups"][1]
    group["title"] += " "
    group["controls"][0]["title"] += " "
    text, errors = reduce_index(doc)
    assert errors == []
    assert [f["title"] for f in json.loads(text)["families"]][1] == "Awareness and Training"
    assert json.loads(text)["controls"][-1]["title"] == "Policy"


def _oscal(change):
    doc = copy.deepcopy(OSCAL)
    change(doc["catalog"])
    return doc


def test_a_group_that_holds_groups_is_refused():
    """Its controls would be lost, because nested groups are not read."""
    inner = {"id": "x", "title": "Inner", "controls": [_oscal_control("AC-3", "Access Enforcement")]}
    text, errors = reduce_index(_oscal(lambda c: c["groups"][0].update(groups=[inner])))
    assert text == "" and any("nested groups" in e for e in errors)


def test_a_withdrawn_status_with_a_class_is_read():
    def change(catalog):
        catalog["groups"][1]["controls"][0]["props"].append(_prop("status", "withdrawn", **{"class": "x"}))
        catalog["groups"][1]["controls"].append(_oscal_control("AT-2", "Training"))

    text, errors = reduce_index(_oscal(change))
    assert errors == []
    assert "AT-1" in json.loads(text)["withdrawn_ids"]
    assert "AT-1" not in {c["id"] for c in json.loads(text)["controls"]}


@pytest.mark.parametrize("parent, label", [("AC-13", "AC-2(3)"), (None, "AC-2(3)"), ("AC-13", "AC-3")],
                         ids=["another control", "no control", "not an enhancement"])
def test_a_withdrawn_control_in_the_wrong_place_is_refused(parent, label):
    def change(catalog):
        controls = catalog["groups"][0]["controls"]
        misplaced = _oscal_control(label, "Old", True)
        if parent:
            next(c for c in controls if c["id"] == parent.lower())["controls"] = [misplaced]
        else:
            controls.append(misplaced)

    text, errors = reduce_index(_oscal(change))
    assert text == "" and any(label in e for e in errors)


@pytest.mark.parametrize("value", [None, True, 0, "", "x", [], {}, [None], [{}], {"a": 1}])
def test_nothing_raises_on_an_odd_oscal_catalog(value):
    docs = [{"catalog": value}]
    docs += [_oscal(lambda c: c.update({key: value})) for key in ("metadata", "groups")]
    docs += [_oscal(lambda c: c["groups"][0].update({key: value})) for key in ("title", "props", "controls")]
    docs += [_oscal(lambda c: c["groups"][0]["controls"][0].update({key: value}))
             for key in ("title", "props", "controls", "links")]
    for doc in docs:
        text, errors = reduce_index(doc)
        assert bool(text) != bool(errors)


@pytest.mark.parametrize("identifier", ["AC-02", "AC-002", "AC-0", "AC-2(01)", "AC-2(0)"])
@pytest.mark.parametrize("where", ["control", "withdrawn"])
def test_an_identifier_not_as_nist_writes_it_is_refused(cat, identifier, where):
    doc = copy.deepcopy(SMALL)
    if where == "withdrawn":
        doc["withdrawn_ids"].append(identifier)
    else:
        control = {"id": identifier, "family": "AC", "title": "Again"}
        if "(" in identifier:
            control["base"] = "AC-2"
        doc["controls"].append(control)
    for text, errors in (convert_controls(cat, doc, "x.json"), reduce_index(doc)):
        assert text == "" and any(identifier in e for e in errors)


@pytest.mark.parametrize("bad", ["\x00", "\x01", "\x1f", "\x7f", "\x85", " "])
def test_an_iri_with_a_control_character_or_space_is_refused(cat, bad):
    doc = SMALL | {"source_url": f"https://example.org/a{bad}b"}
    for text, errors in (convert_controls(cat, doc, "x.json"), reduce_index(doc),
                         convert_controls(cat, SMALL, "x.json", base=f"https://example.org/a{bad}b/")):
        assert text == "" and errors


def test_a_key_given_twice_is_refused(cat, tmp_path):
    path = tmp_path / "index.json"
    path.write_text(json.dumps(SMALL).replace('"version"', '"version": "1", "version"'), encoding="utf-8")
    for text, errors in (convert_controls_file(cat, path), reduce_index_file(path)):
        assert text == "" and "version" in errors[0]


@pytest.mark.parametrize("extra", [["--reduce"], []], ids=["reduce", "convert"])
def test_cli_does_not_overwrite_its_input(tmp_path, capsys, extra):
    path = tmp_path / "index.json"
    path.write_text(json.dumps(SMALL), encoding="utf-8")
    (tmp_path / "link.json").symlink_to(path)
    for out in (path, tmp_path / "link.json"):
        assert cli.main(["convert-controls", str(path), *extra, "--out", str(out)]) == 1
        assert "error:" in capsys.readouterr().err
        assert path.read_text(encoding="utf-8") == json.dumps(SMALL)


@pytest.mark.parametrize("extra", [["--reduce"], []], ids=["reduce", "convert"])
def test_cli_says_when_it_cannot_read_or_write(tmp_path, capsys, extra):
    good = tmp_path / "good.json"
    good.write_text(json.dumps(SMALL), encoding="utf-8")
    assert cli.main(["convert-controls", str(tmp_path), *extra]) == 1
    assert "error:" in capsys.readouterr().err
    assert cli.main(["convert-controls", str(good), *extra, "--out", str(tmp_path)]) == 1
    assert "error:" in capsys.readouterr().err


def _non_ascii_commands(tmp_path) -> dict:
    """Invented input for each converter, with text that is not ASCII."""
    index, sarif, game = tmp_path / "good.json", tmp_path / "scan.sarif.json", tmp_path / "game.json"
    index.write_text(json.dumps(_control(0, title="Review \u2014 Access"), ensure_ascii=False), encoding="utf-8")
    doc = json.loads((ROOT / "examples/sarif/alphascan.sarif.json").read_text(encoding="utf-8"))
    doc["runs"][0]["tool"]["driver"]["rules"][0]["name"] = "Requ\u00eate"
    doc["runs"][0]["results"][0]["message"]["text"] = "donn\u00e9es \u2014 requ\u00eate"
    sarif.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    game.write_text(json.dumps({"version": 1, "game": "demo", "extends": "game-factory/ontology@1",
                                "entities": [{"id": "faction.order", "kind": "faction",
                                              "name": "Ordre du ch\u00e2teau"}]},
                               ensure_ascii=False), encoding="utf-8")
    corpus = tmp_path / "corpus.json"
    corpus.write_text(json.dumps({"documents": [{"doc_id": "a", "title": "Compost \u2014 ch\u00e2teau",
                                                 "doc_type": "note"}]}, ensure_ascii=False), encoding="utf-8")
    return {"controls": ["convert-controls", str(index)],
            "reading": ["convert-reading", str(corpus), "--base", "https://example.org/r/"], "reduce": ["convert-controls", str(index), "--reduce"],
            "sarif": ["convert-sarif", str(sarif)], "game": ["convert-game", str(game)]}


@pytest.mark.parametrize("name", ["controls", "reduce", "sarif", "game", "reading"])
def test_cli_writes_utf_8_whatever_the_locale(tmp_path, name):
    command = _non_ascii_commands(tmp_path)[name]
    env = os.environ | {"LC_ALL": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"}
    env.pop("PYTHONIOENCODING", None)
    out = tmp_path / "out"
    runs = [subprocess.run([sys.executable, "-m", "ontology_catalog.cli", *command, *extra],
                           env=env, capture_output=True, cwd=ROOT) for extra in (["--out", str(out)], [])]
    for run in runs:
        assert run.returncode == 0, run.stderr
    written = out.read_bytes()
    assert not written.decode("utf-8").isascii()
    assert runs[1].stdout == written


@pytest.mark.parametrize("name", ["controls", "reduce", "sarif", "game", "reading"])
def test_cli_says_when_the_output_name_is_too_long(tmp_path, capsys, name):
    command = _non_ascii_commands(tmp_path)[name]
    assert cli.main([*command, "--out", str(tmp_path / ("a" * 300))]) == 1
    assert "error:" in capsys.readouterr().err


def test_cli_reduce_reports_what_it_left_out(tmp_path, capsys):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(OSCAL), encoding="utf-8")
    assert cli.main(["convert-controls", str(path), "--reduce", "--source-url", SMALL["source_url"]]) == 0
    out = capsys.readouterr()
    assert json.loads(out.out)["source_url"] == SMALL["source_url"]
    assert "left out: 1 x links (moved-to)" in out.err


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
    "no families": _with(lambda d: d.pop("families")),
    "family without a name": _with(lambda d: d["families"][0].pop("title")),
    "family listed twice": _with(lambda d: d["families"].append(dict(d["families"][0]))),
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
