"""The logic companion: the generated declarations and, with OntoLogic, the rules and conflicts."""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys

import pytest

from conftest import ROOT
from ontology_catalog.catalog import CatalogError
from ontology_catalog.cli import main
from ontology_catalog.logic import declarations, undeclared_names

MODULE = "control-assurance"
DIR = ROOT / "logic" / MODULE
DECLARATIONS = DIR / "declarations.logic"
PROVERS = ("z3", "cvc5")

# file -> the class that must be empty, or None when the file must be consistent
FILES = {
    "declarations.logic": None,
    "policy.logic": None,
    "conflict-verdict-unassessed.logic": "ex:UnassessedVerdict",
    "near-verdict-unassessed.logic": None,
    "conflict-software-met.logic": "ex:ScanReportingMet",
    "near-software-met.logic": None,
    "conflict-mapping-unreviewed.logic": "ex:UnreviewedMapping",
    "near-mapping-unreviewed.logic": None,
    "conflict-single-reviewer.logic": "ex:SoloAcceptedMapping",
    "near-single-reviewer.logic": None,
}
# the policy axiom -> the conflict that it alone causes, and the near miss of that conflict
PAIRS = {
    "VerdictFromAssessment": ("conflict-verdict-unassessed.logic", "near-verdict-unassessed.logic"),
    "HumanOnly": ("conflict-software-met.logic", "near-software-met.logic"),
    "AcceptedMappingReviewed": ("conflict-mapping-unreviewed.logic", "near-mapping-unreviewed.logic"),
    "SecondReviewer": ("conflict-single-reviewer.logic", "near-single-reviewer.logic"),
}
# conflicts in which every axiom of the file itself takes part in the clash
MINIMAL = ("conflict-verdict-unassessed.logic", "conflict-software-met.logic",
           "conflict-mapping-unreviewed.logic")


@pytest.fixture(scope="module")
def text(cat) -> str:
    return declarations(cat, MODULE)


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


def test_committed_declarations_are_fresh(text):
    assert DECLARATIONS.read_text() == text


def test_generation_is_the_same_in_other_processes(text):
    for seed in ("0", "1", "2", "3"):
        run = subprocess.run([sys.executable, "-m", "ontology_catalog.cli", "logic", MODULE],
                             capture_output=True, timeout=120, check=True,
                             env={**os.environ, "OCAT_ROOT": str(ROOT), "PYTHONHASHSEED": seed})
        assert run.stdout.decode("utf-8") == text, f"PYTHONHASHSEED={seed}"


def test_header_says_what_an_unstated_end_is(text):
    header = text.split("(namespace", 1)[0]
    assert "obo:BFO_0000001" in header and "domain or range" in header


def test_classes_reach_entity_with_real_iris(cat, text):
    concepts = _concepts(text)
    assert '(namespace obo "http://purl.obolibrary.org/obo/")' in text
    assert f'(namespace ca "{cat.prefixes["ca"]}")' in text
    assert concepts["ca:Control"] == "assess:Criterion"
    assert concepts["obo:BFO_0000001"] is None
    for name, parent in concepts.items():
        assert name == "obo:BFO_0000001" or parent in concepts, name
    assert list(concepts) == sorted(concepts)


def test_every_prefix_used_has_a_namespace_line(text):
    declared = set(re.findall(r"^\(namespace (\w+) ", text, re.M))
    code = "\n".join(line for line in text.splitlines() if line.startswith("("))
    used = set(re.findall(r"[ (]([a-z]+):[A-Za-z_]", code))
    assert used == declared


def test_second_parent_is_an_axiom(text):
    concepts = _concepts(text)
    assert concepts["assess:ActOfAssessment"] == "assess:Assessment"
    assert "(implies (assess:ActOfAssessment x) (cco:ont00000636 x))" in text


def test_relations_and_disjointness(text):
    for prop in ("assess:againstCriterion", "cco:ont00001986", "cco:ont00001833", "ca:firstReview"):
        assert re.search(rf"^\(def-relation {prop} ", text, re.M), prop
    assert "(implies (obo:BFO_0000002 x) (not (obo:BFO_0000003 x)))" in text
    concepts = _concepts(text)
    for a, b in re.findall(r"\(implies \((\S+) x\) \(not \((\S+) x\)\)\)", text):
        assert a in concepts and b in concepts


def test_individuals_are_distinct(text):
    assert "(def-individual ca:relatedOnly ca:MappingPredicate)" in text
    assert "(not (= ca:equal ca:relatedOnly))" in text


