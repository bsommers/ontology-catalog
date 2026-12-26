import copy
import json
import os
import subprocess
import sys

import pytest
from rdflib import RDF, RDFS, Graph, Literal, Namespace, URIRef

from conftest import ROOT
from ontology_catalog import reading
from ontology_catalog.checks import shacl_report
from ontology_catalog.cli import main
from ontology_catalog.reading import convert_reading

SCH = Namespace("https://bsommers.github.io/ontology-catalog/tier3/scholarly#")
IA = Namespace("https://bsommers.github.io/ontology-catalog/tier2/information-asset#")
SKOS = Namespace("http://www.w3.org/2004/02/skos/core#")
BASE = "https://example.org/r/"


def doc(doc_id, title=None, doc_type="academic_paper", **more) -> dict:
    d = {"doc_id": doc_id, "title": title or f"Invented work {doc_id}", "doc_type": doc_type,
         "authors": ["Rowan Ashdown"], "identifiers": {}, "relations": [], "reading_status": "to-read",
         "priority": "high", "published_date": "2026", "url": f"https://example.org/w/{doc_id}"}
    d.update(more)
    return d


def corpus(*docs) -> dict:
    return {"corpus_version": "0.1.0", "documents": list(docs)}


def category(path, ids, parent=None, label=None) -> dict:
    return {"path": path, "parent_path": parent, "label": label or path.split(" > ")[-1], "document_ids": ids}


SAMPLE = corpus(
    doc("p1", "Compost heat", identifiers={"arxiv": "2613.00001v2", "venue": "Invented Workshop",
                                           "pdf_url": "https://example.org/w/p1.pdf"},
        authors=["Rowan Ashdown", "Holloway et al.", "Fairweather, Quill", "Quennell, Z. Q."],
        published_date="2026", institutions=["a garden"], content="SECRET abstract", notes="SECRET note",
        tags=["SECRETTAG"]),
    doc("n1", "Notes on soil", "note", authors=[], published_date="",
        relations=[{"relation_type": "REPORTS_ON", "target_doc_id": "p1"},
                   {"relation_type": "CITES", "target_doc_id": "p1"},
                   {"relation_type": "CITES", "target_doc_id": "gone"}]))
TAXONOMY = {"taxonomy_categories": [category("Gardening", ["p1"]),
                                    category("Gardening > Soil", ["p1", "n1", "nowhere"], "Gardening")]}


def convert(cat, *docs, taxonomies=(), base=BASE):
    files = [(f"file{i}.json", d) for i, d in enumerate(docs)]
    return convert_reading(cat, files, taxonomies=list(taxonomies), base=base)


def graph(cat, *docs, **kw) -> tuple[str, Graph]:
    text, errors = convert(cat, *docs, **kw)
    assert errors == []
    return text, Graph().parse(data=text, format="turtle")


def works(g: Graph) -> set:
    return set(g.subjects(RDF.type, SCH.Work)) | set(g.subjects(RDF.type, SCH.Note))


def test_what_is_written(cat, merged):
    text, g = graph(cat, SAMPLE, taxonomies=[TAXONOMY])
    assert len(works(g)) == 2 and len(set(g.subjects(RDF.type, SCH.Note))) == 1
    p1 = g.value(predicate=RDFS.label, object=Literal("Compost heat"))
    assert g.value(p1, SCH.hasKind) == SCH.paper
    assert g.value(p1, SCH.publicationDate) == Literal("2026")
    identifier = g.value(p1, SCH.hasIdentifier)
    assert str(g.value(identifier, IA.identifierText)) == "2613.00001"
    assert g.value(identifier, SCH.inScheme) == SCH.arxiv
    assert {str(a) for a in g.objects(p1, SCH.webAddress)} == {
        "https://example.org/w/p1", "https://example.org/w/p1.pdf", "https://arxiv.org/abs/2613.00001v2"}
    credits = sorted((int(g.value(c, SCH.creditPosition)), str(g.value(c, SCH.creditedName)),
                      g.value(c, SCH.andOthers) is not None) for c in g.subjects(SCH.creditFor, p1))
    assert credits == [(1, "Rowan Ashdown", False), (2, "Holloway et al.", True), (3, "Fairweather, Quill", False),
                       (4, "Quennell, Z. Q.", False)]
    links = {(g.value(x, SCH.hasLinkRelation), g.value(x, SCH.hasLinkBasis))
             for x in g.subjects(RDF.type, SCH.WorkLink)}
    assert links == {(SCH.reportsOn, SCH.asserted), (SCH.relatedTo, SCH.asserted)}
    assert len(list(g.subjects(RDF.type, SCH.TopicAssignment))) == 3
    assert set(g.objects(None, SCH.assignmentMethod)) == {Literal("keyword")}
    assert len(list(g.subject_objects(SKOS.broader))) == 1
    records = list(g.subjects(RDF.type, SCH.ReadingRecord))
    assert len(records) == 2 and len(list(g.objects(None, SCH.listsWork))) == 2
    assert "SECRET" not in text and "garden\"" not in text and "Invented Workshop" not in text
    for counted in ("1 link to a document that is not in its file",
                    "1 topic assignment of a document that is not in its file",
                    "1 dropped identifiers entry venue", "1 document with content (not copied)",
                    "1 document with notes (not copied)", "1 document with tags (not copied)",
                    "1 document with institutions (not copied)"):
        assert f"# {counted}\n" in text, counted
    assert not list(g.subjects(RDF.type, URIRef("https://www.commoncoreontologies.org/ont00001262")))
    conforms, _, report = shacl_report(cat, g, merged)
    assert conforms, report


