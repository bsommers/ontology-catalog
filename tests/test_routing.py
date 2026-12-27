"""`ocat convert-routing`: the mapping, what it refuses, and the committed data."""
import collections
import copy
import json
import os
import subprocess
import sys

import pytest
from rdflib import RDF, Graph, Literal, Namespace

from ontology_catalog import cli
from ontology_catalog.checks import rdfs_entail, shacl_report
from ontology_catalog.routing import convert_routing, reduce_vectors
from conftest import ROOT

MR = Namespace("https://bsommers.github.io/ontology-catalog/tier3/message-routing#")
ASSESS = Namespace("https://bsommers.github.io/ontology-catalog/tier2/assessment#")
CCO = Namespace("https://www.commoncoreontologies.org/")
IA = Namespace("https://bsommers.github.io/ontology-catalog/tier2/information-asset#")
SH = Namespace("http://www.w3.org/ns/shacl#")
BASE = "https://example.org/routing/"
EX = Namespace(BASE)

TOPICS = {"schema_version": 1, "suite": "topic_matching",
          "registered_patterns": [{"route_id": "one", "pattern": "a/+"}, {"route_id": "all", "pattern": "$x/#"}],
          "trie_cases": [{"topic": "a/b", "matched_routes": ["one"]}, {"topic": "c", "matched_routes": []}],
          "pair_cases": [{"pattern": "#", "topic": "a", "matches": True}],
          "invalid_patterns": [{"pattern": "a/#/b", "valid": False}]}


def _step(name, topic, action="allow", rule=None, category=None):
    return {"step": name, "broker": "edge", "topic": topic, "payload_utf8": "SECRET-PAYLOAD", "advance_sec": 0.0,
            "expected_verdict": {"action": action, "rule": rule, "category": category, "reason": rule and "REASON"}}


FIREWALL = {"schema_version": 1, "suite": "firewall_verdicts",
            "steps": [_step("fine", "a/b"), _step("big", "a/c", "reject", "max_payload_bytes", "oversize"),
                      _step("admin", "x/admin", "reject", "topic_shape", "forbidden_topic"),
                      _step("broke", "a/d", "reject", "content_guard", "rule_error"),
                      _step("shut", "a/e", "drop", "cooldown", "cooled")],
            "final_sender_report": [{"sender": "SENDER-ID", "total": 1}]}

DELIVERY = {"schema_version": 1, "suite": "router_delivery", "cases": [
    {"case": "lost", "policy": "dlq", "acked": True, "nacked": False, "dlq_count": 1},
    {"case": "fan", "acked": True,
     "t1_published": [{"topic": "out.one", "payload_hex": "00ff", "kwargs": {"delivery_mode": 2}}],
     "t2_published": [{"topic": "out.two", "payload_hex": "00ff", "kwargs": {}}]}]}

INPUTS = {"schema_version": 1, "suite": "inputs",
          "firewall_verdicts": {"rules": [{"type": "max_payload_bytes", "action": "reject", "max_bytes": 9},
                                          {"type": "topic_shape", "action": "reject", "deny": ["+/admin"]},
                                          {"type": "content_guard", "action": "reject"}],
                                "cooldown": {"enforce": True}},
          "router_delivery": {
              "unroutable": {"source_broker": "src", "dlq_broker": "dead", "topic": "no/route"},
              "fanout": {"source_broker": "src", "source_topic": "t/+", "message_topic": "t/1",
                         "routes": [{"target_broker": "b_t1", "target_topic": "out.one"},
                                    {"target_broker": "b_t2", "target_topic": "out.two"}]}}}

ALL = (TOPICS, FIREWALL, DELIVERY, INPUTS)


def _convert(*docs, base=BASE, **kwargs):
    docs = docs or ALL
    return convert_routing([(f"{i}.json", d) for i, d in enumerate(docs)], base=base, **kwargs)


def _graph(*docs, **kwargs) -> Graph:
    text, errors = _convert(*docs, **kwargs)
    assert errors == []
    return Graph().parse(data=text, format="turtle")


