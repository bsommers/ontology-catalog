"""The logic companion: the generated declarations and, with OntoLogic, the rules and conflicts."""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from typing import NamedTuple

import pytest
from rdflib import URIRef

from conftest import ROOT
from ontology_catalog.catalog import Catalog, CatalogError
from ontology_catalog.cli import main
from ontology_catalog.logic import _shape_terms, declarations, undeclared_names

PROVERS = ("z3", "cvc5")


class Companion(NamedTuple):
    shapes_prefix: str
    # file -> the class that must be empty, or None when the file must be consistent
    files: dict[str, str | None]
    # the policy axiom -> the conflict that it alone causes, and the near miss of that conflict
    pairs: dict[str, tuple[str, str]]
    # conflicts in which every axiom of the file itself takes part in the clash
    minimal: tuple[str, ...]
    # what the generated declarations must hold
    parents: dict[str, str]
    second_parent: tuple[str, str, str] | None  # class, parent in def-concept, parent in an axiom
    relations: tuple[str, ...]
    individual: str
    different: str
    # (right, wrong, the undeclared name) edits of policy.logic
    misspellings: tuple[tuple[str, str, str], ...]
    # policy axioms that no conflict tests
    untested: tuple[str, ...] = ()
    # policy axioms that say what a helper means, so no SHACL rule has their name
    helpers: tuple[str, ...] = ()
    # (conflict, near miss) that rests on the file's own need and on no policy axiom
    own_pairs: tuple[tuple[str, str], ...] = ()
    # the solver time limit in seconds that the results were recorded with
    seconds: int = 60
    # the name of an axiom of the conflict and near-miss files that is there only to help a solver
    hint: str | None = None


def _files(pairs: dict[str, tuple[str, str]], empty: tuple[str, ...]) -> dict[str, str | None]:
    out: dict[str, str | None] = {"declarations.logic": None, "policy.logic": None}
    for (conflict, near), name in zip(pairs.values(), empty, strict=True):
        out[conflict] = name
        out[near] = None
    return out


def _pair(name: str) -> tuple[str, str]:
    return f"conflict-{name}.logic", f"near-{name}.logic"