def test_works_of_two_files_are_one_when_an_identifier_and_the_title_agree(cat, merged):
    a = corpus(doc("x", "Compost  Heat.", identifiers={"arxiv": "2613.00001"}, priority="high"))
    b = corpus(doc("y", "compost heat", identifiers={"arxiv": "2613.00001v3"}, priority="low"))
    text, g = graph(cat, a, b)
    assert len(works(g)) == 1
    assert len(list(g.subjects(RDF.type, SCH.ReadingRecord))) == 2
    assert {str(p) for p in g.objects(None, SCH.priority)} == {"high", "low"}
    assert len(list(g.subjects(RDF.type, SCH.AuthorCredit))) == 1
    assert "# 1 record merged into a work of an earlier file\n" in text
    assert shacl_report(cat, g, merged)[0]


@pytest.mark.parametrize("files", [
    [corpus(doc("x", "one", identifiers={"arxiv": "2613.00001"})), corpus(doc("y", "two", identifiers={"arxiv": "2613.00001"}))],
    [corpus(doc("x", "one", identifiers={"arxiv": "2613.00001"}), doc("y", "one", identifiers={"arxiv": "2613.00001"}))],
])
def test_works_that_share_an_identifier_stay_apart_and_the_rules_report_it(cat, merged, files):
    _, g = graph(cat, *files)
    assert len(works(g)) == 2
    conforms, results, _ = shacl_report(cat, g, merged)
    assert not conforms
    assert {str(o).split("#")[1] for o in results.objects(None, URIRef("http://www.w3.org/ns/shacl#sourceShape"))} == {
        "IdentifierUnique"}


def test_two_records_without_identifier_are_not_merged(cat):
    one = corpus(doc("x", "Same", url="https://example.org/s"))
    two = corpus(doc("y", "Same", url="https://example.org/s"))
    text, g = graph(cat, one, two)
    assert len(works(g)) == 2
    assert "# 1 pair of works left apart though title and address agree, as one or both have no identifier\n" in text


@pytest.mark.parametrize("written, others", [
    ("Rowan Ashdown, Ines Fairweather", False), ("  Ashdown, Rowan ", False), ("Holloway et al.", True),
    ("Holloway, ET AL", True), ("et al.", True), ("Rowan Ashdown and others", True), ("and others", True),
    ("Holloway et. al.", True), ("Holloway Et. Al", True), ("Holloway etal", False), ("Holloway et.al.", False),
    ("A metal. Alder", False), ("Etta Alder", False), ("Bertrand Others", False), ("Petal Alder", False),
])
def test_an_author_string_is_the_name_as_written(cat, written, others):
    _, g = graph(cat, corpus(doc("a", authors=[written])))
    (credit,) = g.subjects(RDF.type, SCH.AuthorCredit)
    assert str(g.value(credit, SCH.creditedName)) == written.strip()
    assert (g.value(credit, SCH.andOthers) is not None) is others


def _identifiers(g: Graph) -> set[tuple[str, str]]:
    return {(str(g.value(i, SCH.inScheme)).split("#")[1], str(g.value(i, IA.identifierText)))
            for i in g.subjects(RDF.type, SCH.ScholarlyIdentifier)}


