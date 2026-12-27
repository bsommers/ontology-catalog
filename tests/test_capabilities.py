"""`ocat convert-capabilities`: the mapping, what it refuses, and the committed gateway data."""
import collections
import copy
import json

import pytest
from rdflib import RDF, RDFS, Graph, Literal, Namespace, URIRef

from ontology_catalog import cli
from ontology_catalog.capabilities import convert_capabilities, convert_capabilities_files, reduce_descriptor
from ontology_catalog.checks import rdfs_entail, shacl_report
from conftest import ROOT

CAP = Namespace("https://bsommers.github.io/ontology-catalog/tier3/agent-capability#")
IA = Namespace("https://bsommers.github.io/ontology-catalog/tier2/information-asset#")
SH = Namespace("http://www.w3.org/ns/shacl#")
RULES = "https://bsommers.github.io/ontology-catalog/shapes/agent-capability#"
BASE = "https://example.org/gateway/"
EX = Namespace(BASE)
VENDORED = ROOT / "vendor/game-factory-gateway"
SERVICES = sorted(VENDORED.glob("*.service.json"))
POLICY = VENDORED / "default-policy.json"
OUTPUT = ROOT / "data/tier4/game-factory-gateway-capabilities.ttl"
ATTRIBUTION = ("Source: the descriptors of the repository game-factory-gateway at commit 5499c52, "
               "licensed Apache-2.0, reduced to the fields that are mapped.")

SMALL = {
    "gw": 1, "id": "maker", "title": "Maker", "version": "1.2.0", "kind": "cli", "dialect": "bare",
    "command": {"candidates": [{"argv": ["maker"]}]},
    "capabilities": [
        {"name": "plan", "summary": "s", "risk": "read", "modes": ["real", "fake"], "approval": "never",
         "inputSchema": {"type": "object"}, "argv": ["plan"]},
        {"name": "build", "summary": "s", "risk": "exec", "riskByMode": {"real": "net"}, "modes": ["fake", "real"],
         "cost": {"model": "estimated", "estimator": {"capability": "plan", "usdPath": "data.usd"},
                  "nativeCapInput": "max"},
         "logical": ["things.build"], "implements": ["ex:thing.build"], "availability": "proposed"},
        {"name": "stamp", "risk": "write", "modes": ["real"],
         "cost": {"model": "fixed", "fixedUsd": 0.25, "billableModes": ["real"]}},
    ],
}


def _convert(*docs, policy=None, base=BASE, **kwargs):
    inputs = [(f"{i}.service.json", doc) for i, doc in enumerate(docs or (SMALL,))]
    return convert_capabilities(inputs, policy=policy, base=base, **kwargs)


def _graph(text: str) -> Graph:
    return Graph().parse(data=text, format="turtle")


def _ok(*docs, **kwargs) -> Graph:
    text, errors = _convert(*docs, **kwargs)
    assert errors == []
    return _graph(text)


def _changed(path: list, value) -> dict:
    doc = copy.deepcopy(SMALL)
    at = doc
    for key in path[:-1]:
        at = at[key]
    if value is DELETE:
        del at[path[-1]]
    else:
        at[path[-1]] = value
    return doc


DELETE = object()


def test_the_mapping(cat, merged):
    g = _ok()
    service, build = EX["service/maker"], EX["capability/maker/build"]
    assert (service, RDF.type, CAP.Service) in g and (service, RDFS.label, Literal("maker")) in g
    assert g.value(service, CAP.serviceKind) == Literal("cli")
    assert g.value(g.value(service, IA.hasVersion), IA.identifierText) == Literal("1.2.0")
    assert set(g.objects(service, CAP.offers)) == {EX[f"capability/maker/{n}"] for n in ("plan", "build", "stamp")}
    assert g.value(build, RDFS.label) == g.value(build, CAP.qualifiedName) == Literal("maker.build")
    assert g.value(build, CAP.risk) == CAP.execRisk and g.value(build, CAP.riskWhenReal) == CAP.netRisk
    assert set(g.objects(build, CAP.supportsMode)) == {CAP.fakeMode, CAP.realMode}
    assert g.value(build, CAP.approvalNeed) is None
    assert g.value(build, CAP.costModel) == CAP.estimatedCost
    assert g.value(build, CAP.estimatedBy) == EX["capability/maker/plan"]
    assert set(g.objects(build, CAP.billableIn)) == {CAP.realMode}, "the code's default"
    assert g.value(build, CAP.logicalName) == Literal("things.build")
    assert g.value(build, CAP.conceptTag) == Literal("ex:thing.build")
    assert g.value(build, CAP.proposed).toPython() is True
    assert float(g.value(EX["capability/maker/stamp"], CAP.fixedUsd)) == 0.25
    assert g.value(EX["capability/maker/plan"], CAP.costModel) is None, "an absent cost stays absent"
    conforms, _, report = shacl_report(cat, g, merged)
    assert conforms, report


