"""The bar for a domain: each check is shown to fire on a small broken copy of a module."""
import json
import os
import re
import shutil
import time

import pytest

from ontology_catalog import bar, bar_data, checks, cli, generate, logic
from ontology_catalog.catalog import Catalog, CatalogError
from conftest import ROOT

HELD = ["music-production", "code-weakness", "control-assurance", "scholarly", "agent-capability",
        "message-routing"]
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


def test_only_the_newer_modules_are_held_to_the_bar(cat):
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
    path.write_text("# breaks: NoSuchRule\n<https://example.org/a> a <https://example.org/B> .\n", encoding="utf-8")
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
    ("# see https://example.org@real-host.io/x", "real-host.io/x is not an example"),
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
    assert not [n for n in out["notices"] if n.startswith("scholarly: ")]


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


# Item 3: every IRI in the ontology and shapes files is judged.

BOOK = "<https://schema.org/Book>"


@pytest.mark.parametrize("turtle", [
    f"sch:related a owl:ObjectProperty ; rdfs:domain [ a owl:Class ; owl:unionOf (sch:Work {BOOK}) ] .",
    "sch:related a owl:ObjectProperty ; owl:inverseOf <https://schema.org/about> .",
    f"sch:Note owl:disjointUnionOf ({BOOK} sch:Work) .",
    'sch:Note sch:note "x"^^<https://schema.org/Text> .',
    "sch:Note rdfs:seeAlso <http://purl.obolibrary.org/obo/IAO_0000030> .",
])
def test_item3_a_foreign_term_anywhere_in_the_ontology(catalog_copy, turtle):
    _append(catalog_copy, TURTLE, turtle)
    found = _found(catalog_copy)
    assert [f for f in found if f.item == 3 and f.where == TURTLE
            and ("schema.org" in f.message or "IAO_0000030" in f.message)], [str(f) for f in found]


@pytest.mark.parametrize("old, new, iri", [
    ("schs:WorkShape a sh:NodeShape ;", f"schs:WorkShape a sh:NodeShape ;\n    sh:targetClass {BOOK} ;",
     "schema.org/Book"),
    ("sh:path <http://www.w3.org/2000/01/rdf-schema#label> ;", "sh:path <http://xmlns.com/foaf/0.1/name> ;",
     "foaf/0.1/name"),
])
def test_item3_a_foreign_term_in_the_shapes(catalog_copy, old, new, iri):
    _edit(catalog_copy, SHAPES, old, new)
    _assert_finding(_found(catalog_copy), 3, SHAPES, iri)


def test_item3_a_term_copied_under_its_own_label(catalog_copy):
    _append(catalog_copy, TURTLE,
            'sch:InformationContentEntity a owl:Class ; rdfs:subClassOf cco:ont00000958 ; '
            'rdfs:label "Information   Content entity"@en ; skos:definition "x"@en .')
    found = _found(catalog_copy)
    _assert_finding(found, 3, TURTLE, "ont00000958")
    _assert_finding(found, 3, TURTLE, "scholarly#InformationContentEntity")


def test_item3_a_property_with_an_imported_label_is_a_notice(catalog_copy):
    _append(catalog_copy, TURTLE,
            'sch:capabilityOf a owl:ObjectProperty ; rdfs:label "Capability  of"@en ; '
            'skos:definition "x capability of y iff x is said of y."@en .')
    cat = Catalog(catalog_copy)
    graphs, parse = checks.parse_modules(cat)
    assert parse == []
    notices = bar.notices(cat, graphs)
    assert any("scholarly#capabilityOf" in n and "ont00001889" in n for n in notices)
    assert not any("copied" in f.message or "capabilityOf" in f.message
                   for f in bar.check_module(cat, "scholarly", graphs, []))


def test_the_catalog_has_no_notice(cat, graphs):
    assert bar.notices(cat, graphs) == []


# Item 7: addresses.

def _private(root, line, rel=EXAMPLE):
    _append(root, rel, line)
    return [f for f in _found(root) if f.item == 7]


@pytest.mark.parametrize("address, words", [
    ("postgres://admin:hunter2@db.corp.local/x", "db.corp.local"),
    ("postgres://admin:hunter2@db.corp.local/x", "password"),
    ("ftp://files.corp.local/x", "files.corp.local"),
    ("ssh://git@build01.corp.local/x", "build01.corp.local"),
    ("https://admin:hunter2@example.org/x", "password"),
    ("https://evil.io\\@example.org/", "backslash"),
    ("http://a@b@real-host.io/", "real-host.io/ is not an example"),
    ("https://example.org.evil.test.real-host.io/", "real-host.io"),
    ("https://notexample.org/", "notexample.org"),
    ("https://doi.org/10.55555/x", "doi.org"),
    ("https://schema.org/Book", "schema.org"),
])
def test_item7_a_real_looking_address(catalog_copy, address, words):
    found = _private(catalog_copy, f"# {address}")
    assert any(words in f.message for f in found), [str(f) for f in found]