@pytest.mark.parametrize("doc_type", ["academic_paper", "technical_paper", "technical_article", "note"])
def test_an_isbn_of_what_is_no_book_is_left_out_and_is_no_key(cat, merged, doc_type):
    isbn = {"isbn": "000-0-000000-00-0"}
    text, g = graph(cat, corpus(doc("x", "Same", doc_type, identifiers=isbn), doc("z", "Other", doc_type, identifiers=isbn)),
                    corpus(doc("y", "Same", doc_type, identifiers=isbn)))
    assert _identifiers(g) == set() and len(works(g)) == 3
    assert "# 3 ISBNs of works that are not books (an ISBN names the volume)\n" in text
    assert shacl_report(cat, g, merged)[0]


def test_an_isbn_of_a_book_is_written_without_hyphens_and_spaces(cat, merged, monkeypatch):
    """No doc_type is a book today; this adds one to reach the writing of an ISBN."""
    monkeypatch.setitem(reading.KINDS, "book", "sch:book")
    text, g = graph(cat, corpus(doc("x", "Almanac", "book", identifiers={"isbn": "000-0 000000-00 0"})),
                    corpus(doc("y", "almanac", "book", identifiers={"isbn": "0000000000000"})),
                    corpus(doc("z", "Short", "book", identifiers={"isbn": "00000 000000"})))
    assert _identifiers(g) == {("isbn", "0000000000000")} and len(works(g)) == 2
    assert "# 1 identifier that does not have the form of its scheme\n" in text
    assert shacl_report(cat, g, merged)[0]


@pytest.mark.parametrize("url", [
    "https://doi.org/10.55555/Invented.1", "http://dx.doi.org/10.55555/invented.1",
    "https://DOI.org/10.55555/invented%2E1?utm=x#top",
])
def test_a_doi_is_read_from_a_doi_address_in_lower_case(cat, merged, url):
    text, g = graph(cat, corpus(doc("a", "Same", url=url, identifiers={"doi": "10.55555/INVENTED.1"})),
                    corpus(doc("b", "Same", url=url)))
    assert _identifiers(g) == {("doi", "10.55555/invented.1")}
    assert "# 2 DOIs read from a doi.org address\n" in text
    assert shacl_report(cat, g, merged)[0]


@pytest.mark.parametrize("url", [
    "https://example.org/doi/10.55555/invented.1", "https://doi.org.example.org/10.55555/invented.1",
    "https://example.org/?at=https://doi.org/10.55555/invented.1",
])
def test_a_doi_is_not_read_from_another_address(cat, url):
    text, g = graph(cat, corpus(doc("a", url=url)))
    assert _identifiers(g) == set()
    assert "# 1 address of another host that holds what looks like a DOI, not read\n" in text


@pytest.mark.parametrize("url", [
    "https://doi.org/10.1/short", "https://doi.org/about/10.55555/invented.1", "https://doi.org/10.55555/a%20b",
    "https://doi.org/10.55555/a%00b", "https://doi.org/", "https://[doi.org/10.55555/x",
])
def test_a_doi_address_whose_path_is_no_doi_gives_none(cat, url):
    _, g = graph(cat, corpus(doc("a", url=url)))
    assert _identifiers(g) == set()


def _one(title, doc_id, arxiv="2613.00001", **more):
    return doc(doc_id, title, identifiers={"arxiv": arxiv}, **more)


@pytest.mark.parametrize("files, counted", [
    ([[_one("one", "a"), _one("two", "c")], [_one("one", "b")]], "1 identifier on more than one work (2 works involved)"),
    ([[_one("one", "a"), _one("two", "b")]], "1 identifier on more than one work (2 works involved)"),
    ([[_one("one", "a")], [_one("two", "b")], [_one("three", "c")]],
     "1 identifier on more than one work (3 works involved)"),
    ([[_one("one", "a"), _one("two", "b"), _one("three", "c", "2613.00002"), _one("four", "d", "2613.00002")]],
     "2 identifiers on more than one work (4 works involved)"),
])
def test_identifiers_on_more_than_one_written_work_are_counted(cat, files, counted):
    text, _ = graph(cat, *(corpus(*f) for f in files))
    assert f"# {counted}\n" in text


