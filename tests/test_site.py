from rdflib import Graph

from ontology_catalog.site import build_site


def test_each_module_is_published_at_its_iri(cat, tmp_path):
    out = tmp_path / "site"
    written = set(build_site(cat, out))
    for mod in cat.modules.values():
        if mod.vendored or not mod.iri.startswith(cat.base):
            continue
        rel = mod.iri[len(cat.base):]
        assert {f"{rel}.ttl", f"{rel}.html"} <= written
        assert len(Graph().parse(out / f"{rel}.ttl", format="turtle")) > 0
    assert "index.html" in written and ".nojekyll" in written


def test_term_iris_have_anchors(cat, tmp_path):
    build_site(cat, tmp_path)
    page = (tmp_path / "tier3/game-core.html").read_text()
    assert 'id="Character"' in page and 'id="hostileTo"' in page