@pytest.mark.parametrize("line", [
    "# see http://example.com.", "# (http://example.com)", "# http://example.com, then",
    "# [x](https://example.org)", "# <http://example.com>.", "# https://www.w3.org/TR/",
    "# http://localhost:8080/x http://a.example.com https://b.example.net/ http://x.test http://y.invalid",
    "# http://z.example/ http://app.localhost/ http://[::1]:80/ http://[2001:db8::1]/",
    'ex:x rdfs:comment "see http://example.com\\nand more" .',
])
def test_item7_an_example_address_is_allowed(catalog_copy, line):
    assert [str(f) for f in _private(catalog_copy, line)] == []


def test_item7_a_module_can_list_more_hosts(catalog_copy):
    _set_module(catalog_copy, "scholarly", bar_hosts=["schema.org"])
    assert [str(f) for f in _private(catalog_copy, "# https://schema.org/Book")] == []


@pytest.mark.parametrize("line, words", [
    ("# mailto:someone@corp.io", "email address"),
    ("# 192.0.2.7 in ip_10.1.2.3", "10.1.2.3"),
    ("# ip_10.1.2.3", "10.1.2.3"),
    ("# v10.1.2.3", "10.1.2.3"),
    ("# version 1.2.3.4", "1.2.3.4"),
    ("# 192.0.3.1", "192.0.3.1"),
    ("# 128.0.0.1", "128.0.0.1"),
    ("# fd12:3456:789a::1", "fd12:3456:789a::1"),
    ("# 2606:4700:4700::1111", "2606:4700:4700::1111"),
    ("# addr:fd00::1.", "fd00::1"),
])
def test_item7_more_addresses(catalog_copy, line, words):
    found = _private(catalog_copy, line)
    assert any(words in f.message for f in found), [str(f) for f in found]


@pytest.mark.parametrize("line", [
    "# 192.0.2.0 192.0.2.255 198.51.100.7 203.0.113.9 127.255.255.254",
    "# 2001:db8::1 2001:db8:ffff::1 ::1 at 12:30:00 std::cout Foo::add",
    "sch:a sch:b sch:c . # ex:dead:beef",
])
def test_item7_allows_documentation_ranges(catalog_copy, line):
    assert [str(f) for f in _private(catalog_copy, line)] == []


def _fake(*parts):
    """A made-up secret, built here so that no file holds anything a scanner would flag."""
    return "".join(parts)


@pytest.mark.parametrize("line", [
    "# passwd=abc123", "# pwd: abc123", "# AWS_SECRET_ACCESS_KEY=abcd12", "# access_key = abcd12",
    "# clientSecret: abcd12", '# {"password": "abcd12"}', '# password = "x1y2z3"', "# token: abc123",
    'ex:n rdfs:comment "token: abc123" .', "# password=abc123; next",
    "# Authorization: Bearer " + _fake("eyJ", "invented"),
    "# Authorization: " + _fake("invented", "value"),
    "# " + _fake("AKIA", "INVENTEDEXAMPLE0"),
    "# " + _fake("gh", "p_", "invented" * 5),
    "# " + _fake("eyJ", "invented.", "eyJinvented.", "invented"),
    "# the api key is " + "0123456789abcdef" * 2,
    "# secret " + "aB3" * 12,
    "# -----BEGIN " + "PRIVATE KEY-----",
])
def test_item7_a_credential(catalog_copy, line):
    found = _private(catalog_copy, line)
    assert any("credential" in f.message for f in found), [str(f) for f in found]


@pytest.mark.parametrize("turtle", [
    'ex:n ex:hasPassword """hunter2""" .', 'ex:n ex:apiToken "abc123" .', 'ex:n ex:clientSecret "abc123" .',
    'ex:n ex:credential "abc123" .',
])
def test_item7_a_property_that_holds_a_credential(catalog_copy, turtle):
    found = _private(catalog_copy, "@prefix ex: <https://example.org/t/> .\n" + turtle)
    assert any("credential" in f.message for f in found), [str(f) for f in found]


@pytest.mark.parametrize("line", [
    'sch:x rdfs:label "Token: design and lifetime" .', 'sch:x rdfs:label "Password: a history" .',
    'sch:x rdfs:label "What is a secret \'sharing\' scheme" .', "# secretary: Bob",
    "# the token bucket " + "a" * 40,
])
def test_item7_an_innocent_label(catalog_copy, line):
    assert [str(f) for f in _private(catalog_copy, line)] == []