def test_what_is_left_out_is_counted_and_nothing_else_is_written():
    doc = _changed(["capabilities", 0, "secretNote"], "nothing to see")
    doc["<odd name>"] = 1
    text, errors = _convert(doc)
    assert errors == []
    for line in ("1 x capability secretNote", "2 x capability summary", "1 x service title",
                 "1 x service fields with unusual names", "1 x estimator usdPath", "1 x cost nativeCapInput",
                 "1 x billableModes left out, real written"):
        assert line in text, line
    assert "nothing to see" not in text and "Maker" not in text and "candidates" not in text


def test_same_bytes_whatever_the_order_of_the_inputs():
    other = _changed(["id"], "another")
    a = convert_capabilities([("a.json", SMALL), ("b.json", other)], base=BASE)
    b = convert_capabilities([("b.json", other), ("a.json", SMALL)], base=BASE)
    reordered = copy.deepcopy(SMALL)
    reordered["capabilities"].reverse()
    c = convert_capabilities([("a.json", reordered), ("b.json", other)], base=BASE)
    assert a == b == c and a[1] == []


def test_the_default_base_and_a_policy(cat, merged):
    text, errors = convert_capabilities([("a.json", SMALL)], policy=("strict.json", {
        "gw": 1, "allowRisks": ["write", "read"], "surfaceRisks": {"mcp": ["read"]},
        "approval": {"capabilities": ["maker.*"]}, "budgets": {"perDayUsd": 5, "perCallUsd": None},
        "denyCapabilities": ["maker.stamp", "maker.gone"], "denyServices": ["gone"], "allowServices": ["maker"],
        "routes": {}, "roots": ["."], "allowRemoteHttp": False}))
    assert errors == []
    g = _graph(text)
    base = Namespace("https://bsommers.github.io/ontology-catalog/data/gateway/")
    p = base["policy/strict"]
    assert (p, RDF.type, CAP.Policy) in g and g.value(p, CAP.defaultMode) == CAP.fakeMode
    assert set(g.objects(p, CAP.allowsRisk)) == {CAP.readRisk, CAP.writeRisk}
    assert set(g.objects(p, CAP.allowsMode)) == {CAP.fakeMode, CAP.offlineMode, CAP.realMode}
    assert set(g.objects(p, CAP.approvalForRisk)) == {CAP.netRisk}
    assert set(g.objects(p, CAP.approvalPattern)) == {Literal("maker.*")}
    assert set(g.objects(p, CAP.deniesCapability)) == {base["capability/maker/stamp"]}
    assert set(g.objects(p, CAP.allowsOnlyService)) == {base["service/maker"]}
    assert g.value(p, CAP.restrictsServices).toPython() is True
    assert g.value(p, CAP.maxDepth).toPython() == 3 and g.value(p, CAP.perCallUsd) is None
    assert float(g.value(p, CAP.perDayUsd)) == 5
    limits = {(str(g.value(l, CAP.limitsSurface)).split("#")[1], tuple(sorted(str(r).split("#")[1]
               for r in g.objects(l, CAP.surfaceAllowsRisk)))) for l in g.objects(p, CAP.hasSurfaceLimit)}
    assert limits == {("httpSurface", ("readRisk", "writeRisk")), ("mcpSurface", ("readRisk",))}
    for line in ("1 x policy routes", "1 x policy roots", "1 x policy allowRemoteHttp",
                 "1 x denyCapabilities name not in the input", "1 x denyServices name not in the input",
                 "1 x policy defaultMode taken from the code's default"):
        assert line in text, line
    conforms, _, report = shacl_report(cat, g, merged)
    assert conforms, report


