"""Convert the corpus files of a reading collection into tier 4 Turtle under the scholarly classes.

A corpus file is `{"documents": [...]}`. A taxonomy file is `{"taxonomy_categories": [...]}`. Every
file is checked before anything is written, and a bad file yields errors and no Turtle.

- Nothing is invented. A link that a source calls a citation was not read from a reference list, so it
  is written as "related to". No person or organization is made from a name, and an author string is
  never split.
- Abstracts, chunk text, notes and tags are never written.
- What is left out is counted in the header of the output.
"""
from __future__ import annotations

import json
import re
from datetime import date
from itertools import combinations
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from .catalog import Catalog
from .turtle import Lit, TurtleDoc

# doc_type -> work kind. A note has no kind: it is its own class.
KINDS = {"academic_paper": "sch:paper", "technical_paper": "sch:technicalPaper",
         "technical_article": "sch:webArticle", "note": None}
# Key in `identifiers` -> scheme and the form of its text, the same forms as the shapes.
SCHEMES = {
    "doi": ("sch:doi", r"10\.[0-9]{4,9}/[^\s]+"),  # written in lower case
    "arxiv": ("sch:arxiv", r"[0-9]{4}\.[0-9]{4,5}|[a-z-]+(\.[A-Z]{2})?/[0-9]{7}"),
    "isbn": ("sch:isbn", r"[0-9]{9}[0-9X]|[0-9]{13}"),  # hyphens and spaces taken out; books only
    "openreview": ("sch:openreview", r"[A-Za-z0-9_-]{6,20}"),
    "iacr_eprint": ("sch:iacrEprint", r"[0-9]{4}/[0-9]{1,5}"),
}
RELATIONS = {"REPORTS_ON": "reportsOn", "CITES": "relatedTo"}
STATUSES = {"to-read": "sch:toRead", "reading": "sch:reading", "read": "sch:read", "archived": "sch:archived"}
PRIORITIES = ("high", "medium", "low")
_NO_BOOK = "ISBN of a work that is not a book (an ISBN names the volume)"
_NO_BOOKS = "ISBNs of works that are not books (an ISBN names the volume)"
NOT_COPIED = ("content", "notes", "tags", "institutions")
FIELDS = {"doc_id", "title", "doc_type", "authors", "identifiers", "relations", "reading_status", "priority",
          "published_date", "url", *NOT_COPIED}
_IRI = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*:[^\x00-\x20\x7f<>\"{}|\\^`]*")
_ADDRESS = re.compile(r"https?://[^\x00-\x20\x7f<>\"{}|\\^`]+")
_DOI_HOSTS = ("doi.org", "dx.doi.org")
_DOI_LIKE = re.compile(r"10\.[0-9]{4,9}/")
_VERSION = re.compile(r"(.+?)v[0-9]+")
_MORE_AUTHORS = re.compile(r"\b(et\.?\s+al|and\s+others)\b", re.IGNORECASE)
_DATE = re.compile(r"[0-9]{4}(-[0-9]{2}(-[0-9]{2})?)?")


class _Count(dict):
    """How often each thing was left out. A key is (words for one, words for several)."""

    def add(self, one: str, several: str, n: int = 1) -> None:
        if n:
            self[one, several] = self.get((one, several), 0) + n

    def lines(self) -> list[str]:
        return [f"{n} {one if n == 1 else several}" for (one, several), n in sorted(self.items())]


def _string(value) -> bool:
    """A string that can be written out: JSON allows lone surrogates, which UTF-8 does not."""
    return isinstance(value, str) and not any("\ud800" <= c <= "\udfff" for c in value)


def _clean(text: str) -> str:
    return " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", text).split())


def _shown(name: str) -> str:
    """A field name of the input, safe to put in a comment."""
    return name if re.fullmatch(r"[A-Za-z0-9_]{1,40}", name) else "with an unusual name"


