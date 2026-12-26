"""The bar for a domain: each check is shown to fire on a small broken copy of a module."""
import json
import re

import pytest
from rdflib import Graph

from ontology_catalog import bar, checks, cli
from ontology_catalog.catalog import Catalog
from conftest import ROOT

HELD = ["code-weakness", "control-assurance", "scholarly"]
FIXTURES = "examples/fixtures/scholarly"
QUERIES = "queries/scholarly"
TURTLE = "ontologies/tier3/scholarly/scholarly.ttl"
SHAPES = "shapes/scholarly.shacl.ttl"
EXAMPLE = "examples/tier4/reading-shelf.ttl"


def _edit(root, rel, old, new):
    path = root / rel
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{old!r} is not in {rel}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _append(root, rel, text):
    with (root / rel).open("a", encoding="utf-8") as f:
        f.write("\n" + text + "\n")


def _found(root, module="scholarly", example_findings=()):
    cat = Catalog(root)
    graphs, parse = checks.parse_modules(cat)
    assert parse == []
    return bar.check_module(cat, module, graphs, list(example_findings))


def _assert_finding(found, item, rel, words):
    hits = [f for f in found if f.item == item and f.where == rel and words in f.message]
    assert hits, [str(f) for f in found]
    assert str(hits[0]).startswith(f"[bar item {item}] {hits[0].module}: {rel}: ")


def test_only_the_three_new_modules_are_held_to_the_bar(cat):
    assert [m.id for m in bar.held(cat)] == HELD


def test_the_real_catalog_has_no_bar_finding(cat, graphs):
    assert [str(f) for f in bar.check_bar(cat, graphs, [])] == []


def test_item1_a_sixth_question(catalog_copy):
    _edit(catalog_copy, "docs/scholarly.md", "Not asked:", "6. A sixth question?\n\nNot asked:")
    _assert_finding(_found(catalog_copy), 1, "docs/scholarly.md", "6 numbered questions")


def test_item1_no_section(catalog_copy):
    _edit(catalog_copy, "docs/scholarly.md", "## Competency questions", "## Questions")
    _assert_finding(_found(catalog_copy), 1, "docs/scholarly.md", "no \"Competency questions\" section")


def test_item2_a_second_label(catalog_copy):
    _append(catalog_copy, TURTLE, 'sch:Note rdfs:label "another name" .')
    _assert_finding(_found(catalog_copy), 2, TURTLE, "2 labels")


def test_item3_a_copied_external_term(catalog_copy):
    _append(catalog_copy, TURTLE, 'cco:ont00000958 rdfs:label "copied"@en .')
    _assert_finding(_found(catalog_copy), 3, TURTLE, "ont00000958")


def test_item3_a_term_from_an_unknown_vocabulary(catalog_copy):
    _append(catalog_copy, TURTLE, "sch:Note rdfs:subClassOf <https://schema.org/CreativeWork> .")
    _assert_finding(_found(catalog_copy), 3, TURTLE, "schema.org/CreativeWork")


def test_item3_shapes_use_a_module_that_is_not_imported(catalog_copy):
    _append(catalog_copy, SHAPES,
            "schs:WorkShape sh:class <https://bsommers.github.io/ontology-catalog/tier2/assessment#Finding> .")
    _assert_finding(_found(catalog_copy), 3, SHAPES, "does not import")


def test_item5_a_rule_without_a_fixture(catalog_copy):
    path = next(p for p in sorted((catalog_copy / FIXTURES).glob("*.ttl"))
                if p.read_text().startswith("# breaks: NoCredit\n"))
    path.unlink()
    _assert_finding(_found(catalog_copy), 5, SHAPES, "NoCredit has no broken example")


def test_item5_a_fixture_naming_no_rule(catalog_copy):
    path = sorted((catalog_copy / FIXTURES).glob("*.ttl"))[0]
    path.write_text("# breaks: NoSuchRule\n", encoding="utf-8")
    _assert_finding(_found(catalog_copy), 5, f"{FIXTURES}/{path.name}", "NoSuchRule")


def test_item5_no_rule_at_all(catalog_copy):
    (catalog_copy / SHAPES).write_text("@prefix sh: <http://www.w3.org/ns/shacl#> .\n", encoding="utf-8")
    _assert_finding(_found(catalog_copy), 5, SHAPES, "no named rule")


def test_item5_no_example(catalog_copy):
    (catalog_copy / EXAMPLE).unlink()
    _assert_finding(_found(catalog_copy), 5, "examples/tier4", "no example")


def test_item5_an_example_that_does_not_conform(catalog_copy):
    failed = checks.Finding("shacl", EXAMPLE, "report")
    _assert_finding(_found(catalog_copy, example_findings=[failed]), 5, EXAMPLE, "does not conform")


def test_item6_a_question_without_a_query(catalog_copy):
    next((catalog_copy / QUERIES).glob("cq3-*.rq")).unlink()
    found = _found(catalog_copy)
    _assert_finding(found, 6, QUERIES, "question 3 has 0 query files")
    _assert_finding(found, 6, f"{QUERIES}/expected.json", "has no query")


def test_item6_a_query_without_an_expected_answer(catalog_copy):
    (catalog_copy / QUERIES / "cq5-extra.rq").write_text("SELECT * WHERE { ?s ?p ?o }\n", encoding="utf-8")
    found = _found(catalog_copy)
    _assert_finding(found, 6, f"{QUERIES}/cq5-extra.rq", "no expected answer")
    _assert_finding(found, 6, QUERIES, "question 5 has 2 query files")