@pytest.mark.parametrize("unit", ["a.", "a", "1.", "a@", "a@b.", "token:", "secret ", "f:", "a://", "http://a "])
def test_item7_a_long_line_is_quick(cat, unit):
    line = (unit * 200_000)[:200_000]
    start = time.monotonic()
    bar_data.line_problems(line, frozenset())
    assert time.monotonic() - start < 1


# catalog.json

def _set_module(root, module, **fields):
    data = json.loads((root / "catalog.json").read_text())
    for m in data["modules"]:
        if m["id"] == module:
            m.update(fields)
    (root / "catalog.json").write_text(json.dumps(data))


# Items 1 and 6.

def _questions(root, block, heading="## Competency questions"):
    path = root / "docs/scholarly.md"
    path.write_text(f"# S\n\n{heading}\n\n{block}\n\n## Next\n", encoding="utf-8")
    return [f for f in _found(root) if f.item in (1, 6)]


def _numbered(*numbers, text="Which works exist?"):
    return "\n".join(f"{n}. {text}" for n in numbers)


@pytest.mark.parametrize("block, words", [
    (_numbered(1, 2, 7, 4, 5), "numbered 1, 2, 7, 4, 5"),
    (_numbered(1, 1, 1, 1, 1), "numbered 1, 1, 1, 1, 1"),
    ("```\n" + _numbered(1, 2, 3, 4, 5) + "\n```", "0 numbered questions"),
    ("<!--\n" + _numbered(1, 2, 3, 4, 5) + "\n-->", "0 numbered questions"),
    (_numbered(1, 2, 3, 4, 5, text="?"), "fewer than three words"),
    (_numbered(1, 2), "2 numbered questions"),
])
def test_item1_a_bad_question_list(catalog_copy, block, words):
    found = _questions(catalog_copy, block)
    assert any(f.item == 1 and words in f.message for f in found), [str(f) for f in found]


@pytest.mark.parametrize("heading", ["## Competency Questions", "## Competency questions:"])
def test_item1_the_heading_in_other_forms(catalog_copy, heading):
    assert [str(f) for f in _questions(catalog_copy, _numbered(1, 2, 3, 4, 5), heading)] == []


@pytest.mark.parametrize("how", ["no section", "no file"])
def test_item6_one_finding_without_questions(catalog_copy, how):
    if how == "no file":
        (catalog_copy / "docs/scholarly.md").unlink()
    else:
        _edit(catalog_copy, "docs/scholarly.md", "## Competency questions", "## Questions")
    found = [f for f in _found(catalog_copy) if f.item == 6]
    assert len(found) == 1 and "no questions" in found[0].message, [str(f) for f in found]


def _cq1(root):
    return next((root / QUERIES).glob("cq1-*.rq"))


@pytest.mark.parametrize("text", ["", "  \n", "# SELECT\n", "PREFIX a: <https://example.org/ASK#>\n",
                                  "CONSTRUCT WHERE { ?s ?p ?o }\n"])
def test_item6_a_query_that_asks_nothing(catalog_copy, text):
    path = _cq1(catalog_copy)
    path.write_text(text, encoding="utf-8")
    _assert_finding(_found(catalog_copy), 6, f"{QUERIES}/{path.name}", "no SELECT or ASK")


def _answer(root, value):
    path = root / QUERIES / "expected.json"
    data = json.loads(path.read_text())
    data[_cq1(root).stem] = value
    path.write_text(json.dumps(data))


@pytest.mark.parametrize("value", [None, "", {}, "rows", 3, True, ["a"]])
def test_item6_an_expected_answer_of_the_wrong_kind(catalog_copy, value):
    _answer(catalog_copy, value)
    _assert_finding(_found(catalog_copy), 6, f"{QUERIES}/expected.json", _cq1(catalog_copy).stem)


def test_item6_no_rows_is_an_answer(catalog_copy):
    _answer(catalog_copy, [])
    assert _found(catalog_copy) == []


def test_item6_ask_is_answered_by_true_or_false(catalog_copy):
    _cq1(catalog_copy).write_text("ASK { ?s ?p ?o }\n", encoding="utf-8")
    _answer(catalog_copy, False)
    assert _found(catalog_copy) == []


# Item 5.

def _fixture(root):
    return sorted((root / FIXTURES).glob("*.ttl"))[0]


@pytest.mark.parametrize("body, words", [("<a> <b> .\n", "not valid Turtle"), ("", "no triple")])
def test_item5_a_fixture_without_data(catalog_copy, body, words):
    path = _fixture(catalog_copy)
    path.write_text(path.read_text().splitlines()[0] + "\n" + body, encoding="utf-8")
    _assert_finding(_found(catalog_copy), 5, f"{FIXTURES}/{path.name}", words)