def test_an_individual_of_an_open_class_is_declared_only_if_the_shapes_name_it(cat):
    """cap:Check is not closed by owl:oneOf. Its fifteen members would add 105 "different" axioms,
    which CVC5 does not get through."""
    out = declarations(cat, "agent-capability")
    assert "(def-individual cap:costCheck cap:Check)" in out
    assert "cap:depthCheck" not in out
    assert "(def-individual cap:offlineMode cap:Mode)" in out  # a closed class keeps every member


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


def test_check_fails_when_stale(catalog_copy, monkeypatch, capsys):
    monkeypatch.setenv("OCAT_ROOT", str(catalog_copy))
    assert main(["logic", MODULE, "--check"]) == 0
    target = catalog_copy / "logic" / MODULE / "declarations.logic"
    target.write_text(target.read_text() + "; edited\n")
    assert main(["logic", MODULE, "--check"]) == 1
    assert "stale" in capsys.readouterr().out
    assert main(["logic", MODULE, "--out", str(target)]) == 0
    assert main(["logic", MODULE, "--check"]) == 0


def test_stdout_and_unknown_module(text, capsys, monkeypatch):
    monkeypatch.setenv("OCAT_ROOT", str(ROOT))
    assert main(["logic", MODULE]) == 0
    assert capsys.readouterr().out == text
    assert main(["logic", "no-such-module"]) == 2


@pytest.mark.parametrize("name", sorted(p.name for p in DIR.glob("*.logic")))
def test_every_name_in_a_companion_file_is_declared(name):
    assert undeclared_names(DIR / name) == []


@pytest.mark.parametrize("right,wrong,name", [
    ("cco:ont00001986 a v", "cco:ont00001968 a v", "cco:ont00001968"),            # a wrong IRI
    ("(ca:Control c)", "(ca:Contrl c)", "ca:Contrl"),                             # a misspelt class
    ("ca:hasDecision r ca:accept", "ca:hasDecision r ca:acept", "ca:acept"),      # a misspelt individual
    ("(ca:authoredBy m q)", "(ca_authoredBy m q)", "ca_authoredBy"),              # a lost prefix
])
def test_check_names_an_undeclared_name(catalog_copy, monkeypatch, capsys, right, wrong, name):
    monkeypatch.setenv("OCAT_ROOT", str(catalog_copy))
    policy = catalog_copy / "logic" / MODULE / "policy.logic"
    assert right in policy.read_text()
    policy.write_text(policy.read_text().replace(right, wrong, 1))
    assert main(["logic", MODULE, "--check"]) == 1
    assert f"undeclared: policy.logic: {name}\n" in capsys.readouterr().out


def test_names_come_from_the_file_and_its_imports(tmp_path):
    (tmp_path / "a.logic").write_text('(def-concept ex:A) ; ex:InComment\n')
    (tmp_path / "b.logic").write_text(
        '(import "a.logic")\n(def-concept ex:B ex:A)\n'
        '(def-axiom "ex:InString" (forall (x (y ex:B)) (implies (ex:A x) (not (= x y)))))\n')
    assert undeclared_names(tmp_path / "b.logic") == []
    (tmp_path / "c.logic").write_text('(def-concept ex:C ex:A)\n')
    assert undeclared_names(tmp_path / "c.logic") == ["ex:A"]


def test_out_uses_the_converters_output_handling(tmp_path, monkeypatch, capsys, text):
    monkeypatch.setenv("OCAT_ROOT", str(ROOT))
    for target in (tmp_path, tmp_path / "no-such-folder" / "d.logic"):
        assert main(["logic", MODULE, "--out", str(target)]) == 1
        assert f"error: cannot write {target}" in capsys.readouterr().err
    assert main(["logic", MODULE, "--out", str(tmp_path / "d.logic")]) == 0
    assert (tmp_path / "d.logic").read_bytes() == text.encode("utf-8")


def test_folder_holds_exactly_the_tested_files():
    assert {p.name for p in DIR.glob("*.logic")} == set(FILES)


def test_results_record_each_file_and_prover_once():
    found = []
    for line in (DIR / "results.txt").read_text().splitlines():
        m = re.fullmatch(r"(\S+) \[(\w+)\] exit (\d+): .+", line)
        assert m, line
        found.append((m[1], m[2], int(m[3])))
    want = [(p.name, prover, int(p.name.startswith("conflict-")))
            for p in DIR.glob("*.logic") for prover in PROVERS]
    assert sorted(found) == sorted(want)