def _key(title: str) -> str:
    """A title as compared for merging: case, runs of white space and one final full stop do not count."""
    return " ".join(title.casefold().split()).removesuffix(".").rstrip()


def _canonical_doi(text: str) -> str:
    """The one written form of a DOI, wherever it was read."""
    return text.strip().rstrip("/").lower()


def _date(text: str) -> bool:
    if not _DATE.fullmatch(text):
        return False
    try:
        date.fromisoformat(text + "-01-01"[len(text) - 4:])
    except ValueError:
        return False
    return True


def _names(raw: list[str], left: _Count) -> list[tuple[int, str, bool]]:
    """(position, name, more authors follow) for the names a document lists. A string is one name."""
    out: list[tuple[int, str, bool]] = []
    for position, name in enumerate((_clean(r) for r in raw), 1):
        if name:
            out.append((position, name, bool(_MORE_AUTHORS.search(name))))
        else:
            left.add("blank author name", "blank author names")
    return out


def _doi_address(address: str) -> tuple[str, str]:
    """(host, the DOI that is the path of a doi.org address, or "")."""
    try:
        parts = urlsplit(address)
        host = parts.hostname or ""
    except ValueError:
        return "", ""
    doi = _canonical_doi(unquote(parts.path[1:]))
    if host not in _DOI_HOSTS or not re.fullmatch(SCHEMES["doi"][1], doi):
        return host, ""
    return host, "" if any(c <= " " or c in "\x7f\ufffd" for c in doi) else doi


def _read_document(d, where: str, errors: list[str], left: _Count) -> dict | None:
    """One document as plain values, or None after adding what is wrong with it to errors."""
    before = len(errors)
    if not isinstance(d, dict):
        errors.append(f"{where}: expected an object")
        return None

    def text_of(name: str, holder: dict = d, path: str = "") -> str:
        value = holder.get(name)
        if value is None:
            return ""
        if not _string(value):
            errors.append(f"{where}: {path}{name} is not a string of text")
            return ""
        return value.strip()

    def list_of(name: str) -> list:
        value = d.get(name)
        if value is not None and not isinstance(value, list):
            errors.append(f"{where}: {name} is not a list")
        return value if isinstance(value, list) else []

    doc_id, title, doc_type = text_of("doc_id"), _clean(text_of("title")), text_of("doc_type")
    if not doc_id:
        errors.append(f"{where}: doc_id is missing")
    if not title:
        errors.append(f"{where}: title is missing")
    if doc_type not in KINDS:
        errors.append(f"{where}: doc_type is not one of {', '.join(KINDS)}")

    identifiers = d.get("identifiers")
    if identifiers is None:
        identifiers = {}
    if not isinstance(identifiers, dict):
        errors.append(f"{where}: identifiers is not an object")
        identifiers = {}
    found: dict[tuple[str, str], None] = {}
    addresses: dict[str, None] = {}

    def address(value: str) -> None:
        if not value:
            return
        if _ADDRESS.fullmatch(value):
            addresses[value] = None
        else:
            left.add("address that is not a web address", "addresses that are not web addresses")

    url, pdf = text_of("url"), text_of("pdf_url", identifiers, "identifiers.")
    address(url)
    address(pdf)
    for name in identifiers:
        if name == "pdf_url":
            continue
        if name not in SCHEMES:
            shown = _shown(name)
            left.add(f"dropped identifiers entry {shown}", f"dropped identifiers entries {shown}")
            continue
        value = text_of(name, identifiers, "identifiers.")
        scheme, form = SCHEMES[name]
        if name == "isbn" and value:
            if KINDS.get(doc_type) != "sch:book":
                left.add(_NO_BOOK, _NO_BOOKS)
                continue
            value = re.sub(r"[- ]", "", value)
        if name == "doi":
            value = _canonical_doi(value)
        if name == "arxiv" and (versioned := _VERSION.fullmatch(value)) and re.fullmatch(form, versioned.group(1)):
            if not any(value in a for a in addresses):
                address(f"https://arxiv.org/abs/{value}")
            value = versioned.group(1)
        if not value:
            continue
        if re.fullmatch(form, value):
            found[scheme, value] = None
        else:
            left.add("identifier that does not have the form of its scheme",
                     "identifiers that do not have the form of their scheme")
    for value in addresses:
        host, doi = _doi_address(value)
        if doi:
            found["sch:doi", doi] = None
            left.add("DOI read from a doi.org address", "DOIs read from a doi.org address")
        elif host not in _DOI_HOSTS and _DOI_LIKE.search(value):
            left.add("address of another host that holds what looks like a DOI, not read",
                     "addresses of other hosts that hold what looks like a DOI, not read")

    authors = list_of("authors")
    for i, name in enumerate(authors):
        if not _string(name):
            errors.append(f"{where}: authors[{i}] is not a string of text")
    relations = []
    for i, r in enumerate(list_of("relations")):
        kind, target = (r.get("relation_type"), r.get("target_doc_id")) if isinstance(r, dict) else (None, None)
        if _string(kind) and _string(target):
            relations.append((kind, target.strip()))
        else:
            errors.append(f"{where}: relations[{i}] needs relation_type and target_doc_id as text")

    published, status, priority = text_of("published_date"), text_of("reading_status"), text_of("priority")
    if len(errors) > before:
        return None
    if published and not _date(published):
        left.add("publication date not written YYYY, YYYY-MM or YYYY-MM-DD",
                 "publication dates not written YYYY, YYYY-MM or YYYY-MM-DD")
        published = ""
    if status not in STATUSES:
        if status:
            left.add("reading status that is not known, so no record", "reading statuses that are not known, so no records")
        else:
            left.add("document with no reading status, so no record", "documents with no reading status, so no record")
    if priority and priority not in PRIORITIES:
        left.add("priority that is not high, medium or low", "priorities that are not high, medium or low")
        priority = ""
    for name in NOT_COPIED:
        if d.get(name):
            left.add(f"document with {name} (not copied)", f"documents with {name} (not copied)")
    for name in d:
        if name not in FIELDS:
            shown = _shown(name)
            left.add(f"dropped field {shown}", f"dropped fields {shown}")
    return {"id": doc_id, "title": title, "type": doc_type, "ids": list(found), "addresses": list(addresses),
            "authors": _names(authors, left), "relations": relations, "date": published,
            "status": STATUSES.get(status), "priority": priority}


