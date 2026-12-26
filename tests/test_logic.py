"""The logic companion: the generated declarations and, with OntoLogic, the rules and conflicts."""
from __future__ import annotations

import os
import re
import shlex
import subprocess

import pytest

from conftest import ROOT
from ontology_catalog.cli import main
from ontology_catalog.logic import declarations

MODULE = "control-assurance"
DIR = ROOT / "logic" / MODULE
DECLARATIONS = DIR / "declarations.logic"
PROVERS = ("z3", "cvc5")

# file -> the class that must be empty, or None when the file must be consistent
FILES = {
    "declarations.logic": None,
    "policy.logic": None,
    "conflict-software-met.logic": "ex:SoftwareOnlyScan",
    "near-software-met.logic": None,
    "conflict-single-reviewer.logic": "ex:SoloAcceptedMapping",
    "near-single-reviewer.logic": None,
}
PAIRS = (("conflict-software-met.logic", "near-software-met.logic"),
         ("conflict-single-reviewer.logic", "near-single-reviewer.logic"))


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


def test_generation_is_deterministic(cat, text):
    assert declarations(cat, MODULE) == text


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


def test_folder_holds_exactly_the_tested_files():
    assert {p.name for p in DIR.glob("*.logic")} == set(FILES)


def test_axioms_are_named_after_shacl_rules():
    shapes = (ROOT / "shapes/control-assurance.shacl.ttl").read_text()
    names = re.findall(r'\(def-axiom "([^"]+)"', (DIR / "policy.logic").read_text())
    assert set(names) == {"VerdictFromAssessment", "HumanOnly", "AcceptedMappingReviewed", "SecondReviewer"}
    for name in names:
        assert f"cas:{name} a sh:NodeShape" in shapes


@pytest.mark.parametrize("conflict,near", PAIRS)
def test_near_miss_differs_in_one_form(conflict, near):
    a, b = _code(DIR / conflict), _code(DIR / near)
    assert len(a) == len(b)
    assert sum(x != y for x, y in zip(a, b)) == 1


def _solve(name: str, prover: str) -> tuple[int, str]:
    cmd = [*shlex.split(os.environ["ONTOLOGIC"]), "-i", str(DIR / name), "--solve", "-p", prover, "-T", "60"]
    run = subprocess.run(cmd, capture_output=True, text=True, timeout=400)
    keys = ("SMT ", "concept", "error:", "not sent")
    lines = [" ".join(line.encode("ascii", "ignore").decode().split())
             for line in (run.stdout + run.stderr).splitlines() if any(k in line for k in keys)]
    lines = [re.sub(r"\S*/(?=[\w.-]+\.logic)", "", line) for line in lines]  # no local paths
    return run.returncode, " | ".join(lines)


@pytest.mark.ontologic
@pytest.mark.skipif(not os.environ.get("ONTOLOGIC"), reason="set ONTOLOGIC to the ontologic-exe command")
@pytest.mark.parametrize("prover", PROVERS)
@pytest.mark.parametrize("name", FILES)
def test_solver(name, prover):
    code, key = _solve(name, prover)
    empty = FILES[name]
    assert "not sent" not in key, key
    if empty is None:
        assert code == 0 and "All concepts are satisfiable" in key, key
    else:
        assert code == 1 and re.search(rf"empty concept\(s\): {empty}$", key), key
    recorded = (DIR / "results.txt").read_text().splitlines()
    assert f"{name} [{prover}] exit {code}: {key}" in recorded