CONTROL_PAIRS = {
    "VerdictFromAssessment": _pair("verdict-unassessed"),
    "HumanOnly": _pair("software-met"),
    "AcceptedMappingReviewed": _pair("mapping-unreviewed"),
    "SecondReviewer": _pair("single-reviewer"),
}
CAPABILITY_PAIRS = {
    "AllowedNotDenied": _pair("required-but-denied"),
    "ApprovalHasGrant": _pair("approval-never-given"),
    "AllowedOnSurface": _pair("surface-forbids"),
    "EstimateWithinCap": _pair("zero-budget"),
}
DENY_PAIR = _pair("route-under-deny")
REFUSED_PAIR = _pair("reject-never-acknowledged")
UNROUTED_PAIR = _pair("unrouted-dropped")
LOOP_PAIR = _pair("route-loop")
ROUTING_PAIRS = {
    "LiesUnderMeansTaken": DENY_PAIR,
    "RecordedMatchFits": DENY_PAIR,
    "AllowedNotDenied": DENY_PAIR,
    "ActionIsTheRules": REFUSED_PAIR,
    "RefusedIsNotRouted": REFUSED_PAIR,
    "RecordActionIsTheConfigurations": UNROUTED_PAIR,
    "UnroutedOutcomeFits": UNROUTED_PAIR,
}
COMPANIONS = {
    "control-assurance": Companion(
        shapes_prefix="cas",
        files=_files(CONTROL_PAIRS, ("ex:UnassessedVerdict", "ex:ScanReportingMet",
                                     "ex:UnreviewedMapping", "ex:SoloAcceptedMapping")),
        pairs=CONTROL_PAIRS,
        minimal=("conflict-verdict-unassessed.logic", "conflict-software-met.logic",
                 "conflict-mapping-unreviewed.logic"),
        parents={"ca:Control": "assess:Criterion"},
        second_parent=("assess:ActOfAssessment", "assess:Assessment", "cco:ont00000636"),
        relations=("assess:againstCriterion", "cco:ont00001986", "cco:ont00001833", "ca:firstReview"),
        individual="(def-individual ca:relatedOnly ca:MappingPredicate)",
        different="(not (= ca:equal ca:relatedOnly))",
        misspellings=(
            ("cco:ont00001986 a v", "cco:ont00001968 a v", "cco:ont00001968"),    # a wrong IRI
            ("(ca:Control c)", "(ca:Contrl c)", "ca:Contrl"),                     # a misspelt class
            ("ca:hasDecision r ca:accept", "ca:hasDecision r ca:acept", "ca:acept"),  # an individual
            ("(ca:authoredBy m q)", "(ca_authoredBy m q)", "ca_authoredBy"),      # a lost prefix
        )),
    "agent-capability": Companion(
        shapes_prefix="caps",
        files=_files(CAPABILITY_PAIRS, ("ex:NeededButDenied", "ex:NeededButUnapprovable",
                                        "ex:ExecOverMcp", "ex:PaidCallUnderZero")),
        pairs=CAPABILITY_PAIRS,
        minimal=("conflict-approval-never-given.logic", "conflict-surface-forbids.logic",
                 "conflict-zero-budget.logic"),
        parents={"cap:PolicyDecision": "assess:Assessment", "cap:Check": "assess:Criterion"},
        second_parent=None,  # no class it declares has two
        relations=("cap:decidesRequest", "cap:underPolicy", "cap:deniesService", "cap:surfaceAllowsRisk"),
        individual="(def-individual cap:mcpSurface cap:Surface)",
        different="(not (= cap:execRisk cap:readRisk))",
        misspellings=(
            ("cap:underPolicy d p", "cap:underPolcy d p", "cap:underPolcy"),      # a misspelt relation
            ("(cap:PolicyDecision d)", "(cap:PolicyDecison d)", "cap:PolicyDecison"),  # a class
            ("cap:approvalNeed c cap:approvalAlways", "cap:approvalNeed c cap:approvalAllways",
             "cap:approvalAllways"),                                              # an individual
            ("(cap:budgetIsZero p)", "(cap_budgetIsZero p)", "cap_budgetIsZero"),  # a lost prefix
        )),
    "message-routing": Companion(
        shapes_prefix="mroutes",
        files={"declarations.logic": None, "policy.logic": None,
               DENY_PAIR[0]: "ex:MustArrive", DENY_PAIR[1]: None,
               LOOP_PAIR[0]: "ex:SafeRoute", LOOP_PAIR[1]: None,
               REFUSED_PAIR[0]: "ex:RefusedButAcknowledged", REFUSED_PAIR[1]: None,
               UNROUTED_PAIR[0]: "ex:UnroutedButKept", UNROUTED_PAIR[1]: None},
        pairs=ROUTING_PAIRS,
        minimal=(DENY_PAIR[0], LOOP_PAIR[0], REFUSED_PAIR[0], UNROUTED_PAIR[0]),
        parents={"mroute:IngressRule": "assess:Criterion", "mroute:MessageScreening": "assess:Assessment"},
        second_parent=None,  # no class it declares has two
        relations=("mroute:sourceFilter", "mroute:recordedMatch", "ia:hasPart", "cco:ont00001986",
                   "assess:againstCriterion"),
        individual="(def-individual mroute:rejectAction mroute:IngressAction)",
        different="(not (= mroute:dropAction mroute:rejectAction))",
        misspellings=(
            ("mroute:recordedMatch m r", "mroute:recordedMach m r", "mroute:recordedMach"),  # a relation
            ("(mroute:DeliveryRecord d)", "(mroute:DeliveryRecrd d)", "mroute:DeliveryRecrd"),  # a class
            ("mroute:dropUnroutable)", "mroute:dropUnrouteable)", "mroute:dropUnrouteable"),  # an individual
            ("(mroute:takes f m)", "(mroute_takes f m)", "mroute_takes"),           # a lost prefix
        ),
        untested=("ConfigurationShape", "ScreeningShape", "MessageShape"),
        helpers=("LiesUnderMeansTaken",),
        own_pairs=(LOOP_PAIR,),
        seconds=240,
        hint="solver-hint"),
}
MODULES = tuple(COMPANIONS)