@pytest.mark.parametrize("shape, rule", [
    ("schs:NamedDirect a sh:NodeShape ; sh:targetClass sch:Work ; sh:nodeKind sh:IRI .", "NamedDirect"),
    ("schs:Lone a sh:PropertyShape ; sh:targetClass sch:Work ; sh:path sch:title ; sh:maxCount 1 .", "Lone"),
])
def test_item5_a_named_shape_with_its_own_constraint_is_a_rule(catalog_copy, shape, rule):
    _append(catalog_copy, SHAPES, shape)
    _assert_finding(_found(catalog_copy), 5, SHAPES, f"{rule} has no broken example")


def test_item5_a_helper_shape_is_not_a_rule(catalog_copy):
    _append(catalog_copy, SHAPES, "schs:Helper a sh:NodeShape ; sh:nodeKind sh:IRI .\n"
                                  "schs:WorkShape sh:node schs:Helper .")
    assert not [f for f in _found(catalog_copy) if "Helper has no" in f.message]


def _deep(root, merged, keep):
    """Run the deep check with only the named fixtures, which keeps it quick."""
    for p in (root / FIXTURES).glob("*.ttl"):
        if p.stem not in keep:
            p.unlink()
    return bar.deep_check(Catalog(root), "scholarly", merged)


def test_deep_passes_a_fixture_that_breaks_its_rule(catalog_copy, merged):
    assert _deep(catalog_copy, merged, ["date-with-slashes", "work-without-credit"]) == []


@pytest.mark.parametrize("old, new, words", [
    (' ; sch:publicationDate "2026/05"', "", ["conforms"]),
    ("# breaks: PublicationDateForm", "# breaks: WorkLabel", ["does not break WorkLabel", "also breaks"]),
    ('rdfs:label "invented work a" ; ', "", ["also breaks WorkLabel"]),
])
def test_deep_reports_a_fixture(catalog_copy, merged, old, new, words):
    rel = f"{FIXTURES}/date-with-slashes.ttl"
    _edit(catalog_copy, rel, old, new)
    found = _deep(catalog_copy, merged, ["date-with-slashes"])
    for w in words:
        _assert_finding(found, 5, rel, w)