@pytest.mark.parametrize("path, value", [
    (["gw"], 2), (["gw"], True), (["gw"], DELETE), (["id"], DELETE), (["id"], "Maker"), (["id"], "maker\n"),
    (["id"], 7), (["kind"], "grpc"), (["kind"], []), (["version"], "1.0"), (["version"], DELETE),
    (["capabilities"], []), (["capabilities"], {}), (["capabilities", 0], "plan"),
    (["capabilities", 0, "name"], "Plan"), (["capabilities", 0, "name"], "build"), (["capabilities", 0, "name"], DELETE),
    (["capabilities", 0, "risk"], "delete"), (["capabilities", 0, "risk"], DELETE), (["capabilities", 0, "risk"], {}),
    (["capabilities", 0, "modes"], []), (["capabilities", 0, "modes"], ["live"]), (["capabilities", 0, "modes"], "real"),
    (["capabilities", 0, "approval"], "sometimes"), (["capabilities", 0, "approval"], None),
    (["capabilities", 0, "availability"], "soon"),
    (["capabilities", 1, "riskByMode"], {"live": "net"}), (["capabilities", 1, "riskByMode"], {"real": "x"}),
    (["capabilities", 1, "riskByMode"], {"offline": "net"}),
    (["capabilities", 1, "riskByMode"], []), (["capabilities", 1, "modes"], DELETE),
    (["capabilities", 1, "cost"], []), (["capabilities", 1, "cost", "model"], "free"),
    (["capabilities", 1, "cost", "billableModes"], [1]), (["capabilities", 1, "cost", "billableModes"], []),
    (["capabilities", 1, "cost", "billableModes"], ["offline"]),
    (["capabilities", 1, "cost", "fixedUsd"], 1.0),
    (["capabilities", 1, "cost", "estimator"], DELETE),
    (["capabilities", 1, "cost", "estimator"], "plan"), (["capabilities", 1, "cost", "estimator", "capability"], "gone"),
    (["capabilities", 1, "cost", "estimator", "capability"], "stamp"),
    (["capabilities", 1, "cost", "estimator", "capability"], "build"),
    (["capabilities", 2, "cost", "fixedUsd"], DELETE), (["capabilities", 2, "cost", "fixedUsd"], -1),
    (["capabilities", 2, "cost", "fixedUsd"], True), (["capabilities", 2, "cost", "fixedUsd"], float("nan")),
    (["capabilities", 2, "cost", "fixedUsd"], float("inf")), (["capabilities", 2, "cost", "fixedUsd"], 10 ** 30),
    (["capabilities", 2, "cost", "fixedUsd"], 1e-300),
    (["capabilities", 2, "cost", "estimator"], {"capability": "plan"}),
    (["capabilities", 1, "logical"], ["nodot"]), (["capabilities", 1, "logical"], "a.b"),
    (["capabilities", 1, "implements"], ["no-colon"]), (["capabilities", 1, "implements"], [None]),
])
def test_each_rejection_gives_errors_and_no_output(path, value):
    text, errors = _convert(_changed(path, value))
    assert text == "" and errors, (path, value)


@pytest.mark.parametrize("policy", [
    [], None, "x", {}, {"gw": 2}, {"gw": 1, "defaultMode": "live"}, {"gw": 1, "allowModes": "fake"},
    {"gw": 1, "allowRisks": [{}]}, {"gw": 1, "surfaceRisks": []}, {"gw": 1, "surfaceRisks": {"cli": []}},
    {"gw": 1, "approval": []}, {"gw": 1, "approval": {"who": []}}, {"gw": 1, "approval": {"capabilities": [""]}},
    {"gw": 1, "budgets": {"perDayUsd": True}}, {"gw": 1, "budgets": {"perDayUsd": -1}},
    {"gw": 1, "budgets": {"perDayUsd": float("nan")}}, {"gw": 1, "budgets": {"perDayUsd": float("inf")}},
    {"gw": 1, "budgets": 1},
    {"gw": 1, "unknownCost": "allow"}, {"gw": 1, "maxDepth": 0}, {"gw": 1, "maxDepth": True},
    {"gw": 1, "maxDepth": 2.5}, {"gw": 1, "allowServices": "maker"}, {"gw": 1, "allowServices": ["Bad Name"]},
    {"gw": 1, "denyServices": ["Bad Name"]}, {"gw": 1, "denyCapabilities": [3]},
    {"gw": 1, "denyCapabilities": ["nodot"]}, {"gw": 1, "approval": {"capabilities": ["bad pattern"]}},
    {"gw": 1, "denyService": ["maker"]},
])
def test_a_bad_policy_gives_errors_and_no_output(policy):
    text, errors = convert_capabilities([("a.json", SMALL)], policy=("p.json", policy), base=BASE)
    assert text == "" and errors, policy