def _dir(module: str):
    return ROOT / "logic" / module


# the fake-solver tests need some real file to name
SAMPLE = _dir("control-assurance") / "policy.logic"


def _each(field: str):
    """(module, item) for every item of one field of every companion."""
    return [pytest.param(m, item, id=f"{m}-{item if isinstance(item, str) else item[-1]}")
            for m, c in COMPANIONS.items() for item in getattr(c, field)]


@pytest.fixture(scope="module", params=MODULES)
def module(request) -> str:
    return request.param


@pytest.fixture(scope="module")
def text(cat, module) -> str:
    return declarations(cat, module)


def _concepts(text: str) -> dict[str, str | None]:
    return {m[1]: m[2] for m in re.finditer(r"^\(def-concept ([^\s()]+)(?: ([^\s()]+))?\)$", text, re.M)}


def _code(path) -> list[str]:
    """The top-level forms of a logic file, without comments or layout."""
    body = " ".join(line.split(";;")[0] for line in path.read_text().splitlines() if not line.startswith(";"))
    forms, depth, start = [], 0, 0
    for i, ch in enumerate(body):
        if ch == "(":
            start = i if depth == 0 else start
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                forms.append(" ".join(body[start:i + 1].split()))
    return forms


def test_the_companions_are_the_modules_that_say_so(cat):
    assert {mid for mid, mod in cat.modules.items() if mod.logic} == set(COMPANIONS)


def test_committed_declarations_are_fresh(module, text):
    assert (_dir(module) / "declarations.logic").read_text() == text


def test_generation_is_the_same_in_other_processes(module, text):
    for seed in ("0", "1", "2", "3"):
        run = subprocess.run([sys.executable, "-m", "ontology_catalog.cli", "logic", module],
                             capture_output=True, timeout=120, check=True,
                             env={**os.environ, "OCAT_ROOT": str(ROOT), "PYTHONHASHSEED": seed})
        assert run.stdout.decode("utf-8") == text, f"PYTHONHASHSEED={seed}"


def test_header_says_what_an_unstated_end_is(text):
    header = text.split("(namespace", 1)[0]
    assert "obo:BFO_0000001" in header and "domain or range" in header


def test_classes_reach_entity_with_real_iris(cat, module, text):
    concepts = _concepts(text)
    assert '(namespace obo "http://purl.obolibrary.org/obo/")' in text
    for name, parent in COMPANIONS[module].parents.items():
        prefix = name.split(":")[0]
        assert f'(namespace {prefix} "{cat.prefixes[prefix]}")' in text
        assert concepts[name] == parent
    assert concepts["obo:BFO_0000001"] is None
    for name, parent in concepts.items():
        assert name == "obo:BFO_0000001" or parent in concepts, name
    assert list(concepts) == sorted(concepts)


def test_every_prefix_used_has_a_namespace_line(text):
    declared = set(re.findall(r"^\(namespace (\w+) ", text, re.M))
    code = "\n".join(line for line in text.splitlines() if line.startswith("("))
    used = set(re.findall(r"[ (]([a-z]+):[A-Za-z_]", code))
    assert used == declared


def test_second_parent_is_an_axiom(module, text):
    if COMPANIONS[module].second_parent is None:
        assert '(def-axiom "subclass ' not in text
        return
    name, first, second = COMPANIONS[module].second_parent
    assert _concepts(text)[name] == first
    assert f"(implies ({name} x) ({second} x))" in text


def test_relations_and_disjointness(module, text):
    for prop in COMPANIONS[module].relations:
        assert re.search(rf"^\(def-relation {prop} ", text, re.M), prop
    assert "(implies (obo:BFO_0000002 x) (not (obo:BFO_0000003 x)))" in text
    concepts = _concepts(text)
    for a, b in re.findall(r"\(implies \((\S+) x\) \(not \((\S+) x\)\)\)", text):
        assert a in concepts and b in concepts


def test_individuals_are_distinct(module, text):
    assert COMPANIONS[module].individual in text
    assert COMPANIONS[module].different in text