def test_an_identifier_of_one_merged_work_is_not_counted(cat):
    text, g = graph(cat, corpus(_one("one", "a")), corpus(_one("one", "b")))
    assert len(works(g)) == 1 and "on more than one work" not in text


@pytest.mark.parametrize("one, other, merged_", [
    ("The C language", "The C++ language", False), ("Compost heat", "Compost-heat", False),
    ("Compost heat!", "Compost heat", False), ("Compost heat..", "Compost heat", False),
    ("Compost  Heat.", "compost heat", True), ("Compost heat .", "COMPOST HEAT", True),
])
def test_titles_are_compared_without_case_spacing_and_one_full_stop(cat, one, other, merged_):
    _, g = graph(cat, corpus(_one(one, "a")), corpus(_one(other, "b")))
    assert len(works(g)) == (1 if merged_ else 2)


@pytest.mark.parametrize("declared, url", [
    ("10.55555/Abc/", "https://doi.org/10.55555/abc/"), ("10.55555/abc//", "https://doi.org/10.55555/ABC"),
    (" 10.55555/abc ", "https://doi.org/10.55555/abc%20"),
])
def test_a_doi_has_one_form_wherever_it_comes_from(cat, merged, declared, url):
    _, g = graph(cat, corpus(doc("a", "Same", identifiers={"doi": declared})), corpus(doc("b", "Same", url=url)))
    assert _identifiers(g) == {("doi", "10.55555/abc")} and len(works(g)) == 1


def test_the_output_is_the_same_under_every_hash_seed(tmp_path):
    good, tax = tmp_path / "corpus.json", tmp_path / "tax.json"
    good.write_text(json.dumps(SAMPLE), encoding="utf-8")
    tax.write_text(json.dumps(TAXONOMY), encoding="utf-8")
    command = [sys.executable, "-m", "ontology_catalog.cli", "convert-reading", str(good), str(good),
               "--taxonomy", str(tax), "--taxonomy", str(tax), "--base", BASE]
    runs = [subprocess.run(command, env=os.environ | {"PYTHONHASHSEED": seed}, capture_output=True, cwd=ROOT)
            for seed in ("1", "2", "3")]
    assert all(r.returncode == 0 for r in runs), runs[0].stderr
    assert runs[0].stdout and len({r.stdout for r in runs}) == 1


@pytest.mark.parametrize("change, counted", [
    ({"published_date": "May 2026"}, "1 publication date not written YYYY, YYYY-MM or YYYY-MM-DD"),
    ({"published_date": "2026-02-30"}, "1 publication date not written YYYY, YYYY-MM or YYYY-MM-DD"),
    ({"reading_status": "skimmed"}, "1 reading status that is not known, so no record"),
    ({"reading_status": ""}, "1 document with no reading status, so no record"),
    ({"priority": "urgent"}, "1 priority that is not high, medium or low"),
    ({"url": "not an address"}, "1 address that is not a web address"),
    ({"identifiers": {"arxiv": "soon"}}, "1 identifier that does not have the form of its scheme"),
    ({"authors": ["  "]}, "1 blank author name"),
    ({"relations": [{"relation_type": "LIKES", "target_doc_id": "a"}]}, "1 relation of a type that is not known"),
    ({"relations": [{"relation_type": "CITES", "target_doc_id": "a"}]}, "1 link from a work to itself"),
])
def test_what_cannot_be_written_is_counted(cat, merged, change, counted):
    text, g = graph(cat, corpus(doc("a", **change)))
    assert f"# {counted}\n" in text
    assert shacl_report(cat, g, merged)[0]


@pytest.mark.parametrize("data, message", [
    (None, "expected an object"),
    ([], "expected an object"),
    ({}, "documents: expected a list"),
    ({"documents": []}, "documents: expected a list"),
    ({"documents": [1]}, "documents[0]: expected an object"),
    ({"documents": [{"title": "t", "doc_type": "note"}]}, "documents[0]: doc_id"),
    (corpus(doc("a"), doc("a")), "repeats"),
    (corpus(doc("a", title=" ")), "title"),
    (corpus(doc("a", doc_type="poster")), "doc_type"),
    (corpus(doc("a", identifiers=["x"])), "identifiers"),
    (corpus(doc("a", identifiers={"arxiv": 2613.00001})), "arxiv"),
    (corpus(doc("a", authors="Rowan")), "authors"),
    (corpus(doc("a", authors=[{"name": "x"}])), "authors[0]"),
    (corpus(doc("a", relations={})), "relations"),
    (corpus(doc("a", relations=[{"relation_type": "CITES"}])), "relations[0]"),
    (corpus(doc("a", published_date=2026)), "published_date"),
    (corpus(doc("a", url=["x"])), "url"),
    (corpus(doc("a", title="bad \ud800 text")), "title"),
])
def test_bad_corpus_files_are_rejected(cat, data, message):
    text, errors = convert(cat, data)
    assert text == "" and any(message in e for e in errors), errors