def test_the_topic_matching_suite():
    g = _graph()
    config = EX["topic_matching/configuration"]
    one = EX["topic_matching/route/one"]
    assert set(g.objects(config, MR.hasRoute)) == {one, EX["topic_matching/route/all"]}
    assert g.value(config, MR.unroutableAction) == MR.nackUnroutable
    assert g.value(one, MR.sourceFilter) == EX["filter/a%2F%2B"]
    assert g.value(EX["filter/a%2F%2B"], MR.filterText) == Literal("a/+")
    assert g.value(one, MR.sourceBroker) is None and g.value(one, MR.targetTopic) is None
    message = EX["topic_matching/message/0"]
    assert g.value(message, MR.topicName) == Literal("a/b") and g.value(message, MR.offeredTo) == config
    assert list(g.objects(message, MR.recordedMatch)) == [one]
    assert list(g.objects(EX["topic_matching/message/1"], MR.recordedMatch)) == []


def test_the_firewall_suite():
    g = _graph()
    config, broker = EX["firewall_verdicts/configuration"], EX["firewall_verdicts/broker/edge"]
    chain = g.value(config, MR.screensWith)
    assert set(g.objects(chain, IA.hasPart)) == {EX[f"firewall_verdicts/rule/{n}"] for n in
                                                  ("max_payload_bytes", "topic_shape", "content_guard", "cooldown")}
    assert g.value(EX["firewall_verdicts/rule/cooldown"], MR.ruleAction) == MR.dropAction
    assert g.value(EX["firewall_verdicts/rule/max_payload_bytes"], MR.maxPayloadBytes).toPython() == 9
    assert g.value(EX["firewall_verdicts/rule/topic_shape"], MR.denies) == EX["filter/%2B%2Fadmin"]
    message, screening = EX["firewall_verdicts/message/big"], EX["firewall_verdicts/screening/big"]
    assert g.value(message, MR.receivedFrom) == broker and g.value(broker, MR.brokerName) == Literal("edge")
    assert g.value(screening, MR.screens) == message and g.value(screening, MR.action) == MR.rejectAction
    verdict = g.value(screening, CCO.ont00001986)
    assert g.value(verdict, ASSESS.againstCriterion) == EX["firewall_verdicts/rule/max_payload_bytes"]
    assert g.value(verdict, ASSESS.hasValue) == ASSESS.notMet and g.value(verdict, MR.category) == MR.oversizeCategory
    assert g.value(verdict, ASSESS.hasSubject) == g.value(verdict, ASSESS.hasEvidence) == message
    broke = g.value(EX["firewall_verdicts/screening/broke"], CCO.ont00001986)
    assert g.value(broke, ASSESS.hasValue) == ASSESS.inconclusive
    assert g.value(EX["firewall_verdicts/screening/fine"], CCO.ont00001986) is None


def test_the_delivery_suite():
    g = _graph()
    lost, record = EX["router_delivery/message/lost"], EX["router_delivery/record/lost"]
    assert g.value(lost, MR.topicName) == Literal("no/route")
    assert g.value(g.value(lost, MR.offeredTo), MR.unroutableAction) == MR.deadLetterUnroutable
    assert g.value(record, MR.records) == lost and g.value(record, MR.unroutableAction) == MR.deadLetterUnroutable
    assert g.value(record, MR.acknowledged).toPython() is True
    assert g.value(record, MR.negativelyAcknowledged).toPython() is False
    assert g.value(record, MR.deadLetterCount).toPython() == 1
    fan, record = EX["router_delivery/message/fan"], EX["router_delivery/record/fan"]
    assert g.value(fan, MR.topicName) == Literal("t/1")
    assert set(g.objects(fan, MR.recordedMatch)) == {EX["router_delivery/route/fan/0"],
                                                     EX["router_delivery/route/fan/1"]}
    route = EX["router_delivery/route/fan/1"]
    assert g.value(route, MR.targetTopic) == Literal("out.two")
    assert g.value(g.value(route, MR.targetBroker), MR.brokerName) == Literal("b_t2")
    assert g.value(g.value(route, MR.sourceBroker), MR.brokerName) == Literal("src")
    config = g.value(fan, MR.offeredTo)
    assert g.value(config, MR.unroutableAction) == MR.nackUnroutable
    assert g.value(record, MR.unroutableAction) is None and g.value(record, MR.negativelyAcknowledged) is None


def test_suites_share_no_broker_or_configuration():
    g = _graph()
    configurations = set(g.subjects(RDF.type, MR.RoutingConfiguration))
    assert len(configurations) == 4
    brokers = [o for c in configurations for o in g.objects(c, MR.hasBroker)]
    assert len(brokers) == len(set(brokers)) == 1 + 2 + 3