@pytest.mark.parametrize("line, words", [
    ("<https://build01.corp.internal/x> a sch:Work .", "build01.corp.internal"),
    ("# see https://example.org@real-host.io/x", "real-host.io"),
    ("# ask someone@corp.io", "email address"),
    ("# ran on 10.1.2.3", "IPv4 address 10.1.2.3"),
    ('# password = "hunter2"', "credential"),
    ('# API_KEY: abc123', "credential"),
    ("# -----BEGIN RSA PRIVATE KEY-----", "credential"),
])
@pytest.mark.parametrize("where", ["example", "fixture"])
def test_item7_real_looking_data(catalog_copy, where, line, words):
    rel = EXAMPLE if where == "example" else f"{FIXTURES}/{sorted((catalog_copy / FIXTURES).glob('*.ttl'))[0].name}"
    _append(catalog_copy, rel, line)
    _assert_finding(_found(catalog_copy), 7, rel, words)


def test_item7_allows_invented_data(catalog_copy):
    _append(catalog_copy, EXAMPLE, "# https://a.example.org/x http://example.com http://127.0.0.1:80 192.0.2.7 "
                                   "a@example.org ex:secret-finding http://purl.org/dc/terms/title")
    assert _found(catalog_copy) == []


def test_item8_an_undeclared_logic_name(catalog_copy):
    _append(catalog_copy, "logic/control-assurance/policy.logic",
            '(def-axiom "typo" (forall (x) (implies (ca:Contrl x) (ca:Control x))))')
    _assert_finding(_found(catalog_copy, "control-assurance"), 8, "logic/control-assurance/policy.logic",
                    "ca:Contrl")


def test_item8_stale_declarations(catalog_copy):
    _append(catalog_copy, "logic/control-assurance/declarations.logic", "; edited")
    _assert_finding(_found(catalog_copy, "control-assurance"), 8, "logic/control-assurance/declarations.logic",
                    "stale")


def test_item9_a_missing_result(catalog_copy):
    rel = "logic/control-assurance/results.txt"
    path = catalog_copy / rel
    path.write_text(re.sub(r"^policy\.logic \[cvc5\].*\n", "", path.read_text(), flags=re.M))
    _assert_finding(_found(catalog_copy, "control-assurance"), 9, rel, "policy.logic with cvc5")


def test_item9_a_conflict_that_passed(catalog_copy):
    rel = "logic/control-assurance/results.txt"
    _edit(catalog_copy, rel, "conflict-software-met.logic [z3] exit 1", "conflict-software-met.logic [z3] exit 0")
    _assert_finding(_found(catalog_copy, "control-assurance"), 9, rel, "conflict-software-met.logic with z3")


def test_item9_no_conflict_file(catalog_copy):
    for p in (catalog_copy / "logic/control-assurance").glob("conflict-*.logic"):
        p.unlink()
    _assert_finding(_found(catalog_copy, "control-assurance"), 9, "logic/control-assurance", "no conflict file")


def test_size_is_a_notice(catalog_copy):
    for i in range(6):
        _append(catalog_copy, TURTLE, f'sch:Extra{i} a owl:Class ; rdfs:subClassOf sch:Work ; '
                                      f'rdfs:label "x{i}"@en ; skos:definition "x"@en .')
    cat = Catalog(catalog_copy)
    graphs, _ = checks.parse_modules(cat)
    assert any(n.startswith("scholarly: ") and "named classes" in n for n in bar.notices(cat, graphs))
    assert _found(catalog_copy) == []


def test_check_runs_the_bar(catalog_copy, monkeypatch, capsys):
    _edit(catalog_copy, "docs/scholarly.md", "Not asked:", "6. A sixth question?\n\nNot asked:")
    monkeypatch.setenv("OCAT_ROOT", str(catalog_copy))
    assert cli.main(["check", "--json"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert [(f["check"], f["item"], f["module"]) for f in out["findings"]] == [("bar", 1, "scholarly"), ("bar", 6, "scholarly")]
    assert out["notices"] == []


def _items(out: str) -> dict[int, str]:
    states = "met|not met|not checked from files|not held to the bar"
    return {int(n): s for n, s in re.findall(rf"^  item (\d)  ({states})  ", out, re.M)}


def test_bar_command_for_a_held_module(monkeypatch, capsys):
    monkeypatch.setenv("OCAT_ROOT", str(ROOT))
    assert cli.main(["bar", "scholarly"]) == 0
    items = _items(capsys.readouterr().out)
    assert items == {1: "met", 2: "met", 3: "met", 4: "not checked from files", 5: "met", 6: "met", 7: "met",
                     8: "not held to the bar", 9: "not held to the bar"}


def test_bar_command_for_every_module(monkeypatch, capsys, cat):
    monkeypatch.setenv("OCAT_ROOT", str(ROOT))
    assert cli.main(["bar"]) == 0
    out = capsys.readouterr().out
    for mod in cat.modules.values():
        assert (f"\n{mod.id} " in "\n" + out) == (mod.tier == "3"), mod.id
    assert "repo-ecosystem (not held to the bar)" in out


def test_bar_command_fails_for_a_failed_item(catalog_copy, monkeypatch, capsys):
    next((catalog_copy / QUERIES).glob("cq3-*.rq")).unlink()
    monkeypatch.setenv("OCAT_ROOT", str(catalog_copy))
    assert cli.main(["bar", "scholarly"]) == 1
    assert _items(capsys.readouterr().out)[6] == "not met"


def test_bar_command_wants_a_tier3_module(monkeypatch, capsys):
    monkeypatch.setenv("OCAT_ROOT", str(ROOT))
    assert cli.main(["bar", "assessment"]) == 2
    assert cli.main(["bar", "nothing"]) == 2
