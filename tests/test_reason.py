"""HermiT runs. Needs owlready2 and Java; run with: uv run pytest -m reasoner"""
import shutil

import pytest

from ontology_catalog.catalog import Catalog
from ontology_catalog.reason import reason

pytestmark = pytest.mark.reasoner


@pytest.fixture(autouse=True)
def _needs_java():
    if shutil.which("java") is None:
        pytest.skip("Java is not installed")
    pytest.importorskip("owlready2")


def test_catalog_and_examples_are_consistent(cat, tmp_path):
    r = reason(cat, with_examples=True, workdir=tmp_path)
    assert r.error == ""
    assert r.consistent
    assert r.unsatisfiable == []


def test_descriptive_and_prescriptive_clash_is_found(catalog_copy, tmp_path):
    core = catalog_copy / "ontologies/tier3/game/game-core.ttl"
    core.write_text(core.read_text() + "\ngame:Clash a owl:Class ; rdfs:subClassOf "
                    "cco:ont00000853 , cco:ont00000965 .\n")
    r = reason(Catalog(catalog_copy), with_examples=False, workdir=tmp_path)
    assert any(u.endswith("game-core#Clash") for u in r.unsatisfiable)


def test_verdict_that_is_also_an_assessment_is_unsatisfiable(catalog_copy, tmp_path):
    module = catalog_copy / "ontologies/tier2/assessment.ttl"
    module.write_text(module.read_text() + "\nassess:Clash a owl:Class ; "
                      "rdfs:subClassOf assess:Verdict , assess:Assessment .\n")
    r = reason(Catalog(catalog_copy), with_examples=False, workdir=tmp_path)
    assert r.error == ""
    assert r.unsatisfiable == [Catalog(catalog_copy).prefixes["assess"] + "Clash"]