def test_the_data_passes_every_shape(cat, merged):
    conforms, results, report = shacl_report(cat, _graph(), merged)
    assert conforms and not list(results.objects(None, SH.result)), report


def test_nothing_that_is_not_mapped_is_written_and_it_is_counted():
    firewall = copy.deepcopy(FIREWALL)
    firewall["steps"][0]["odd key!"] = "x"
    inputs = copy.deepcopy(INPUTS)
    inputs["firewall_verdicts"]["rules"][2]["max_bytes"] = 5
    text, errors = _convert(TOPICS, firewall, DELIVERY, inputs)
    assert errors == []
    for word in ("SECRET-PAYLOAD", "REASON", "SENDER-ID", "00ff", "delivery_mode", "a/#/b"):
        assert word not in text, word
    for line in ("5 x payload of a step", "4 x reason of a verdict", "1 x sender report row",
                 "5 x advance_sec of a step", "2 x payload of a published message",
                 "2 x options of a published message", "1 x pair case", "1 x invalid pattern",
                 "1 x step fields with unusual names", "1 x content_guard max_bytes",
                 "3 x unroutable action nack, the code's default, written for a configuration",
                 "1 x cool-down rule written with the code's action, drop"):
        assert f"#   {line}" in text, line


def test_the_header_says_what_the_records_are():
    text, _ = _convert(attribution="Source: somewhere.")
    head = " ".join(text.split("@prefix")[0].replace("#", " ").split())
    assert "generated by the source project's own code from inputs written by hand" in head
    assert "not recorded traffic" in head and "cannot show the code wrong" in head
    assert "Source: somewhere." in head


def test_the_order_of_the_files_does_not_matter_and_the_hash_seed_does_not_either(tmp_path):
    topics, firewall, inputs = copy.deepcopy(TOPICS), copy.deepcopy(FIREWALL), copy.deepcopy(INPUTS)
    names = [f"r{n}" for n in range(8)]
    topics["registered_patterns"] += [{"route_id": n, "pattern": "#"} for n in names]
    topics["trie_cases"][0]["matched_routes"] = names
    for i, step in enumerate(firewall["steps"]):
        step["broker"] = f"edge{i}"
    inputs["firewall_verdicts"]["rules"][1]["deny"] = ["+/admin", *(f"{n}/#" for n in names)]
    paths = []
    for i, doc in enumerate((topics, firewall, DELIVERY, inputs)):
        paths.append(tmp_path / f"{i}.json")
        paths[-1].write_text(json.dumps(doc))
    made = set()
    for seed, order in (("1", paths), ("2", paths[::-1]), ("3", paths)):
        run = subprocess.run([sys.executable, "-m", "ontology_catalog.cli", "convert-routing", "--base", BASE,
                              *map(str, order)], cwd=ROOT, env={**os.environ, "PYTHONHASHSEED": seed},
                             capture_output=True, check=True)
        made.add(run.stdout)
    assert len(made) == 1


def _changed(doc: dict, path: list, value) -> dict:
    out = copy.deepcopy(doc)
    at = out
    for key in path[:-1]:
        at = at[key]
    at[path[-1]] = value
    return out