def test_other_rejections():
    assert _convert(SMALL, SMALL)[1], "a service id repeats"
    assert convert_capabilities([])[1]
    for base in ("https://example.org/g", "not an iri/", "https://example.org/#x/", "a b:/"):
        assert _convert(base=base)[0] == "", base
    assert convert_capabilities([("a.json", SMALL)], policy=("a b.json", {"gw": 1}))[1]
    assert _convert(attribution="two\nlines")[1]
    assert _convert(attribution="")[1]
    assert _convert(attribution="\ud800")[1]
    # estimator with non-read riskByMode
    bad_est = _changed(["capabilities", 0, "riskByMode"], {"real": "write"})
    assert _convert(bad_est)[1]
    # billableModes omitted when "real" is not in modes
    no_real = _changed(["capabilities", 1, "modes"], ["fake"])
    no_real["capabilities"][1]["riskByMode"] = {"fake": "net"}
    assert _convert(no_real)[1]
    # -0.0 normalized to 0.0
    neg_zero = _changed(["capabilities", 2, "cost", "fixedUsd"], -0.0)
    text, errors = _convert(neg_zero)
    assert errors == [] and '"-0.0"' not in text and '"0.0"^^xsd:decimal' in text
    # surrogate in JSON value rejected
    surr = _changed(["capabilities", 0, "name"], "plan")
    surr["capabilities"][0]["logical"] = ["a.b\ud800"]
    assert _convert(surr)[1]
    # surrogate in attribution rejected
    surr_attr = _convert(attribution="ok\ud800")
    assert surr_attr[0] == "" and "attribution" in surr_attr[1][0]
    # _writable uses the "the output" label when invoked from capabilities
    from ontology_catalog.controls import _writable
    assert _writable("\ud800", label="the output") == (
        "", ["the output holds text that cannot be written as UTF-8 (half of a surrogate pair)"])


@pytest.mark.parametrize("junk", [None, 1, True, "x", [], [1], {}, {"gw": []}, {"capabilities": 5},
                                  {"gw": 1, "id": {}, "kind": {}, "version": {}, "capabilities": [[], 1, None]},
                                  {"gw": 1, "id": "a", "kind": "cli", "version": "1.0.0",
                                   "capabilities": [{"name": [], "risk": [], "modes": [[]], "approval": [],
                                                     "cost": {"model": [], "estimator": {"capability": []}},
                                                     "riskByMode": {"real": []}, "logical": [[]]}]}])
def test_never_raises_on_junk(junk):
    text, errors = convert_capabilities([("a.json", junk)])
    assert text == "" and errors


@pytest.mark.parametrize("content", [b"{", b"\xff\xfe", b"[" * 100000, b'{"gw": 1, "gw": 1}',
                                     b'{"gw": ' + b"1" * 10000 + b"}", b" " * 5_000_001])
def test_unreadable_files_give_errors(cat, tmp_path, content):
    path = tmp_path / "bad.service.json"
    path.write_bytes(content)
    text, errors = convert_capabilities_files(cat, [path], None, BASE)
    assert text == "" and errors


def test_bom_json_is_accepted(cat, tmp_path):
    path = tmp_path / "bom.service.json"
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps(SMALL).encode("utf-8"))
    text, errors = convert_capabilities_files(cat, [path], None, BASE)
    assert errors == [] and "cap:Service" in text


def test_surrogate_json_file_rejected(cat, tmp_path):
    path = tmp_path / "surr.service.json"
    bad = copy.deepcopy(SMALL)
    bad["capabilities"][0]["logical"] = ["a.b"]
    raw = json.dumps(bad).replace('"a.b"', '"a.b\\ud800"')
    path.write_text(raw, encoding="utf-8")
    text, errors = convert_capabilities_files(cat, [path], None, BASE)
    assert text == "" and errors