def test_every_policy_axiom_has_a_pair():
    shapes = (ROOT / "shapes/control-assurance.shacl.ttl").read_text()
    names = _axiom_names(DIR / "policy.logic")
    assert names == list(PAIRS)
    for name in names:
        assert f"cas:{name} a sh:NodeShape" in shapes


@pytest.mark.parametrize("conflict,near", PAIRS.values())
def test_near_miss_differs_in_one_form(conflict, near):
    a, b = _code(DIR / conflict), _code(DIR / near)
    assert len(a) == len(b)
    assert sum(x != y for x, y in zip(a, b)) == 1


def _axiom_names(path) -> list[str]:
    return re.findall(r'^\(def-axiom "([^"]+)"', path.read_text(), re.M)


def _solve(path, prover: str) -> tuple[int, str]:
    """Run OntoLogic on one file. Fail, and say so, if it gave no verdict or skipped an axiom."""
    cmd = [*shlex.split(os.environ["ONTOLOGIC"]), "-i", str(path), "--solve", "-p", prover, "-T", "60"]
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
        _solve(DIR / "policy.logic", "z3")


def test_a_missing_command_fails_clearly(tmp_path, monkeypatch):
    monkeypatch.setenv("ONTOLOGIC", str(tmp_path / "no-such-command"))
    with pytest.raises(pytest.fail.Exception, match="OntoLogic did not run"):
        _solve(DIR / "policy.logic", "z3")


def test_an_axiom_not_sent_fails(tmp_path, monkeypatch):
    _fake(tmp_path, monkeypatch, 0, "1 axiom(s) were not sent to the solver:\n"
                                    "All concepts are satisfiable (0 empty concepts).")
    with pytest.raises(AssertionError, match="not sent to the solver"):
        _solve(DIR / "policy.logic", "z3")


needs_ontologic = pytest.mark.skipif(not os.environ.get("ONTOLOGIC"),
                                     reason="set ONTOLOGIC to the ontologic-exe command")


@pytest.mark.ontologic
@needs_ontologic
@pytest.mark.parametrize("prover", PROVERS)
@pytest.mark.parametrize("name", FILES)
def test_solver(name, prover):
    code, key = _solve(DIR / name, prover)
    empty = FILES[name]
    if empty is None:
        assert code == 0 and "All concepts are satisfiable" in key, key
    else:
        assert code == 1 and re.search(rf"empty concept\(s\): {empty}$", key), key
    recorded = (DIR / "results.txt").read_text().splitlines()
    assert f"{name} [{prover}] exit {code}: {key}" in recorded


def _solve_without(tmp_path, name: str, axiom: str, edited: str, prover: str) -> None:
    """The conflict in `name` must be gone once `axiom` is taken out of the file `edited`."""
    for f in ("declarations.logic", "policy.logic", name):
        shutil.copy(DIR / f, tmp_path / f)
    target = tmp_path / edited
    lines = target.read_text().splitlines(keepends=True)
    start = next(i for i, line in enumerate(lines) if line.startswith(f'(def-axiom "{axiom}"'))
    end = start + 1
    while end < len(lines) and lines[end].startswith(" "):
        end += 1
    target.write_text("".join(lines[:start] + lines[end:]))
    code, key = _solve(tmp_path / name, prover)
    assert code == 0 and "All concepts are satisfiable" in key, f"{name} without {axiom}: {key}"


@pytest.mark.ontologic
@needs_ontologic
@pytest.mark.parametrize("prover", PROVERS)
@pytest.mark.parametrize("axiom", PAIRS)
def test_conflict_passes_without_its_policy_axiom(tmp_path, axiom, prover):
    _solve_without(tmp_path, PAIRS[axiom][0], axiom, "policy.logic", prover)


@pytest.mark.ontologic
@needs_ontologic
@pytest.mark.parametrize("prover", PROVERS)
@pytest.mark.parametrize("name", MINIMAL)
def test_conflict_needs_each_of_its_own_axioms(tmp_path, name, prover):
    axioms = _axiom_names(DIR / name)
    assert axioms
    for axiom in axioms:
        _solve_without(tmp_path, name, axiom, name, prover)


@pytest.mark.parametrize("text", ["(import)", "(def-concept)", "(def-relation)", "(def-property)",
                                  "(def-individual)", "(def-axiom)", "(import ())", "(def-concept (a))",
                                  '(def-axiom "a" (forall (()) x))', "(def-concept a", ")", '(def-concept a) "',
                                  "", "; only a comment"])
def test_a_malformed_logic_file_is_an_error_that_names_it(tmp_path, text):
    path = tmp_path / "bad.logic"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(CatalogError, match="bad.logic"):
        undeclared_names(path)