def test_an_individual_of_an_open_class_is_declared_only_if_the_shapes_name_it(cat):
    """cap:Check is not closed by owl:oneOf. Its fifteen members would add 105 "different" axioms,
    which CVC5 does not get through."""
    out = declarations(cat, "agent-capability")
    assert "(def-individual cap:costCheck cap:Check)" in out
    assert "cap:depthCheck" not in out
    # a closed class keeps every member, also one that no shape names
    assert URIRef(cat.prefixes["assess"] + "partlyMet") not in _shape_terms(cat, "agent-capability")
    assert "(def-individual assess:partlyMet assess:VerdictValue)" in out


EX = "https://example.org/closed#"


@pytest.mark.parametrize("closure,member_class", [
    ("ex:C owl:equivalentClass [ owl:oneOf ( ex:a ) ] .", "ex:C"),
    ("[ owl:oneOf ( ex:a ) ] owl:equivalentClass ex:C .", "ex:C"),
    ("ex:C owl:oneOf ( ex:a ) . ex:Sub a owl:Class ; rdfs:subClassOf ex:C .", "ex:Sub"),
    ("[ owl:oneOf ( ex:a ) ] owl:equivalentClass ex:C . ex:Mid a owl:Class ; rdfs:subClassOf ex:C ."
     " ex:Sub a owl:Class ; rdfs:subClassOf ex:Mid .", "ex:Sub"),
])
def test_every_way_of_closing_a_class_keeps_its_members(tmp_path, closure, member_class):
    (tmp_path / "catalog.json").write_text(json.dumps({"base": EX, "modules": [
        {"id": "m", "tier": 3, "iri": EX, "file": "m.ttl", "prefixes": {"ex": EX}}]}))
    (tmp_path / "m.ttl").write_text(
        f"@prefix ex: <{EX}> .\n@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
        f"ex:C a owl:Class . ex:Open a owl:Class . {closure}\n"
        f"ex:a a owl:NamedIndividual , {member_class} .\n"
        "ex:b a owl:NamedIndividual , ex:Open .\n")
    out = declarations(Catalog(tmp_path), "m")
    assert f"(def-individual ex:a {member_class})" in out
    assert "ex:b" not in out  # an open class still loses a member that no shape names


def test_a_term_a_query_writes_as_a_full_iri_is_declared(cat):
    """The capability shapes write <...#deniesService> in full, not cap:deniesService."""
    out = declarations(cat, "agent-capability")
    assert "(def-relation cap:deniesService cap:Policy cap:Service)" in out


def test_every_module_generates(cat):
    for mid, mod in cat.modules.items():
        if not mod.vendored:
            out = declarations(cat, mid)
            concepts = _concepts(out)
            assert all(p is None or p in concepts for p in concepts.values()), mid


def test_check_fails_when_stale(catalog_copy, monkeypatch, capsys, module):
    monkeypatch.setenv("OCAT_ROOT", str(catalog_copy))
    assert main(["logic", module, "--check"]) == 0
    target = catalog_copy / "logic" / module / "declarations.logic"
    target.write_text(target.read_text() + "; edited\n")
    assert main(["logic", module, "--check"]) == 1
    assert "stale" in capsys.readouterr().out
    assert main(["logic", module, "--out", str(target)]) == 0
    assert main(["logic", module, "--check"]) == 0


def test_stdout_and_unknown_module(module, text, capsys, monkeypatch):
    monkeypatch.setenv("OCAT_ROOT", str(ROOT))
    assert main(["logic", module]) == 0
    assert capsys.readouterr().out == text
    assert main(["logic", "no-such-module"]) == 2


@pytest.mark.parametrize("path", sorted(p for m in MODULES for p in _dir(m).glob("*.logic")),
                         ids=lambda p: f"{p.parent.name}-{p.name}")
def test_every_name_in_a_companion_file_is_declared(path):
    assert undeclared_names(path) == []


