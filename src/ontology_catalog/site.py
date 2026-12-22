"""Build the static site that makes the catalog's IRIs resolve on GitHub Pages.

Each catalog module is published at its ontology IRI: <iri>.html is a page with one anchor per term,
so a term IRI such as .../tier3/game-core#Character opens at its entry, and <iri>.ttl is the module
itself. GitHub Pages serves <path>.html for an extensionless <path>.
"""
from __future__ import annotations

import shutil
from html import escape
from pathlib import Path

from rdflib import OWL, RDF, RDFS, Graph, URIRef
from rdflib.namespace import SKOS

from .catalog import Catalog, Module

KINDS = [(OWL.Class, "Classes"), (OWL.ObjectProperty, "Object properties"),
         (OWL.DatatypeProperty, "Datatype properties"), (OWL.AnnotationProperty, "Annotation properties"),
         (SKOS.ConceptScheme, "Concept schemes"), (SKOS.Concept, "Concepts"),
         (OWL.NamedIndividual, "Individuals")]

STYLE = ("body{font:15px/1.5 system-ui,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem;color:#222}"
         "code{background:#f3f3f3;padding:0 .2em}table{border-collapse:collapse;width:100%}"
         "td,th{border-bottom:1px solid #ddd;padding:.3rem .5rem;text-align:left;vertical-align:top}"
         "dt{font-weight:600;margin-top:1rem}dd{margin-left:1rem}:target{background:#fff6cc}")


def _page(title: str, body: str) -> str:
    return (f"<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
            f"<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<title>{escape(title)}</title><style>{STYLE}</style></head>\n<body>\n{body}\n</body></html>\n")


def _en(g: Graph, s, p) -> str:
    vals = sorted(g.objects(s, p), key=lambda v: (getattr(v, "language", None) != "en", str(v)))
    return str(vals[0]) if vals else ""


def _link(cat: Catalog, iri: str) -> str:
    for prefix, ns in sorted(cat.prefixes.items(), key=lambda kv: -len(kv[1])):
        if iri.startswith(ns):
            text = f"{prefix}:{iri[len(ns):]}"
            break
    else:
        text = iri
    return f'<a href="{escape(iri)}"><code>{escape(text)}</code></a>'


def module_page(cat: Catalog, mod: Module, g: Graph) -> str:
    iri = URIRef(mod.iri)
    namespaces = tuple(mod.prefixes.values())
    parts = [f"<p><a href=\"{escape(cat.base)}\">ontology catalog</a></p>",
             f"<h1>{escape(_en(g, iri, RDFS.label) or mod.id)}</h1>",
             f"<p>{escape(_en(g, iri, SKOS.definition))}</p>",
             f"<p>Tier {escape(mod.tier)}. IRI <code>{escape(mod.iri)}</code>. "
             f"Turtle: <a href=\"{escape(mod.iri)}.ttl\">{escape(mod.iri.rsplit('/', 1)[-1])}.ttl</a>.</p>"]
    imports = sorted(str(o) for o in g.objects(iri, OWL.imports))
    if imports:
        parts.append("<p>Imports: " + ", ".join(f'<a href="{escape(i)}"><code>{escape(i)}</code></a>'
                                                for i in imports) + "</p>")
    seen: set = set()
    for kind, heading in KINDS:
        terms = sorted(s for s in g.subjects(RDF.type, kind)
                       if isinstance(s, URIRef) and str(s).startswith(namespaces) and s not in seen)
        if not terms:
            continue
        seen.update(terms)
        parts.append(f"<h2>{heading}</h2>\n<dl>")
        for t in terms:
            local = str(t).split("#", 1)[-1]
            label = _en(g, t, RDFS.label) or _en(g, t, SKOS.prefLabel) or local
            parents = sorted(str(o) for o in g.objects(t, RDFS.subClassOf) if isinstance(o, URIRef))
            parents += sorted(str(o) for o in g.objects(t, RDFS.subPropertyOf) if isinstance(o, URIRef))
            parts.append(f'<dt id="{escape(local)}">{escape(label)} <code>{escape(local)}</code></dt>')
            if d := _en(g, t, SKOS.definition):
                parts.append(f"<dd>{escape(d)}</dd>")
            if parents:
                parts.append("<dd>Parents: " + ", ".join(_link(cat, p) for p in parents) + "</dd>")
        parts.append("</dl>")
    return _page(_en(g, iri, RDFS.label) or mod.id, "\n".join(parts))


def index_page(cat: Catalog, published: list[Module]) -> str:
    rows = []
    for mod in published:
        rel = mod.iri[len(cat.base):]
        rows.append(f"<tr><td>{escape(mod.tier)}</td><td><a href=\"{escape(rel)}\">{escape(mod.id)}</a></td>"
                    f"<td><code>{escape(mod.iri)}</code></td><td><a href=\"{escape(rel)}.ttl\">ttl</a></td></tr>")
    body = ("<h1>ontology catalog</h1>\n<p>Tiered ontologies on BFO 2020 and the Common Core Ontologies, "
            "starting with game domain ontologies and bridges to the game-factory vocabularies. Source: "
            "<a href=\"https://github.com/bsommers/ontology-catalog\">github.com/bsommers/ontology-catalog</a>. "
            "Alignment report: <a href=\"reports/game-factory-alignment.md\">game-factory-alignment.md</a>. "
            "Protégé users can open the modules from a clone with <code>catalog-v001.xml</code>.</p>\n"
            "<table><tr><th>Tier</th><th>Module</th><th>IRI</th><th></th></tr>\n" + "\n".join(rows) + "</table>")
    return _page("ontology catalog", body)


def build_site(cat: Catalog, out: Path) -> list[str]:
    """Write the site into out (emptied first). Returns the written paths, relative to out."""
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    written = []

    def put(rel: str, text: str) -> None:
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        written.append(rel)

    published = [m for m in cat.modules.values() if not m.vendored and m.iri.startswith(cat.base)]
    for mod in published:
        rel = mod.iri[len(cat.base):]
        text = cat.path(mod).read_text()
        put(f"{rel}.ttl", text)
        put(f"{rel}.html", module_page(cat, mod, Graph().parse(data=text, format="turtle")))
    put("index.html", index_page(cat, published))
    put("shapes/game.shacl.ttl", (cat.root / "shapes/game.shacl.ttl").read_text())
    put("reports/game-factory-alignment.md", (cat.root / "docs/reports/game-factory-alignment.md").read_text())
    put(".nojekyll", "")
    return written