@pytest.mark.parametrize("taxonomy, message", [
    ([], "expected an object"),
    ({}, "taxonomy_categories"),
    ({"taxonomy_categories": [1]}, "taxonomy_categories[0]"),
    ({"taxonomy_categories": [{"label": "x", "document_ids": []}]}, "path"),
    ({"taxonomy_categories": [category("A", []), category("A", [])]}, "repeats"),
    ({"taxonomy_categories": [category("A", "p1")]}, "document_ids"),
    ({"taxonomy_categories": [category("A", [], "Missing")]}, "parent_path"),
])
def test_bad_taxonomy_files_are_rejected(cat, taxonomy, message):
    text, errors = convert(cat, SAMPLE, taxonomies=[taxonomy])
    assert text == "" and any(message in e for e in errors), errors


@pytest.mark.parametrize("base", ["not an iri", "https://example.org/r", "https://example.org/r#/", "", None])
def test_the_base_must_be_an_iri_ending_in_a_slash(cat, base):
    text, errors = convert(cat, SAMPLE, base=base)
    assert text == "" and errors[0].startswith("base:")


def test_one_taxonomy_for_each_file_or_none(cat):
    text, errors = convert(cat, SAMPLE, SAMPLE, taxonomies=[TAXONOMY])
    assert text == "" and "one for each" in errors[0]


ODD = [None, True, 0, -1, 1.5, 10 ** 40, float("nan"), "", " ", "x", "\x00", "\ud800", "a\nb", "<>\"{}", [], [None],
       [[]], ["\ud800"], {}, {"a": None}, {"\ud800": "x"}, {"a\n@prefix": 1}]


def _paths(value, here=()):
    yield here
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _paths(v, (*here, k))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _paths(v, (*here, i))


def _replaced(value, path, new):
    if not path:
        return new
    out = copy.copy(value)
    out[path[0]] = _replaced(value[path[0]], path[1:], new)
    return out


@pytest.mark.parametrize("which", ["corpus", "taxonomy"])
def test_nothing_raises_on_odd_json_values(cat, which):
    """Every place in the input takes every odd value: the answer is Turtle that parses, or errors."""
    whole = SAMPLE if which == "corpus" else TAXONOMY
    seen = set()
    for path in _paths(whole):
        for odd in ODD:
            changed = _replaced(whole, path, odd)
            c, t = (changed, TAXONOMY) if which == "corpus" else (SAMPLE, changed)
            text, errors = convert(cat, c, taxonomies=[t])
            assert bool(text) != bool(errors), (path, odd)
            if text and text not in seen:
                seen.add(text)
                text.encode("utf-8")
                Graph().parse(data=text, format="turtle")


def test_command_writes_and_validates_and_fails_on_a_bad_file(tmp_path, capsys):
    good = tmp_path / "corpus.json"
    good.write_text(json.dumps(SAMPLE))
    tax = tmp_path / "tax.json"
    tax.write_text(json.dumps(TAXONOMY))
    out = tmp_path / "out.ttl"
    assert main(["convert-reading", str(good), "--taxonomy", str(tax), "--base", BASE,
                 "--out", str(out), "--validate"]) == 0
    assert "sch:Work" in out.read_text()
    for name, content in (("broken.json", b"{"), ("latin.json", b'{"a": "\xe9"}'), ("deep.json", b"[" * 100000)):
        bad = tmp_path / name
        bad.write_bytes(content)
        assert main(["convert-reading", str(bad), "--base", BASE]) == 1
        assert name in capsys.readouterr().err
    assert main(["convert-reading", str(tmp_path / "missing.json"), "--base", BASE]) == 1
    assert main(["convert-reading", str(good), "--base", BASE, "--out", str(good)]) == 1
    assert json.loads(good.read_text()) == SAMPLE