def test_reduce_drops_billable_modes_when_model_is_none():
    doc = _changed(["capabilities", 2, "cost"], {"model": "none", "billableModes": ["real"]})
    text, errors = reduce_descriptor(doc)
    assert errors == []
    reduced = json.loads(text)
    assert reduced["capabilities"][2]["cost"] == {"model": "none"}


def test_reduce_keeps_only_the_mapped_fields():
    text, errors = reduce_descriptor(SMALL)
    assert errors == []
    reduced = json.loads(text)
    assert set(reduced) == {"gw", "id", "version", "kind", "capabilities"}
    assert "summary" not in text and "argv" not in text and "usdPath" not in text
    assert convert_capabilities([("a.json", reduced)], base=BASE)[1] == []
    full = {s for s in _ok(SMALL)}
    assert {s for s in _ok(reduced)} == full
    assert reduce_descriptor({"gw": 1})[1] and reduce_descriptor(SMALL)[0] == text


def test_cli(tmp_path, capsys):
    source = tmp_path / "maker.service.json"
    source.write_text(json.dumps(SMALL))
    out = tmp_path / "out.ttl"
    assert cli.main(["convert-capabilities", str(source), "--base", BASE, "--validate", "--out", str(out)]) == 0
    assert "cap:Service" in out.read_text()
    assert "warnings: 0" in capsys.readouterr().err, "the shapes were run"
    assert cli.main(["convert-capabilities", str(source), "--out", str(source)]) == 1
    policy = tmp_path / "p.json"
    policy.write_text('{"gw": 1}')
    capsys.readouterr()
    assert cli.main(["convert-capabilities", str(source), "--policy", str(policy), "--out", str(policy)]) == 1
    assert "would be overwritten" in capsys.readouterr().err and policy.read_text() == '{"gw": 1}'
    assert cli.main(["convert-capabilities", str(tmp_path / "none.json")]) == 2
    assert cli.main(["convert-capabilities", str(source), str(source), "--reduce"]) == 1
    assert cli.main(["convert-capabilities", str(source), "--reduce", "--base", BASE]) == 1
    assert cli.main(["convert-capabilities", str(source), "--reduce", "--attribution", ""]) == 1
    capsys.readouterr()
    assert cli.main(["convert-capabilities", str(source), "--reduce"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["id"] == "maker"
    assert "left out: 2 x capability summary" in captured.err and "left out:" not in captured.out


def _net_service(tmp_path):
    """Converts, and its one net capability declares no cost, which is a warning."""
    source = tmp_path / "net.service.json"
    source.write_text(json.dumps({"gw": 1, "id": "net", "version": "1.0.0", "kind": "cli",
                                  "capabilities": [{"name": "get", "risk": "net"}]}))
    return source


def test_validate_prints_each_warning_and_exits_0(tmp_path, capsys):
    source = _net_service(tmp_path)
    args = ["convert-capabilities", str(source), "--base", BASE]
    assert cli.main(args) == 0
    assert "warning" not in capsys.readouterr().err
    assert cli.main([*args, "--validate"]) == 0
    err = capsys.readouterr().err
    assert "warnings: 1" in err and f"warning: NetWithoutCost on {BASE}capability/net/get" in err


def test_validate_refuses_a_violation(tmp_path, capsys, monkeypatch):
    """The importer writes nothing that breaks a rule, so the conversion is replaced by one that does."""
    bad = ("@prefix cap: <https://bsommers.github.io/ontology-catalog/tier3/agent-capability#> .\n"
           "<https://example.org/s> a cap:Service .\n")
    monkeypatch.setattr("ontology_catalog.capabilities.convert_capabilities_files", lambda *a, **k: (bad, []))
    out = tmp_path / "out.ttl"
    assert cli.main(["convert-capabilities", str(_net_service(tmp_path)), "--validate", "--out", str(out)]) == 1
    assert "cap:serviceId" in capsys.readouterr().err and not out.exists()


def test_an_absent_allow_list_is_counted():
    absent, _ = convert_capabilities([("a.json", SMALL)], policy=("p.json", {"gw": 1}), base=BASE)
    stated, _ = convert_capabilities([("a.json", SMALL)], policy=("p.json", {"gw": 1, "allowServices": None}),
                                     base=BASE)
    line = "1 x policy allowServices taken from the code's default"
    assert line in absent and line not in stated


# The committed data.

@pytest.fixture(scope="module")
def output() -> Graph:
    return Graph().parse(OUTPUT, format="turtle")


def test_committed_output_is_current(cat):
    text, errors = convert_capabilities_files(cat, SERVICES, POLICY, attribution=ATTRIBUTION)
    assert errors == []
    assert text == OUTPUT.read_text(encoding="utf-8")


def test_vendored_files_hold_only_the_mapped_fields():
    assert [p.name.split(".")[0] for p in SERVICES] == ["ai-audio", "audio-build", "game-factory", "game-pipeline"]
    for path in SERVICES:
        assert reduce_descriptor(json.loads(path.read_text())) == (path.read_text(), [])
    assert set(json.loads(POLICY.read_text())) == {
        "gw", "defaultMode", "allowModes", "allowRisks", "surfaceRisks", "approval", "budgets", "unknownCost",
        "allowServices", "denyServices", "denyCapabilities", "maxDepth"}


def test_counts_of_the_real_data(output):
    caps = set(output.subjects(RDF.type, CAP.Capability))
    assert len(set(output.subjects(RDF.type, CAP.Service))) == 4
    assert len(caps) == 159
    assert len(set(output.subjects(CAP.proposed, Literal(True)))) == 2
    risks = collections.Counter(str(output.value(c, CAP.risk)).split("#")[1] for c in caps)
    assert risks == {"readRisk": 78, "writeRisk": 37, "execRisk": 29, "netRisk": 15}
    assert len(set(output.subjects(CAP.costModel, None))) == 4


@pytest.fixture(scope="module")
def report(cat, merged, output):
    return shacl_report(cat, output, merged)


def test_the_real_data_conforms_and_warns_on_the_net_capabilities_with_no_cost(report, output):
    conforms, results, text = report
    assert conforms, text
    warned = list(results.objects(None, SH.focusNode))
    assert {str(s) for s in results.objects(None, SH.sourceShape)} == {RULES + "NetWithoutCost"}
    assert len(warned) == 14 and all("/capability/game-factory/" in str(n) for n in warned)


def _ask(data: Graph, stem: str, **replace) -> list[list]:
    text = (ROOT / f"queries/agent-capability/{stem}.rq").read_text()
    for old, new in replace.items():
        assert f'"{old}"' in text
        text = text.replace(f'"{old}"', f'"{new}"')
    return [[None if v is None else str(v) for v in row] for row in data.query(text)]


@pytest.fixture(scope="module")
def real(merged, output) -> Graph:
    return rdfs_entail(output, merged)


def test_which_real_capabilities_can_spend(real):
    assert _ask(real, "cq1-spending") == [
        ["ai-audio.generate-music", "real", "unknown", None],
        ["audio-build.build", "real", "estimated", "audio-build.plan"],
        ["audio-build.gen", "real", "unknown", None],
        ["game-pipeline.run", "real", "estimated", "game-pipeline.plan"]]


def test_which_real_capabilities_need_approval_under_the_default_policy(real):
    rows = _ask(real, "cq2-approval", **{"project policy": "default-policy"})
    reasons = collections.Counter(r[2] for r in rows)
    assert len(rows) == 19
    assert reasons == {"declared always": 1, "declared real": 4, "policy risk net": 14}
    assert [r[0] for r in rows if r[2] == "declared always"] == ["game-factory.call"]


def test_which_real_capabilities_the_surfaces_may_call(real):
    rows = _ask(real, "cq4-surfaces", **{"base policy": "default-policy"})
    assert collections.Counter(r[0] for r in rows) == {"http": 119, "mcp": 119}
    assert collections.Counter(r[2] for r in rows if r[0] == "http") == {None: 108, "fake": 5, "offline": 3,
                                                                        "real": 3}
    assert not [r for r in rows if r[3] or r[4]], "the gateway declares no hint"


def test_which_real_capabilities_provide_a_name_or_tag(real):
    assert [r[2] for r in _ask(real, "cq5-providers", **{"labels.render": "audio.gen"})] == ["audio-build.gen"]
    rows = _ask(real, "cq5-providers", **{"labels.render": "gm:action.defense.block"})
    assert len(rows) == 4 and all(r[1] == "game-factory" for r in rows)


def test_no_recorded_decision_is_converted(real):
    assert _ask(real, "cq3-refusals") == []
    assert not set(real.subjects(RDF.type, CAP.PolicyDecision))