@pytest.mark.parametrize("doc, path, value, said", [
    (TOPICS, ["schema_version"], 2, "schema_version"),
    (TOPICS, ["schema_version"], True, "schema_version"),
    (TOPICS, ["suite"], "admin_api", "suite"),
    (TOPICS, ["registered_patterns", 1, "route_id"], "one", "twice"),
    (TOPICS, ["registered_patterns", 0, "pattern"], 1, "pattern"),
    (TOPICS, ["registered_patterns", 0, "route_id"], "a b", "route_id"),
    (TOPICS, ["trie_cases", 0, "topic"], "a\nb", "topic"),
    (TOPICS, ["trie_cases", 0, "matched_routes"], ["none"], "no pattern registers"),
    (FIREWALL, ["steps", 1, "step"], "fine", "twice"),
    (FIREWALL, ["steps", 0, "expected_verdict", "action"], "quarantine", "action"),
    (FIREWALL, ["steps", 1, "expected_verdict", "category"], "unroutable", "category"),
    (FIREWALL, ["steps", 0, "expected_verdict", "category"], "oversize", "allow"),
    (FIREWALL, ["steps", 1, "expected_verdict", "rule"], None, "rule"),
    (FIREWALL, ["steps", 1, "expected_verdict", "rule"], "rate_limit", "inputs"),
    (DELIVERY, ["cases", 0, "policy"], "keep", "policy"),
    (DELIVERY, ["cases", 0, "acked"], 1, "acked"),
    (DELIVERY, ["cases", 0, "dlq_count"], True, "dlq_count"),
    (DELIVERY, ["cases", 0, "dlq_count"], -1, "dlq_count"),
    (DELIVERY, ["cases", 1, "case"], "lost", "twice"),
    (DELIVERY, ["cases", 1, "t1_published", 0, "topic"], "elsewhere", "target"),
    (INPUTS, ["firewall_verdicts", "rules", 0, "type"], "quota", "rule type"),
    (INPUTS, ["firewall_verdicts", "rules", 0, "action"], "keep", "action"),
    (INPUTS, ["firewall_verdicts", "rules", 1, "type"], "max_payload_bytes", "twice"),
    (INPUTS, ["firewall_verdicts", "rules", 0, "max_bytes"], "9", "max_bytes"),
    (INPUTS, ["firewall_verdicts", "cooldown", "enforce"], False, "inputs"),
    (INPUTS, ["router_delivery", "fanout", "routes", 1, "target_topic"], "out.one", "twice"),
    (INPUTS, ["router_delivery", "fanout", "source_topic"], "zzz/#", "does not match"),
    (INPUTS, ["router_delivery", "fanout", "source_topic"], "t/#/1", "does not match"),
    (DELIVERY, ["cases", 1, "t1_published", 0, "topic"], "out.two", "target"),
    (DELIVERY, ["cases", 1, "t2_published", 0, "topic"], "out.one", "target"),
    (INPUTS, ["router_delivery", "fanout", "routes", 1, "target_broker"], "other", "t2_published"),
    (TOPICS, ["pair_cases", 0], 5, "pair_cases"),
    (TOPICS, ["pair_cases", 0, "pattern"], {"payload": "x"}, "pattern"),
    (TOPICS, ["pair_cases", 0, "topic"], 7, "topic"),
    (TOPICS, ["pair_cases", 0, "matches"], "x", "matches"),
    (TOPICS, ["pair_cases"], {}, "pair_cases"),
    (TOPICS, ["invalid_patterns", 0], "x", "invalid_patterns"),
    (TOPICS, ["invalid_patterns", 0, "pattern"], None, "pattern"),
    (TOPICS, ["invalid_patterns", 0, "valid"], 0, "valid"),
    (TOPICS, ["trie_cases", 0, "topic"], "x" * 1001, "topic"),
    (INPUTS, ["firewall_verdicts", "rules", 0, "max_bytes"], 10 ** 12 + 1, "max_bytes"),
])
def test_what_is_refused(doc, path, value, said):
    docs = [_changed(doc, path, value) if d is doc else d for d in ALL]
    text, errors = _convert(*docs)
    assert text == "" and any(said in e for e in errors), errors


def test_the_longest_text_and_the_largest_number_are_taken():
    topics = _changed(TOPICS, ["trie_cases", 0, "topic"], "a/" + "x" * 998)
    inputs = _changed(INPUTS, ["firewall_verdicts", "rules", 0, "max_bytes"], 10 ** 12)
    assert _convert(topics, FIREWALL, DELIVERY, inputs)[1] == []


def test_two_cases_with_publications_are_refused():
    delivery = copy.deepcopy(DELIVERY)
    delivery["cases"].append({**delivery["cases"][1], "case": "again"})
    assert any("more than one case" in e for e in _convert(TOPICS, FIREWALL, delivery, INPUTS)[1])


@pytest.mark.parametrize("docs", [(TOPICS, INPUTS), (FIREWALL, INPUTS), (DELIVERY, INPUTS)],
                         ids=["topics", "firewall", "delivery"])
def test_a_section_of_the_inputs_without_its_vectors_is_counted(docs):
    text, errors = _convert(*docs)
    count = 2 if docs[0] is TOPICS else 1
    assert errors == [] and f"#   {count} x section of the inputs file without its vector file" in text