@pytest.mark.parametrize("module,edit", _each("misspellings"))
def test_check_names_an_undeclared_name(catalog_copy, monkeypatch, capsys, module, edit):
    right, wrong, name = edit
    monkeypatch.setenv("OCAT_ROOT", str(catalog_copy))
    policy = catalog_copy / "logic" / module / "policy.logic"
    assert right in policy.read_text()
    policy.write_text(policy.read_text().replace(right, wrong, 1))
    assert main(["logic", module, "--check"]) == 1
    assert f"undeclared: policy.logic: {name}\n" in capsys.readouterr().out


def test_names_come_from_the_file_and_its_imports(tmp_path):
    (tmp_path / "a.logic").write_text('(def-concept ex:A) ; ex:InComment\n')
    (tmp_path / "b.logic").write_text(
        '(import "a.logic")\n(def-concept ex:B ex:A)\n'
        '(def-axiom "ex:InString" (forall (x (y ex:B)) (implies (ex:A x) (not (= x y)))))\n')
    assert undeclared_names(tmp_path / "b.logic") == []
    (tmp_path / "c.logic").write_text('(def-concept ex:C ex:A)\n')
    assert undeclared_names(tmp_path / "c.logic") == ["ex:A"]


def test_out_uses_the_converters_output_handling(tmp_path, monkeypatch, capsys, module, text):
    monkeypatch.setenv("OCAT_ROOT", str(ROOT))
    for target in (tmp_path, tmp_path / "no-such-folder" / "d.logic"):
        assert main(["logic", module, "--out", str(target)]) == 1
        assert f"error: cannot write {target}" in capsys.readouterr().err
    assert main(["logic", module, "--out", str(tmp_path / "d.logic")]) == 0
    assert (tmp_path / "d.logic").read_bytes() == text.encode("utf-8")


def test_folder_holds_exactly_the_tested_files(module):
    assert {p.name for p in _dir(module).glob("*.logic")} == set(COMPANIONS[module].files)


def test_results_record_each_file_and_prover_once(module):
    found = []
    for line in (_dir(module) / "results.txt").read_text().splitlines():
        m = re.fullmatch(r"(\S+) \[(\w+)\] exit (\d+): .+", line)
        assert m, line
        found.append((m[1], m[2], int(m[3])))
    want = [(p.name, prover, int(p.name.startswith("conflict-")))
            for p in _dir(module).glob("*.logic") for prover in PROVERS]
    assert sorted(found) == sorted(want)


def test_every_policy_axiom_has_a_pair(module):
    shapes = (ROOT / f"shapes/{module}.shacl.ttl").read_text()
    companion = COMPANIONS[module]
    names = _axiom_names(_dir(module) / "policy.logic")
    assert [n for n in names if n not in companion.untested] == list(companion.pairs)
    assert set(companion.untested) <= set(names)
    for name in set(names) - set(companion.helpers):
        assert f"{COMPANIONS[module].shapes_prefix}:{name} a sh:NodeShape" in shapes


@pytest.mark.parametrize("module,conflict,near", [
    pytest.param(m, *pair, id=f"{m}-{pair[0]}") for m, c in COMPANIONS.items()
    for pair in dict.fromkeys([*c.pairs.values(), *c.own_pairs])])
def test_near_miss_differs_in_one_form(module, conflict, near):
    a, b = _code(_dir(module) / conflict), _code(_dir(module) / near)
    assert len(a) == len(b)
    assert sum(x != y for x, y in zip(a, b)) == 1


@pytest.mark.parametrize("path", sorted(_dir("agent-capability").glob("*-*.logic")), ids=lambda p: p.name)
def test_a_request_whose_mode_matters_states_it(path):
    """A request with no mode would take its policy's default mode, which is not modelled."""
    code = " ".join(_code(path))
    if "(cap:costsAboveZero r)" in code or "(cap:callRisk r " in code:
        assert "(cap:inMode r cap:realMode)" in code


def test_allowed_not_denied_restates_the_service_deny_only():
    """The capability-deny and service-list parts have no pair, so they are left to SHACL."""
    for path in _dir("agent-capability").glob("*.logic"):
        if path.name != "declarations.logic":
            code = " ".join(_code(path))
            assert "cap:deniesCapability" not in code, path.name
            assert "cap:restrictsServices" not in code and "cap:allowsOnlyService" not in code, path.name