def _read_corpus(data, name: str, errors: list[str], left: _Count) -> list[dict]:
    if not isinstance(data, dict):
        errors.append(f"{name}: expected an object")
        return []
    documents = data.get("documents")
    if not isinstance(documents, list) or not documents:
        errors.append(f"{name}: documents: expected a list of at least one document")
        return []
    out, seen = [], set()
    for i, d in enumerate(documents):
        read = _read_document(d, f"{name}: documents[{i}]", errors, left)
        if read is None:
            continue
        if read["id"] in seen:
            errors.append(f"{name}: documents[{i}]: doc_id {read['id']!r} repeats")
        seen.add(read["id"])
        out.append(read)
    return out


def _read_taxonomy(data, name: str, errors: list[str]) -> list[dict]:
    if not isinstance(data, dict):
        errors.append(f"{name}: expected an object")
        return []
    categories = data.get("taxonomy_categories")
    if not isinstance(categories, list):
        errors.append(f"{name}: taxonomy_categories: expected a list")
        return []
    out: dict[str, dict] = {}
    for i, c in enumerate(categories):
        where = f"{name}: taxonomy_categories[{i}]"
        if not isinstance(c, dict):
            errors.append(f"{where}: expected an object")
            continue
        path, label, parent, ids = c.get("path"), c.get("label"), c.get("parent_path"), c.get("document_ids")
        if not _string(path) or not path.strip():
            errors.append(f"{where}: path is missing")
        elif path in out:
            errors.append(f"{where}: path {path!r} repeats")
        elif not _string(label) or not _clean(label):
            errors.append(f"{where}: label is missing")
        elif parent is not None and not _string(parent):
            errors.append(f"{where}: parent_path is not a string of text")
        elif not isinstance(ids, list) or not all(_string(x) for x in ids):
            errors.append(f"{where}: document_ids is not a list of strings")
        else:
            out[path] = {"path": path, "label": _clean(label), "parent": parent or None,
                         "documents": [x.strip() for x in ids]}
    if not errors:
        errors += [f"{name}: parent_path {c['parent']!r} is not the path of a category"
                   for c in out.values() if c["parent"] and c["parent"] not in out]
    return list(out.values())