def test_the_header_says_which_matches_are_inferred():
    head = " ".join(_convert()[0].split("@prefix")[0].replace("#", " ").split())
    assert "2 recorded matches of the fan-out case are inferred from the topics that were published" in head
    assert "the other 1 are stated by the vectors" in head


@pytest.mark.parametrize("doc, path", [
    (TOPICS, ["odd"]), (TOPICS, ["registered_patterns", 0, "odd"]), (TOPICS, ["trie_cases", 0, "odd"]),
    (TOPICS, ["pair_cases", 0, "odd"]), (TOPICS, ["invalid_patterns", 0, "odd"]), (FIREWALL, ["steps", 0, "odd"]),
    (FIREWALL, ["steps", 0, "expected_verdict", "odd"]), (DELIVERY, ["cases", 0, "odd"]),
    (DELIVERY, ["cases", 1, "t1_published", 0, "odd"]), (DELIVERY, ["cases", 1, "a b_published"]),
])
def test_reduce_refuses_what_it_does_not_know(doc, path):
    bad = _changed(doc, path, [] if path[-1].endswith("_published") else "KEEPME")
    text, errors = reduce_vectors(bad)
    assert text == "" and errors


def test_a_suite_given_twice_and_a_bad_base_are_refused():
    assert any("twice" in e for e in _convert(TOPICS, TOPICS)[1])
    for base in ("https://example.org/x", "https://example.org/x#/", "no base/"):
        assert any("base" in e for e in _convert(base=base)[1])
    assert _convert(attribution="two\nlines")[1]
    assert convert_routing([], base=BASE)[1]


def test_vectors_without_the_inputs_they_need_are_refused():
    assert _convert(TOPICS)[1] == []
    assert any("inputs" in e for e in _convert(FIREWALL)[1])
    assert any("inputs" in e for e in _convert(DELIVERY)[1])


JUNK = [None, True, 1, 1.5, "x", "", [], [1], [[]], [{}], {}, {"a": {}}, "\ud800", 10 ** 30, float("nan")]


def _paths(value, at=()):
    yield at
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _paths(v, (*at, k))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _paths(v, (*at, i))


@pytest.mark.parametrize("doc", ALL, ids=lambda d: d["suite"])
def test_never_raises_on_junk(doc):
    for path in _paths(doc):
        for junk in JUNK:
            bad = junk if not path else _changed(doc, list(path), junk)
            text, errors = _convert(*[bad if d is doc else d for d in ALL])
            assert isinstance(text, str) and isinstance(errors, list) and (text == "") == bool(errors), (path, junk)
            reduced, errors = reduce_vectors(bad)
            assert isinstance(reduced, str) and (reduced == "") == bool(errors), (path, junk)


def test_reduce_keeps_only_the_mapped_fields():
    left_out: dict[str, int] = {}
    for doc in (FIREWALL, DELIVERY, TOPICS):
        text, errors = reduce_vectors(doc, left_out=left_out)
        assert errors == []
        for word in ("SECRET-PAYLOAD", "REASON", "SENDER-ID", "00ff", "delivery_mode", "advance_sec"):
            assert word not in text, word
        assert reduce_vectors(json.loads(text))[0] == text, "reducing again changes nothing"
    assert left_out["payload of a step"] == 5 and left_out["sender report row"] == 1
    kept = [json.loads(reduce_vectors(d)[0]) if d is not INPUTS else d for d in ALL]
    mapped = lambda text: text[text.index("@prefix"):]
    assert mapped(_convert(*kept)[0]) == mapped(_convert()[0])
    assert reduce_vectors(INPUTS)[1], "the inputs are written by hand"


def _files(tmp_path):
    paths = []
    for doc in ALL:
        paths.append(tmp_path / f"{doc['suite']}.json")
        paths[-1].write_text(json.dumps(doc))
    return [str(p) for p in paths]