@pytest.mark.parametrize("name", CAPABILITY_PAIRS["AllowedNotDenied"])
def test_the_two_services_are_stated_to_differ(name):
    """Else the near miss rests on the solver choosing two services distinct."""
    assert any("(not (= ex:service ex:otherService))" in form
               for form in _code(_dir("agent-capability") / name))


def _axiom_names(path) -> list[str]:
    return re.findall(r'^\(def-axiom "([^"]+)"', path.read_text(), re.M)


def _solve(path, prover: str, seconds: int = 60) -> tuple[int, str]:
    """Run OntoLogic on one file. Fail, and say so, if it gave no verdict or skipped an axiom."""
    cmd = [*shlex.split(os.environ["ONTOLOGIC"]), "-i", str(path), "--solve", "-p", prover, "-T", str(seconds)]
    try:
        run = subprocess.run(cmd, capture_output=True, text=True, timeout=400)
    except (OSError, subprocess.TimeoutExpired) as exc:
        pytest.fail(f"OntoLogic did not run: {type(exc).__name__}: {exc}")
    out = run.stdout + run.stderr
    verdicts = ("All concepts are satisfiable", "empty concept(s)", "SMT Unsatisfiable")
    if run.returncode not in (0, 1) or not any(v in out for v in verdicts):
        pytest.fail(f"OntoLogic did not run: exit code {run.returncode}\nstderr: {run.stderr.strip()}"
                    f"\nstdout: {run.stdout.strip()}")
    keys = ("SMT ", "concept", "error:", "not sent")
    lines = [" ".join(line.encode("ascii", "ignore").decode().split())
             for line in out.splitlines() if any(k in line for k in keys)]
    lines = [re.sub(r"\S*/(?=[\w.-]+\.logic)", "", line) for line in lines]  # no local paths
    key = " | ".join(lines)
    assert "not sent" not in key, f"an axiom was not sent to the solver: {key}"
    return run.returncode, key


def _fake(tmp_path, monkeypatch, code: int, stdout: str, stderr: str = "") -> None:
    script = tmp_path / "fake.py"
    script.write_text(f"import sys\nprint({stdout!r})\nprint({stderr!r}, file=sys.stderr)\nsys.exit({code})\n")
    monkeypatch.setenv("ONTOLOGIC", shlex.join([sys.executable, str(script)]))


@pytest.mark.parametrize("code,stdout", [
    (97, ""),                                                  # the command says it could not run
    (2, "All concepts are satisfiable (0 empty concepts)."),
    (1, "policy.logic:3:1: unexpected end of input"),          # no verdict line
    (0, ""),
])
def test_a_run_without_a_verdict_fails_clearly(tmp_path, monkeypatch, code, stdout):
    _fake(tmp_path, monkeypatch, code, stdout, "cannot reach it")
    want = f"(?s)OntoLogic did not run: exit code {code}.*cannot reach it"
    with pytest.raises(pytest.fail.Exception, match=want):
        _solve(SAMPLE, "z3")


def test_a_missing_command_fails_clearly(tmp_path, monkeypatch):
    monkeypatch.setenv("ONTOLOGIC", str(tmp_path / "no-such-command"))
    with pytest.raises(pytest.fail.Exception, match="OntoLogic did not run"):
        _solve(SAMPLE, "z3")


def test_an_axiom_not_sent_fails(tmp_path, monkeypatch):
    _fake(tmp_path, monkeypatch, 0, "1 axiom(s) were not sent to the solver:\n"
                                    "All concepts are satisfiable (0 empty concepts).")
    with pytest.raises(AssertionError, match="not sent to the solver"):
        _solve(SAMPLE, "z3")


needs_ontologic = pytest.mark.skipif(not os.environ.get("ONTOLOGIC"),
                                     reason="set ONTOLOGIC to the ontologic-exe command")