def _merge(corpora: list[list[dict]], left: _Count) -> tuple[list[dict], list[dict[str, dict]]]:
    """The works, and for each file the work of each doc_id. Records of two files are one work when
    they share an identifier and their titles agree; nothing else merges."""
    works: list[dict] = []
    by_identifier: dict[tuple[str, str], list[dict]] = {}
    of_file: list[dict[str, dict]] = []
    used: set[str] = set()
    for i, documents in enumerate(corpora):
        of_file.append({})
        for d in documents:
            note = d["type"] == "note"
            work = next((w for pair in d["ids"] for w in by_identifier.get(pair, ())
                         if i not in w["records"] and w["note"] == note and _key(d["title"])
                         and _key(w["title"]) == _key(d["title"])), None)
            if work is None:
                slug, n = quote(d["id"], safe=""), 1
                while (key := slug if n == 1 else f"{slug}-{n}") in used:
                    n += 1
                used.add(key)
                work = {"key": key, "title": d["title"], "type": d["type"], "note": note, "date": "",
                        "authors": [], "ids": {}, "addresses": {}, "records": {}}
                works.append(work)
            else:
                left.add("record merged into a work of an earlier file", "records merged into works of earlier files")
                if d["type"] != work["type"]:
                    left.add("work kind that disagrees with the one kept", "work kinds that disagree with the ones kept")
                if d["date"] and work["date"] and d["date"] != work["date"]:
                    left.add("publication date that disagrees with the one kept",
                             "publication dates that disagree with the ones kept")
                if d["authors"] and work["authors"] and d["authors"] != work["authors"]:
                    left.add("author list that disagrees with the one kept",
                             "author lists that disagree with the ones kept")
            work["date"] = work["date"] or d["date"]
            work["authors"] = work["authors"] or d["authors"]
            for pair in d["ids"]:
                if pair[0] == "sch:isbn" and KINDS[work["type"]] != "sch:book":
                    left.add(_NO_BOOK, _NO_BOOKS)
                elif pair not in work["ids"]:
                    work["ids"][pair] = None
                    by_identifier.setdefault(pair, []).append(work)
            work["addresses"].update(dict.fromkeys(d["addresses"]))
            work["records"][i] = (d["status"], d["priority"])
            of_file[i][d["id"]] = work

    alike: dict[tuple[str, str], list[dict]] = {}
    for w in works:
        for a in w["addresses"]:
            alike.setdefault((_key(w["title"]), a), []).append(w)
    pairs = {(a["key"], b["key"]) for group in alike.values() for a, b in combinations(group, 2)
             if not a["ids"] or not b["ids"]}
    left.add("pair of works left apart though title and address agree, as one or both have no identifier",
             "pairs of works left apart though title and address agree, as one or both have no identifier", len(pairs))
    holders: dict[tuple[str, str], list[str]] = {}
    for w in works:
        for pair in w["ids"]:
            holders.setdefault(pair, []).append(w["key"])
    shared = [keys for keys in holders.values() if len(keys) > 1]
    involved = len({key for keys in shared for key in keys})
    left.add(f"identifier on more than one work ({involved} works involved)",
             f"identifiers on more than one work ({involved} works involved)", len(shared))
    return works, of_file


