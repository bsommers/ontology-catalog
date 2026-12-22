import json

import pytest
from rdflib import OWL, RDFS, Graph, URIRef

from ontology_catalog import generate
from ontology_catalog.catalog import Catalog
from conftest import ROOT


def test_generation_is_deterministic(cat):
    assert generate.outputs(cat) == generate.outputs(cat)


def test_generated_turtle_parses(cat):
    for rel, text in generate.outputs(cat).items():
        if rel.endswith(".ttl"):
            Graph().parse(data=text, format="turtle")


def test_every_pack_term_is_mapped(cat):
    report = generate.BridgeReport()
    inp = generate.read_inputs(cat)
    core = cat.load(cat.closure("game-production"))
    generate.gen_lines_bridge(cat, inp, core, report)
    assert report.unmapped == []


def test_pack_namespace_must_match_catalog(catalog_copy):
    data = json.loads((catalog_copy / "catalog.json").read_text())
    for m in data["modules"]:
        if m["id"] == "game-factory-lines":
            m["prefixes"]["fm"] = "https://example.org/wrong/fm#"
    (catalog_copy / "catalog.json").write_text(json.dumps(data))
    with pytest.raises(ValueError, match="disagree with the vocabulary packs"):
        generate.read_inputs(Catalog(catalog_copy))


def test_mapping_of_unknown_term_is_rejected(catalog_copy):
    path = catalog_copy / "mappings/game-factory-lines.json"
    data = json.loads(path.read_text())
    data["classes"].append({"term": "flx:NoSuchThing", "rel": "subClassOf", "target": "gprod:Station"})
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="not a term of the vocabulary packs"):
        generate.outputs(Catalog(catalog_copy))


def test_bridge_records_revised_placements(cat):
    bridge = Graph().parse(ROOT / "ontologies/bridges/game-factory-lines-bridge.ttl")
    station = URIRef(cat.prefixes["flx"] + "Station")
    alignment = URIRef(cat.prefixes["ocat"] + "alignment")
    assert str(bridge.value(station, alignment)) == "revised"
    assert (station, OWL.equivalentClass, URIRef(cat.prefixes["gprod"] + "Station")) in bridge


def test_pack_cco_names_resolve_to_opaque_iris(cat):
    bridge = Graph().parse(ROOT / "ontologies/bridges/game-factory-lines-bridge.ttl")
    cco = cat.prefixes["cco"]
    targets = {str(o) for o in bridge.objects() if str(o).startswith(cco)}
    assert targets and all(t[len(cco):].startswith("ont") for t in targets)


def test_report_lists_namespace_drift(cat):
    text = (ROOT / "docs/reports/game-factory-alignment.md").read_text()
    inp = generate.read_inputs(cat)
    for prefix, _, _ in generate.context_drift(inp):
        assert f"| `{prefix}` |" in text


def test_source_bfo_placements_are_annotations_not_axioms(cat):
    g = Graph().parse(ROOT / "ontologies/tier3/game/game-factory-lines.ttl")
    bfo = "http://purl.obolibrary.org/obo/BFO_"
    assert not [o for o in g.objects(None, RDFS.subClassOf) if str(o).startswith(bfo)]