@pytest.mark.ontologic
@needs_ontologic
@pytest.mark.parametrize("prover", PROVERS)
@pytest.mark.parametrize("module,name", _each("files"))
def test_solver(module, name, prover):
    code, key = _solve(_dir(module) / name, prover, COMPANIONS[module].seconds)
    empty = COMPANIONS[module].files[name]
    if empty is None:
        assert code == 0 and "All concepts are satisfiable" in key, key
    else:
        assert code == 1 and re.search(rf"empty concept\(s\): {empty}$", key), key
    recorded = (_dir(module) / "results.txt").read_text().splitlines()
    assert f"{name} [{prover}] exit {code}: {key}" in recorded


def _take_out(path, axiom: str) -> None:
    lines = path.read_text().splitlines(keepends=True)
    start = next(i for i, line in enumerate(lines) if line.startswith(f'(def-axiom "{axiom}"'))
    end = start + 1
    while end < len(lines) and lines[end].startswith(" "):
        end += 1
    path.write_text("".join(lines[:start] + lines[end:]))


def _solve_without(tmp_path, module: str, name: str, axiom: str, edited: str, prover: str) -> None:
    """The conflict in `name` must be gone once `axiom` is taken out of the file `edited`."""
    for f in ("declarations.logic", "policy.logic", name):
        shutil.copy(_dir(module) / f, tmp_path / f)
    _take_out(tmp_path / edited, axiom)
    code, key = _solve(tmp_path / name, prover, COMPANIONS[module].seconds)
    assert code == 0 and "All concepts are satisfiable" in key, f"{name} without {axiom}: {key}"


@pytest.mark.ontologic
@needs_ontologic
@pytest.mark.parametrize("prover", PROVERS)
@pytest.mark.parametrize("module,axiom", _each("pairs"))
def test_conflict_passes_without_its_policy_axiom(tmp_path, module, axiom, prover):
    _solve_without(tmp_path, module, COMPANIONS[module].pairs[axiom][0], axiom, "policy.logic", prover)


@pytest.mark.ontologic
@needs_ontologic
@pytest.mark.parametrize("prover", PROVERS)
@pytest.mark.parametrize("module,name", _each("minimal"))
def test_conflict_needs_each_of_its_own_axioms(tmp_path, module, name, prover):
    axioms = [a for a in _axiom_names(_dir(module) / name) if a != COMPANIONS[module].hint]
    assert axioms
    for axiom in axioms:
        _solve_without(tmp_path, module, name, axiom, name, prover)


HINTED = [(m, name) for m, c in COMPANIONS.items() if c.hint
          for name in c.files if name.startswith(("conflict-", "near-"))]


@pytest.mark.parametrize("module,name", HINTED)
def test_a_solver_hint_only_says_that_things_differ(module, name):
    hint = COMPANIONS[module].hint
    form = next(f for f in _code(_dir(module) / name) if f.startswith(f'(def-axiom "{hint}"'))
    fact = r"\(not \(= ex:\w+ (?:ex:\w+|mroute:\w+Category)\)\)"
    assert re.fullmatch(rf'\(def-axiom "{hint}" \(and(?: {fact})+\s*\)\)', form), form


@pytest.mark.ontologic
@needs_ontologic
@pytest.mark.parametrize("module,name", [p for p in HINTED if p[1].startswith("conflict-")])
def test_a_clash_does_not_rest_on_its_solver_hint(tmp_path, module, name):
    """Z3 only: CVC5 gives no answer on these files without the hint."""
    for f in ("declarations.logic", "policy.logic", name):
        shutil.copy(_dir(module) / f, tmp_path / f)
    _take_out(tmp_path / name, COMPANIONS[module].hint)
    code, key = _solve(tmp_path / name, "z3", COMPANIONS[module].seconds)
    assert code == 1 and key.endswith(f"empty concept(s): {COMPANIONS[module].files[name]}"), key


@pytest.mark.parametrize("text", ["(import)", "(def-concept)", "(def-relation)", "(def-property)",
                                  "(def-individual)", "(def-axiom)", "(import ())", "(def-concept (a))",
                                  '(def-axiom "a" (forall (()) x))', "(def-concept a", ")", '(def-concept a) "',
                                  "", "; only a comment"])
def test_a_malformed_logic_file_is_an_error_that_names_it(tmp_path, text):
    path = tmp_path / "bad.logic"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(CatalogError, match="bad.logic"):
        undeclared_names(path)