def convert_reading(cat: Catalog, files: list[tuple[str, object]], taxonomies: list | None = None,
                    base: str | None = None) -> tuple[str, list[str]]:
    """Returns (turtle, errors). Turtle is empty when there are errors.

    `files` holds (file name, parsed corpus). `taxonomies` is empty or holds one parsed taxonomy for
    each file, in the same order.
    """
    taxonomies = taxonomies or []
    if not isinstance(base, str) or not _string(base) or not _IRI.fullmatch(base) or not base.endswith("/") or "#" in base:
        return "", [f"base: {base!r} must be an IRI that ends with / and holds no #"]
    if not files:
        return "", ["no corpus file"]
    if taxonomies and len(taxonomies) != len(files):
        return "", [f"taxonomy: give one for each corpus file, in the same order, or none; "
                    f"got {len(taxonomies)} for {len(files)}"]
    errors: list[str] = []
    left = _Count()
    names = [_clean(n.encode("utf-8", "replace").decode("utf-8")) or "corpus" for n, _ in files]
    corpora = [_read_corpus(data, names[i], errors, left) for i, (_, data) in enumerate(files)]
    trees = [_read_taxonomy(t, f"taxonomy {i + 1}", errors) for i, t in enumerate(taxonomies)]
    if errors:
        return "", errors
    works, of_file = _merge(corpora, left)

    def iri(*parts: str) -> str:
        return "<" + base + "/".join(parts) + ">"

    def work_iri(w: dict) -> str:
        return iri("work", w["key"])

    out = TurtleDoc(cat.prefixes, "")
    for i, name in enumerate(names):
        out.add(iri("list", str(i + 1)), [
            ("a", ["sch:ReadingList"]),
            ("rdfs:label", [Lit(f"reading list {i + 1}, from {name}")]),
            ("dcterms:source", [Lit(name)]),
            ("sch:listsWork", list(dict.fromkeys(work_iri(w) for w in of_file[i].values()))),
        ])

    identifiers: dict[str, tuple[str, str]] = {}
    for w in works:
        mine = []
        for scheme, value in w["ids"]:
            node = iri("identifier", scheme.partition(":")[2], quote(value, safe=""))
            identifiers[node] = (scheme, value)
            mine.append(node)
        out.add(work_iri(w), [
            ("a", ["sch:Note" if w["note"] else "sch:Work"]),
            ("rdfs:label", [Lit(w["title"])]),
            ("sch:hasKind", [KINDS[w["type"]]] if KINDS[w["type"]] else []),
            ("sch:publicationDate", [Lit(w["date"])] if w["date"] else []),
            ("sch:webAddress", [Lit(a, datatype="xsd:anyURI") for a in w["addresses"]]),
            ("sch:hasIdentifier", mine),
        ])
        for position, name, others in w["authors"]:
            out.add(iri("work", w["key"], "credit", str(position)), [
                ("a", ["sch:AuthorCredit"]),
                ("sch:creditFor", [work_iri(w)]),
                ("sch:creditedName", [Lit(name)]),
                ("sch:creditPosition", [Lit(str(position), datatype="xsd:positiveInteger")]),
                ("sch:andOthers", [Lit("true", datatype="xsd:boolean")] if others else []),
            ])
    for node, (scheme, value) in identifiers.items():
        out.add(node, [("a", ["sch:ScholarlyIdentifier"]), ("sch:inScheme", [scheme]),
                       ("ia:identifierText", [Lit(value)])])

    links: dict[tuple[str, str, str], None] = {}
    for i, documents in enumerate(corpora):
        for d in documents:
            source = of_file[i][d["id"]]
            for kind, target_id in d["relations"]:
                target = of_file[i].get(target_id)
                if kind not in RELATIONS:
                    left.add("relation of a type that is not known", "relations of types that are not known")
                elif target is None:
                    left.add("link to a document that is not in its file", "links to documents that are not in their file")
                elif target is source:
                    left.add("link from a work to itself", "links from works to themselves")
                elif (link := (source["key"], RELATIONS[kind], target["key"])) in links:
                    left.add("link stated more than once", "links stated more than once")
                else:
                    links[link] = None
    for source_key, relation, target_key in links:
        out.add(iri("link", source_key, relation, target_key), [
            ("a", ["sch:WorkLink"]),
            ("sch:linkFrom", [iri("work", source_key)]),
            ("sch:linkTo", [iri("work", target_key)]),
            ("sch:hasLinkRelation", [f"sch:{relation}"]),
            ("sch:hasLinkBasis", ["sch:asserted"]),
        ])

    # A category of two taxonomies is one topic when its path and its label agree.
    topics: dict[tuple[str, str], str] = {}
    broader: dict[str, dict[str, None]] = {}
    assignments: dict[tuple[str, str], None] = {}
    slugs: set[str] = set()
    for i, tree in enumerate(trees):
        here: dict[str, str] = {}
        for c in tree:
            if (c["path"], c["label"]) not in topics:
                slug, n = quote(c["path"], safe=""), 1
                while (key := slug if n == 1 else f"{slug}-{n}") in slugs:
                    n += 1
                slugs.add(key)
                topics[c["path"], c["label"]] = key
            here[c["path"]] = topics[c["path"], c["label"]]
        for c in tree:
            if c["parent"]:
                broader.setdefault(here[c["path"]], {})[here[c["parent"]]] = None
            for doc_id in c["documents"]:
                if doc_id in of_file[i]:
                    assignments[here[c["path"]], of_file[i][doc_id]["key"]] = None
                else:
                    left.add("topic assignment of a document that is not in its file",
                             "topic assignments of documents that are not in their file")
    for (_, label), key in topics.items():
        out.add(iri("topic", key), [
            ("a", ["sch:Topic", "skos:Concept"]),
            ("rdfs:label", [Lit(label)]),
            ("skos:broader", [iri("topic", p) for p in broader.get(key, {})]),
        ])
    for topic, work_key in assignments:
        out.add(iri("assignment", topic, work_key), [
            ("a", ["sch:TopicAssignment"]),
            ("sch:assignedTopic", [iri("topic", topic)]),
            ("sch:assignedWork", [iri("work", work_key)]),
            ("sch:assignmentMethod", [Lit("keyword")]),
        ])

    for w in works:
        for i, (status, priority) in w["records"].items():
            if status:
                out.add(iri("record", str(i + 1), w["key"]), [
                    ("a", ["sch:ReadingRecord"]),
                    ("sch:recordOf", [work_iri(w)]),
                    ("sch:onList", [iri("list", str(i + 1))]),
                    ("sch:hasReadingStatus", [status]),
                    ("sch:priority", [Lit(priority)] if priority else []),
                ])

    out.header = "\n".join(["Scholarly data converted by ocat convert-reading from: " + ", ".join(names), "",
                            "Left out or changed:", *(left.lines() or ["nothing"])])
    return out.render(), []


def _load(path: Path) -> tuple[object, str | None]:
    try:
        return json.loads(path.read_bytes().decode("utf-8-sig")), None
    except OSError as exc:
        return None, f"{path.name}: cannot read ({exc.strerror})"
    except (ValueError, RecursionError) as exc:
        return None, f"{path.name}: not JSON in UTF-8 ({type(exc).__name__})"


def convert_reading_files(cat: Catalog, paths: list[Path], taxonomy_paths: list[Path],
                          base: str) -> tuple[str, list[str]]:
    loaded = [_load(p) for p in [*paths, *taxonomy_paths]]
    errors = [e for _, e in loaded if e]
    if errors:
        return "", errors
    data = [d for d, _ in loaded]
    return convert_reading(cat, [(p.name, d) for p, d in zip(paths, data)], data[len(paths):], base)