def test_the_command(tmp_path, capsys):
    files, out = _files(tmp_path), tmp_path / "out.ttl"
    assert cli.main(["convert-routing", *files, "--base", BASE, "--validate", "--out", str(out)]) == 0
    assert "mroute:Route" in out.read_text() and "warnings: 0" in capsys.readouterr().err
    before = (tmp_path / "inputs.json").read_text()
    assert cli.main(["convert-routing", *files, "--out", files[-1]]) == 1
    assert "would be overwritten" in capsys.readouterr().err and (tmp_path / "inputs.json").read_text() == before
    assert cli.main(["convert-routing", str(tmp_path / "none.json")]) == 2
    assert cli.main(["convert-routing", files[0], files[1], "--reduce"]) == 1
    for extra in (["--base", BASE], ["--attribution", ""], ["--validate"]):
        assert cli.main(["convert-routing", files[1], "--reduce", *extra]) == 1
    capsys.readouterr()
    assert cli.main(["convert-routing", files[1], "--reduce"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["suite"] == "firewall_verdicts"
    assert "left out: 5 x payload of a step" in captured.err and "left out:" not in captured.out


@pytest.mark.parametrize("content", [b"{", b"\xff\xfe", b"[" * 100000, b'{"suite": 1, "suite": 1}',
                                     b'{"schema_version": ' + b"1" * 10000 + b"}", b" " * 5_000_001],
                         ids=["cut", "not-utf8", "deep", "twice", "long-number", "large"])
def test_a_file_that_cannot_be_read_gives_an_error(tmp_path, capsys, content):
    path = tmp_path / "bad.json"
    path.write_bytes(content)
    for extra in ([], ["--reduce"]):
        assert cli.main(["convert-routing", str(path), *extra]) == 1
        assert capsys.readouterr().err.startswith("error: ")


def test_a_warning_is_listed_and_a_violation_refused(tmp_path, capsys, monkeypatch):
    topics = copy.deepcopy(TOPICS)
    inputs = copy.deepcopy(INPUTS)
    inputs["router_delivery"]["fanout"]["routes"][0]["target_topic"] = "out/#"
    delivery = _changed(DELIVERY, ["cases", 1, "t1_published", 0, "topic"], "out/#")
    paths = []
    for doc in (topics, delivery, inputs):
        paths.append(tmp_path / f"{doc['suite']}.json")
        paths[-1].write_text(json.dumps(doc))
    assert cli.main(["convert-routing", *map(str, paths), "--base", BASE, "--validate", "--out",
                     str(tmp_path / "o.ttl")]) == 0
    assert f"warning: WildcardInTargetTopic on {BASE}router_delivery/route/fan/0" in capsys.readouterr().err
    bad = ("@prefix mroute: <https://bsommers.github.io/ontology-catalog/tier3/message-routing#> .\n"
           "<https://example.org/s> a mroute:MessageScreening .\n")
    monkeypatch.setattr("ontology_catalog.routing.convert_routing_files", lambda *a, **k: (bad, []))
    out = tmp_path / "bad.ttl"
    assert cli.main(["convert-routing", str(paths[0]), "--validate", "--out", str(out)]) == 1
    assert not out.exists()


# The committed data.

VENDORED = ROOT / "vendor/postoffice"
FILES = [VENDORED / f"{n}.json" for n in ("topic_matching", "firewall_verdicts", "router_delivery", "inputs")]
OUTPUT = ROOT / "data/tier4/postoffice-routing.ttl"
ATTRIBUTION = ("Source: the repository PostOffice at commit a9ccd3c, licensed Apache-2.0, "
               "reduced to the fields that are mapped and converted.")


@pytest.fixture(scope="module")
def committed() -> Graph:
    return Graph().parse(OUTPUT, format="turtle")


@pytest.fixture(scope="module")
def real(committed, merged) -> Graph:
    return rdfs_entail(committed, merged)


def _answers(real: Graph, number: int) -> list[list]:
    path, = (ROOT / "queries/message-routing").glob(f"cq{number}-*.rq")
    return [[None if v is None else str(v) for v in row] for row in real.query(path.read_text())]


def test_the_committed_data_is_current(tmp_path):
    out = tmp_path / "out.ttl"
    args = ["convert-routing", *map(str, FILES), "--attribution", ATTRIBUTION, "--validate", "--out", str(out)]
    assert cli.main(args) == 0
    assert out.read_bytes() == OUTPUT.read_bytes()


def test_the_vendored_vectors_are_in_reduced_form():
    for path in FILES[:3]:
        text, errors = reduce_vectors(json.loads(path.read_text()))
        assert errors == [] and text == path.read_text(), path.name
    assert (VENDORED / "LICENSE").read_text().lstrip().startswith("Apache License")


def test_the_committed_data_passes_every_shape_with_no_result(cat, merged, committed):
    conforms, results, report = shacl_report(cat, committed, merged)
    assert conforms and not list(results.objects(None, SH.result)), report


def test_the_committed_data_says_what_it_is():
    head = " ".join(OUTPUT.read_text().split("@prefix")[0].replace("#", " ").split())
    assert "PostOffice" in head and "a9ccd3c" in head and "Apache-2.0" in head
    assert "not recorded traffic" in head and "cannot show the code wrong" in head


@pytest.mark.parametrize("kind, count", [
    (MR.Route, 11), (MR.TopicMessage, 27), (MR.MessageScreening, 13), (ASSESS.Verdict, 9),
    (MR.DeliveryRecord, 4), (MR.RoutingConfiguration, 6),
])
def test_counts(committed, kind, count):
    assert len(set(committed.subjects(RDF.type, kind))) == count


def test_every_recorded_match_in_the_vectors_is_in_the_data(committed):
    cases = json.loads(FILES[0].read_text())["trie_cases"]
    recorded = sum(len(c["matched_routes"]) for c in cases)
    fanout, = [c for c in json.loads(FILES[2].read_text())["cases"] if "policy" not in c]
    published = sum(len(v) for k, v in fanout.items() if k.endswith("_published"))
    assert (recorded, published) == (22, 2)
    assert len(list(committed.subject_objects(MR.recordedMatch))) == 24


def test_question_1_finds_the_recorded_matches_and_nothing_else(committed, real):
    found = {(r[0], r[2]) for r in _answers(real, 1)}
    recorded = {(str(m), str(r)) for m, r in committed.subject_objects(MR.recordedMatch)}
    assert len(recorded) == 24 and found == recorded
    assert len(_answers(real, 1)) == 24


def test_question_1_agrees_with_the_pair_cases(merged):
    pairs = json.loads(FILES[0].read_text())["pair_cases"]
    assert len(pairs) == 8
    path, = (ROOT / "queries/message-routing").glob("cq1-*.rq")
    for case in pairs:
        data = Graph().parse(format="turtle", data=f"""
            @prefix mroute: <{MR}> . @prefix ex: <https://example.org/t/> .
            ex:c mroute:hasRoute ex:r . ex:r mroute:sourceFilter ex:f . ex:f mroute:filterText "{case['pattern']}" .
            ex:m a mroute:TopicMessage ; mroute:offeredTo ex:c ; mroute:topicName "{case['topic']}" .""")
        assert bool(list(data.query(path.read_text()))) is case["matches"], case


def test_the_invalid_patterns_of_the_vectors_break_the_rule(cat, merged):
    bad = json.loads(FILES[0].read_text())["invalid_patterns"]
    assert len(bad) == 3
    for case in bad:
        assert case["valid"] is False
        data = Graph().parse(format="turtle", data=f"""
            @prefix mroute: <{MR}> . @prefix ex: <https://example.org/t/> .
            ex:r a mroute:Route ; mroute:sourceFilter ex:f . ex:f mroute:filterText "{case['pattern']}" .""")
        conforms, _, report = shacl_report(cat, data, merged)
        assert not conforms and "whole last level" in report, case


def test_questions_2_to_4_on_the_real_data(real):
    name = lambda iri: iri.rsplit("/", 1)[-1]
    screened = _answers(real, 2)
    assert len(screened) == 13
    assert collections.Counter(r[2] for r in screened) == {"allow": 4, "reject": 7, "drop": 2}
    assert collections.Counter(r[4] for r in screened) == {
        None: 4, "malformed": 3, "forbidden topic": 2, "oversize": 1, "schema mismatch": 1, "rate exceeded": 1,
        "cooled": 1}
    assert [(name(r[0]), r[2], r[3], r[4], r[5]) for r in _answers(real, 3)] == [
        ("unroutable_policy_dlq", "dead-letter", "true", "false", "1"),
        ("unroutable_policy_drop", "discard", "true", "false", "0"),
        ("unroutable_policy_nack", "negatively acknowledge", "false", "true", "0")]
    assert [(r[1], r[2], r[3], r[4]) for r in _answers(real, 4)] == [
        ("$SYS/#", "topic_shape", "reject", None), ("+/admin", "topic_shape", "reject", None)]