def test_deep_only_on_request(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(bar, "deep_check", lambda cat, mid, merged: calls.append(mid) or [])
    monkeypatch.setenv("OCAT_ROOT", str(ROOT))
    assert cli.main(["bar", "scholarly"]) == 0
    assert calls == [] and "--deep" in capsys.readouterr().out
    assert cli.main(["bar", "--deep", "scholarly"]) == 0
    assert calls == ["scholarly"] and "--deep" not in capsys.readouterr().out


# Items 8 and 9, and the logic flag.

LOGIC = "logic/control-assurance"


@pytest.mark.parametrize("name, change, words", [
    ("policy.logic", lambda t: t + "\n(def-axiom \"x\" (forall (x) (ca:Control x))\n", "unbalanced"),
    ("policy.logic", lambda t: t + "\n)\n", "unbalanced"),
    ("policy.logic", lambda t: t + '\n(def-axiom "x (ca:Control x))\n', "unterminated"),
    ("conflict-software-met.logic", lambda t: "", "empty"),
    ("conflict-software-met.logic", lambda t: "; nothing\n", "empty"),
    ("policy.logic", lambda t: t + "\n(import)\n", "malformed"),
    ("policy.logic", lambda t: t + "\n(def-concept)\n", "malformed"),
    ("policy.logic", lambda t: t + "\n(def-axiom (forall (()) x))\n", "malformed"),
])
def test_item8_a_broken_logic_file(catalog_copy, name, change, words):
    path = catalog_copy / LOGIC / name
    path.write_text(change(path.read_text()), encoding="utf-8")
    found = _found(catalog_copy, "control-assurance")
    assert any(f.item == 8 and words in f.message and name in f"{f.where} {f.message}" for f in found), \
        [str(f) for f in found]


@pytest.mark.parametrize("how", ["missing", "empty"])
def test_the_logic_folder_of_a_module_with_logic_cannot_go(catalog_copy, how):
    shutil.rmtree(catalog_copy / LOGIC)
    if how == "empty":
        (catalog_copy / LOGIC).mkdir()
    _assert_finding(_found(catalog_copy, "control-assurance"), 8, LOGIC, "missing or empty")
    cat = Catalog(catalog_copy)
    states = {i: s for i, s, _ in bar.status(cat, cat.modules["control-assurance"],
                                             _found(catalog_copy, "control-assurance"))}
    assert states[8] == "not met"


# Item 4 is about the module's own files and those it imports.

@pytest.mark.parametrize("rel, hit", [
    ("ontologies/tier3/security/code-weakness.ttl", False),
    ("ontologies/tier2/information-asset.ttl", True),
    (TURTLE, True), (EXAMPLE, True), (f"{FIXTURES}/x.ttl", True), ("docs/scholarly.md", True),
    ("docs/code-weakness.md", False),
])
def test_item4_counts_only_the_module_and_its_imports(cat, rel, hit):
    finding = checks.Finding("x", rel, "y")
    states = {i: s for i, s, _ in bar.status(cat, cat.modules["scholarly"], [finding])}
    assert (states[4] == "not met") == hit


def test_bar_command_counts_findings_elsewhere(catalog_copy, monkeypatch, capsys):
    _append(catalog_copy, "ontologies/tier3/security/code-weakness.ttl",
            "cw:Extra a owl:Class .")
    monkeypatch.setenv("OCAT_ROOT", str(catalog_copy))
    assert cli.main(["bar", "scholarly"]) == 0
    out = capsys.readouterr().out
    assert re.search(r"item 4 .*\d+ findings elsewhere", out), out


# No file that is read can cause a traceback.

def _spoil(path, how):
    if how == "bytes":
        path.write_bytes(b"\xff\xfe\x00bad")
    elif how == "mode":
        path.chmod(0)
        if os.access(path, os.R_OK):
            pytest.skip("this user reads any file")
    else:
        path.write_text("<a> <b> .\n{", encoding="utf-8")


SPOILED = [
    "docs/scholarly.md", TURTLE, SHAPES, EXAMPLE, f"{FIXTURES}/date-with-slashes.ttl",
    f"{QUERIES}/expected.json", f"{QUERIES}/cq1-works-on-a-topic.rq", f"{LOGIC}/policy.logic",
    f"{LOGIC}/declarations.logic", f"{LOGIC}/results.txt", "mappings/game-factory-lines.json",
    "sources/game-factory/sources.lock.json", "sources/game-factory/action-catalog/actions.json",
    "ontologies/tier3/game/game-core.ttl", "catalog.json",
]


@pytest.mark.parametrize("how", ["bytes", "mode", "syntax"])
@pytest.mark.parametrize("rel", SPOILED)
def test_a_spoiled_file_is_named_and_not_a_traceback(catalog_copy, monkeypatch, capsys, rel, how):
    if how == "syntax" and rel.endswith((".md", ".txt")):
        pytest.skip("any text is well formed here")
    _spoil(catalog_copy / rel, how)
    monkeypatch.setenv("OCAT_ROOT", str(catalog_copy))
    monkeypatch.setattr(checks, "shacl_validate", lambda *a: (True, ""))  # keeps the test quick
    assert cli.main(["check"]) in (1, 2)
    out = capsys.readouterr()
    assert rel.rsplit("/", 1)[-1] in out.out + out.err
    # ocat bar fails only if the file concerns the module, and never with a traceback
    assert cli.main(["bar", "control-assurance" if "logic" in rel else "scholarly"]) in (0, 1, 2)


def test_item2_an_ungrounded_class(catalog_copy, monkeypatch, capsys):
    _append(catalog_copy, TURTLE, 'sch:Loose a owl:Class ; rdfs:label "a loose class"@en ; skos:definition "x"@en .')
    monkeypatch.setenv("OCAT_ROOT", str(catalog_copy))
    assert cli.main(["bar", "scholarly"]) == 1
    assert _items(capsys.readouterr().out)[2] == "not met"


# Second review, finding 1 and 11: no malformed logic form raises, and each is a finding.

DEEP_LIST = "(" * 5000 + ")" * 5000


@pytest.mark.parametrize("form, head", [
    ("(def-relation r (x) 3)", "def-relation"), ("(def-property p (a b))", "def-property"),
    ("(def-individual i (Concept))", "def-individual"), ("(def-property p)", "def-property"),
    ("(def-relation r)", "def-relation"), ("(())", "list"), ("atom", "atom"), ("(3 x)", "3"),
    (DEEP_LIST, "list"), ('(def-axiom "a" ' + DEEP_LIST + ")", "def-axiom"),
    ('(def-axiom "a" (forall ((x)) x))', "def-axiom"), (f'(import "{"x" * 5000}")', "import"),
])
def test_a_malformed_logic_form_is_a_finding_in_both_commands(catalog_copy, monkeypatch, capsys, form, head):
    _append(catalog_copy, f"{LOGIC}/policy.logic", form)
    found = _found(catalog_copy, "control-assurance")
    assert any(f.item == 8 and "policy.logic" in f.where and head in f.message for f in found), \
        [str(f) for f in found]
    monkeypatch.setenv("OCAT_ROOT", str(catalog_copy))
    assert cli.main(["logic", "control-assurance", "--check"]) == 1
    out = capsys.readouterr().out
    assert "policy.logic" in out and head in out, out


@pytest.mark.parametrize("entry, key", [
    ({"prefixes": []}, "prefixes"), ({"file": 5}, "file"), ({"iri": []}, "iri"), ({"tier": True}, "tier"),
    ({"imports": "bfo"}, "imports"), ({"shapes": [1]}, "shapes"), ({"vendored": "no"}, "vendored"),
    ({"load": 1}, "load"), ({"generated": 1}, "generated"), ({"prefixes": {"a": 1}}, "prefixes"),
    ({"id": 5}, "id"),
])
def test_a_catalog_key_of_the_wrong_type_is_named(catalog_copy, monkeypatch, capsys, entry, key):
    _set_module(catalog_copy, "scholarly", **entry)
    monkeypatch.setenv("OCAT_ROOT", str(catalog_copy))
    for command in (["check"], ["bar"]):
        assert cli.main(command) == 2
        assert f'"{key}"' in capsys.readouterr().err


def test_a_long_exit_code_is_a_finding(catalog_copy):
    rel = f"{LOGIC}/results.txt"
    _append(catalog_copy, rel, "f.logic [z3] exit " + "1" * 5000)
    line = len((catalog_copy / rel).read_text().splitlines()) - 1  # _append ends with a new line
    found = _found(catalog_copy, "control-assurance")
    _assert_finding(found, 9, rel, f"line {line + 1}: the exit code")


@pytest.mark.parametrize("rel", [SHAPES, TURTLE])
@pytest.mark.parametrize("command", [["check"], ["bar", "scholarly"], ["logic", "scholarly"]])
def test_a_list_that_loops_is_a_finding_that_names_the_file(catalog_copy, monkeypatch, capsys, rel, command):
    _append(catalog_copy, rel, "<https://example.org/l> <http://www.w3.org/1999/02/22-rdf-syntax-ns#first> 1 ; "
                               "<http://www.w3.org/1999/02/22-rdf-syntax-ns#rest> <https://example.org/l> .\n"
                               "<https://example.org/n> <http://www.w3.org/ns/shacl#and> <https://example.org/l> ; "
                               "<http://www.w3.org/2002/07/owl#members> <https://example.org/l> ; "
                               "a <http://www.w3.org/2002/07/owl#AllDisjointClasses> .")
    monkeypatch.setenv("OCAT_ROOT", str(catalog_copy))
    code = cli.main(command)
    out = capsys.readouterr()
    if command[0] == "logic" and code == 0:
        return  # that command does not read this file's lists
    assert code in (1, 2) and rel in out.out + out.err, out


def test_a_fixtures_folder_that_cannot_be_read_is_one_finding(catalog_copy):
    folder = catalog_copy / FIXTURES
    folder.chmod(0)
    try:
        if os.access(folder, os.R_OK):
            pytest.skip("this user reads any folder")
        found = _found(catalog_copy)
        assert [(f.item, f.where) for f in found] == [(5, FIXTURES)], [str(f) for f in found]
        assert "cannot be read" in found[0].message
        assert bar.deep_check(Catalog(catalog_copy), "scholarly", None) == []
    finally:
        folder.chmod(0o755)


# Finding 3: every text the bar reads is read in linear time.

HOSTILE = {"dots": ".", "a:": "a:", "at": "@", "scheme": "://", "quote-backslash": '"\\', "one-dot": ".",
           "paren": "(", "hash": "#", "space": " ", "backtick": "`", "heading": "## a ", "comment": "<!--`"}


@pytest.mark.parametrize("unit", HOSTILE)
@pytest.mark.parametrize("rel", ["docs/scholarly.md", f"{QUERIES}/cq1-works-on-a-topic.rq", EXAMPLE,
                                 f"{LOGIC}/policy.logic", f"{QUERIES}/expected.json", f"{LOGIC}/results.txt"])
def test_a_hostile_line_is_quick(cat, rel, unit):
    line = (HOSTILE[unit] * 200_000)[:200_000]
    if unit == "one-dot":
        line = "1. " + line
    start = time.monotonic()
    _read_as_the_bar_does(cat, rel, line)
    assert time.monotonic() - start < 2


def _read_as_the_bar_does(cat, rel, line):
    """Run the part of the bar that reads this kind of file on one line, without touching the catalog."""
    if rel.endswith(".md"):
        bar.question_list("## Competency questions\n\n" + line)
        bar.question_list(line)
    elif rel.endswith(".rq"):
        bar.query_form(line)
        bar.query_form("SELECT * WHERE { " + line)
    elif rel.endswith(".ttl"):
        bar_data.line_problems(line, frozenset())
    elif rel.endswith(".logic"):
        try:
            logic.parse_forms(line, "x.logic")
        except CatalogError:
            pass
    elif rel.endswith(".json"):
        with pytest.raises(ValueError):
            bar.expected_answers(line)
    else:
        bar.recorded_results(line)


@pytest.mark.parametrize("unit", ["a-", "a-a:", '"\\', "a."])
def test_the_shapes_query_text_is_read_in_linear_time(unit):
    start = time.monotonic()
    list(logic.curies((unit * 200_000)[:200_000]))
    assert time.monotonic() - start < 2


# Findings 4 and 5: the value is judged, not its place in the line.

@pytest.mark.parametrize("line", [
    'ex:n rdfs:comment """{"password": "hunter2", "user": "x"}""" .',
    'ex:n rdfs:comment "mysql --password=hunter2 -h db" .', "# password = hunter2 for the db",
    "# --db-password hunter2 -h db", '# password: \\"hunter2\\"', "# passphrase: correct-horse",
    "# api key: abc12345", "# Secret_Key = abc12345", "# privateKey=abc12345", "# access-key: abc12345",
    "# PWD=abcdefghijklmnopqrstu",
])
def test_item7_a_value_that_looks_secret(catalog_copy, line):
    assert any("credential" in f.message for f in _private(catalog_copy, line))


@pytest.mark.parametrize("name", ["apiKey", "pwd", "accessKey", "secretKey", "private_key", "passphrase"])
def test_item7_a_property_named_for_a_key_word(catalog_copy, name):
    found = _private(catalog_copy, f'@prefix zz: <https://example.org/t/> .\nzz:n zz:{name} "hunter2" .')
    assert [f for f in found if "credential" in f.message and name in f.message], [str(f) for f in found]


@pytest.mark.parametrize("line", [
    'sch:x rdfs:label "Token: design" .', 'sch:x rdfs:label "Secret: Santa" .', 'sch:x rdfs:label "Secret: none" .',
    'sch:x rdfs:label "password: required" .', 'sch:x rdfs:label "tokens: 4096" .',
    'sch:x rdfs:label "max_token: 100" .', 'sch:x rdfs:label "credential: passport" .',
    "# password: <your-password>", "# password=${DB_PASSWORD}", "# token: {{ token }}", "# password: ********",
    "# password: xxxxxxxx", "# password: REDACTED", "# password: changeme", "# the --password flag",
    "# password:", "# hunter2",
    '@prefix zz: <https://example.org/t/> .\nzz:n zz:password "required" ; zz:tokenLimit "4096" .',
    '@prefix zz: <https://example.org/t/> .\nzz:n zz:password "<your password>" .',
])
def test_item7_a_value_that_does_not_look_secret(catalog_copy, line):
    assert [str(f) for f in _private(catalog_copy, line)] == []


def test_item7_a_value_on_the_next_line_stays_missed(catalog_copy):
    assert _private(catalog_copy, "# password:\n# hunter2") == []


# Findings 6 and 7: percent-encoding and punctuation after an address.

@pytest.mark.parametrize("line, words", [
    ("<mailto:jane%40corp.io> a sch:Work .", "email address jane@corp.io"),
    ("<mailto:?to=jane%40corp.io> a sch:Work .", "email address jane@corp.io"),
    ("# https://example.org/u/jane%40corp.io", "email address jane@corp.io"),
    ("# https://jane%40corp.io@example.org/", "email address jane@corp.io"),
    ("# http://corp.local%00.example.org/x", "the host is percent-encoded"),
    ("# http://corp.local%2f.example.org/x", "the host is percent-encoded"),
    ("# https://example.org.évil.com/x", "not plain ASCII"),
])
def test_item7_an_encoded_address(catalog_copy, line, words):
    found = _private(catalog_copy, line)
    assert any(words in f.message for f in found), [str(f) for f in found]


@pytest.mark.parametrize("after", ["\u201d", "\u2026", "\u2019s", "--", "\u201d."])
def test_item7_punctuation_after_an_address(catalog_copy, after):
    assert [str(f) for f in _private(catalog_copy, f"# see http://example.com{after}")] == []


# Finding 8: a query that does not parse.

@pytest.mark.parametrize("text", ["SELECT ?x WHERE {", "select", "SELECT ?x WHERE { ?x a no:Prefix }",
                                  "SELECT ?x WHERE { " + "{" * 5000])
def test_item6_a_query_that_does_not_parse(catalog_copy, text):
    path = _cq1(catalog_copy)
    path.write_text(text, encoding="utf-8")
    _assert_finding(_found(catalog_copy), 6, f"{QUERIES}/{path.name}", "parses as SPARQL")


# Finding 9: the question list.

THREE = "Which works exist?"


@pytest.mark.parametrize("block", [
    "\n".join(f"{n}) {THREE}" for n in (1, 2, 3)),
    "\n".join(f"   {n}. {THREE}" for n in (1, 2, 3)),
    f"1. {THREE} `<!--`\n2. {THREE}\n3. {THREE}",
    f"1. {THREE} `` a ` <!-- ``\n2. {THREE}\n3. {THREE}",
    f"````\n```\n4. {THREE}\n```\n````\n\n1. {THREE}\n2. {THREE}\n3. {THREE}",
    f"1. {THREE}\n2. {THREE}\n3. {THREE}\n\n~~~~\n~~~\n4. {THREE}\n~~~~~",
])
def test_item1_other_forms_of_the_list(catalog_copy, block):
    found = [f for f in _questions(catalog_copy, block) if f.item == 1]
    assert found == [], [str(f) for f in found]


@pytest.mark.parametrize("heading", ["### Competency questions", "#### Competency questions"])
def test_item1_a_lower_heading(catalog_copy, heading):
    assert [str(f) for f in _questions(catalog_copy, _numbered(1, 2, 3), heading) if f.item == 1] == []


@pytest.mark.parametrize("block, heading", [("- a b c", "## Competency questions"), ("", "## Other"),
                                            (_numbered(1, 2, 3), "# Competency questions")])
def test_item1_the_finding_says_the_expected_form(catalog_copy, block, heading):
    found = [f for f in _questions(catalog_copy, block, heading) if f.item == 1]
    assert any('"1. ' in f.message and '"1) ' in f.message for f in found), [str(f) for f in found]


# Finding 10: copies under rdfs:label or skos:prefLabel.

@pytest.mark.parametrize("labels", [
    'rdfs:label "information-content  Entity"@en', 'rdfs:label "a new name"@en ; '
    'skos:prefLabel "Information content entity"@en',
])
def test_item3_a_copy_under_another_form_of_the_label(catalog_copy, labels):
    _append(catalog_copy, TURTLE, f'sch:Copy a owl:Class ; rdfs:subClassOf cco:ont00000958 ; {labels} ; '
                                  'skos:definition "x"@en .')
    _assert_finding(_found(catalog_copy), 3, TURTLE, "ont00000958")


# Finding 12: a logic folder without a logic file.

def test_a_folder_with_no_logic_file_is_not_a_companion(catalog_copy):
    folder = catalog_copy / "logic/scholarly"
    folder.mkdir()
    (folder / "README.md").write_text("notes\n")
    assert _found(catalog_copy) == []
    cat = Catalog(catalog_copy)
    states = {i: s for i, s, _ in bar.status(cat, cat.modules["scholarly"], [])}
    assert states[8] == states[9] == "not held to the bar"


# Finding 13: a byte order mark.

@pytest.mark.parametrize("rel", ["docs/scholarly.md", f"{QUERIES}/expected.json", f"{QUERIES}/cq1-works-on-a-topic.rq",
                                 f"{FIXTURES}/date-with-slashes.ttl", EXAMPLE, TURTLE, SHAPES,
                                 f"{LOGIC}/policy.logic", f"{LOGIC}/declarations.logic", f"{LOGIC}/results.txt"])
def test_a_byte_order_mark_is_one_finding(catalog_copy, monkeypatch, capsys, rel):
    path = catalog_copy / rel
    path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
    monkeypatch.setenv("OCAT_ROOT", str(catalog_copy))
    monkeypatch.setattr(checks, "shacl_validate", lambda *a: (True, ""))  # keeps the test quick
    assert cli.main(["check", "--json"]) == 1
    out = json.loads(capsys.readouterr().out)
    mine = [f for f in out["findings"] if f["where"] == rel]
    assert len(mine) == 1 and "byte order mark" in mine[0]["message"] and "remove" in mine[0]["message"], out


# Finding 15: generate writes UTF-8 with \n.

def test_generate_writes_utf8_whatever_the_locale(catalog_copy, monkeypatch):
    calls = []
    cat = Catalog(catalog_copy)
    monkeypatch.setattr(generate, "outputs", lambda cat: {"out.txt": "é\n"})
    monkeypatch.setattr(type(catalog_copy), "write_text", lambda self, text, **kw: calls.append(kw))
    assert generate.write_outputs(cat) == ["out.txt"]
    assert calls == [{"encoding": "utf-8", "newline": "\n"}]
