"""Convert a game's ontology.json (game-factory/ontology@1) into tier 4 Turtle under catalog classes.

The input is checked first against the rules game-factory applies itself, and a file that fails
yields errors and no output:

- every text, at any depth, can be written as UTF-8;
- the shape of spec/v4/schemas/ontology.schema.json (required and unknown properties, types);
- the checks of `ontology.validate`: known kinds, id prefix equal to the kind, unique ids, allowed
  relations per kind, targets that exist and have the right kind, and action entities that name
  catalog actions. Kinds, relations and actions are read from the snapshot.

Nothing is invented. What has no place in the output (most tags, repeated relation targets) is
counted in the header of the output.

A game name that is a lowercase slug ([a-z0-9][a-z0-9-]*) is the game's identifier. Any other name
keeps its text as the label, and its identifier is: the name in Unicode NFKD with non-ASCII
characters dropped, lowercased, each run of other characters made one hyphen, hyphens trimmed, cut
to 48 characters ("game" if nothing is left), then "_" and the first 8 hex digits of the SHA-256
of the name in UTF-8. A slug holds no "_" (neither does a source entity id), and "_" needs no
escaping in an IRI, so a derived identifier is never the name of a slug-named game. Two names that
are not slugs get one identifier only if both the folded text and the 8 hex digits agree.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import quote

from .catalog import Catalog
from .controls import _IRI, _load
from .turtle import Lit, TurtleDoc

EXTENDS = "game-factory/ontology@1"
SNAPSHOT = "sources/game-factory/action-catalog"
# Every kind and relation of kinds.json has an entry here; `ocat generate` fails on one that has none.
KIND_CLASS = {
    "action": "game:Ability",
    "asset": "gasset:GameAsset",
    "beat": "game:StoryBeat",
    "character": "game:Character",
    "faction": "game:Faction",
    "item": "game:Item",
    "loop": "game:GameplayLoop",
    "move": "game:Move",
    "place": "game:GamePlace",
    "status": "game:StatusCondition",
    "task": "gprod:DesignTask",
}
# relation -> the catalog properties that carry it
RELATION_TERMS = {
    "can": ("game:canPerform", "game:hasAbility"),
    "dataAt": ("game:dataPath", "ia:hasPath"),
    "features": ("game:features",),
    "hostileTo": ("game:hostileTo",),
    "implements": ("game:implementsAction",),
    "leadsTo": ("game:leadsTo",),
    "locatedIn": ("game:locatedIn", "game:setIn"),
    "memberOf": ("game:memberOfFaction",),
    "nextBeat": ("game:nextBeat",),
    "requires": ("gprod:requiresForDelivery",),
    "shownBy": ("gasset:presentedBy",),
    "usesAction": ("game:usesAction",),
    "wields": ("game:wields",),
}
# relations whose value is another entity of the file, or a library asset
ENTITY_RELATIONS = ("features", "hostileTo", "leadsTo", "locatedIn", "memberOf", "nextBeat", "requires",
                    "wields", "shownBy")
CHARACTER_TAGS = {"boss": "game:Boss", "enemy": "game:Enemy", "player": "game:PlayerCharacter",
                  "npc": "game:NonPlayerCharacter"}
ID_RE = re.compile(r"[a-z0-9]+\.[a-z0-9.-]+")
KIND_RE = re.compile(r"[a-z][a-z0-9-]*")
SLUG_RE = re.compile(r"[a-z0-9][a-z0-9-]*")
# the source's /^asset:./, where "." is any character but a line break
LIBRARY_ASSET_RE = re.compile("asset:[^\n\r\u2028\u2029]")
_TOP = ("version", "extends", "game", "entities")
_ENTITY = ("id", "kind", "name", "summary", "tags", "relations")


def _snapshot(cat: Catalog, name: str) -> dict:
    return json.loads((cat.root / SNAPSHOT / name).read_text(encoding="utf-8"))


def game_slug(name: str) -> str:
    """The identifier of a game from its name, as the module docstring describes."""
    if SLUG_RE.fullmatch(name):
        return name
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    folded = re.sub(r"[^a-z0-9]+", "-", ascii_name).strip("-")[:48].rstrip("-") or "game"
    return f"{folded}_{hashlib.sha256(name.encode('utf-8')).hexdigest()[:8]}"


def _strings(value) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def _shown(value) -> str:
    """A value for an error message: cut short, and safe for any size or depth."""
    if isinstance(value, str):
        return repr(value[:80])
    if value is None or isinstance(value, (bool, float)) or (isinstance(value, int) and -10**12 < value < 10**12):
        return repr(value)
    return f"a {type(value).__name__}"


def _writable(text: str) -> bool:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _path(parts: tuple | None) -> str:
    """"entities[0].tags[1]" from the linked (parent, step) pairs `_text_errors` keeps."""
    steps = []
    while parts:
        parts, step = parts
        steps.append(f"[{step}]" if isinstance(step, int) else f".{step if len(step) <= 40 else step[:40] + '...'}")
    return "".join(reversed(steps)).removeprefix(".") or "the file"


def _text_errors(doc: dict) -> list[str]:
    """Every key and value, at any depth, that cannot be written as UTF-8 (half of a surrogate pair).
    Without recursion, so no depth of nesting raises."""
    errors: list[str] = []
    seen: set[int] = set()
    todo: list[tuple[object, tuple | None]] = [(doc, None)]
    while todo and len(errors) < 20:
        value, at = todo.pop()
        if isinstance(value, str):
            if not _writable(value):
                errors.append(f"{_path(at)}: holds text that cannot be written as UTF-8: {ascii(value[:40])}")
        elif isinstance(value, (dict, list)) and id(value) not in seen:
            seen.add(id(value))
            inside = []
            if isinstance(value, list):
                inside = [(v, (at, i)) for i, v in enumerate(value)]
            else:
                for k, v in value.items():
                    if not isinstance(k, str):
                        errors.append(f"{_path(at)}: a key is not a text: {_shown(k)}")
                    elif not _writable(k):
                        errors.append(f"{_path(at)}: a key cannot be written as UTF-8: {ascii(k[:40])}")
                    else:
                        inside.append((v, (at, k)))
            todo.extend(reversed(inside))
    return errors


def _schema_errors(doc: dict) -> list[str]:
    """What game-factory's ontology schema refuses."""
    errors = [f"{k}: unknown property" for k in doc if k not in _TOP]
    if type(doc.get("version")) not in (int, float) or doc.get("version") != 1:
        errors.append(f"version: expected 1, got {_shown(doc.get('version'))}")
    if not (isinstance(doc.get("game"), str) and doc["game"]):
        errors.append("game: expected a name")
    if not isinstance(doc.get("entities"), list):
        return errors + ["entities: expected a list"]
    for i, e in enumerate(doc["entities"]):
        where = f"entities[{i}]"
        if not isinstance(e, dict):
            errors.append(f"{where}: expected an object")
            continue
        if isinstance(e.get("id"), str):
            where = f"{where} {e['id']}"
        errors += [f"{where}: unknown property {k!r}" for k in e if k not in _ENTITY]
        if not (isinstance(e.get("id"), str) and ID_RE.fullmatch(e["id"])):
            errors.append(f"{where}: id must be <kind>.<slug> in lowercase [a-z0-9.-]")
        if not (isinstance(e.get("kind"), str) and KIND_RE.fullmatch(e["kind"])):
            errors.append(f"{where}: kind {_shown(e.get('kind'))} is not a kind name")
        if not (isinstance(e.get("name"), str) and e["name"]):
            errors.append(f"{where}: name is missing or empty")
        if "summary" in e and not isinstance(e["summary"], str):
            errors.append(f"{where}: summary is not a text")
        if "tags" in e and not _strings(e["tags"]):
            errors.append(f"{where}: tags is not a list of texts")
        relations = e.get("relations", {})
        if not (isinstance(relations, dict) and all(_strings(v) for v in relations.values())):
            errors.append(f"{where}: relations is not an object of lists of texts")
    return errors


def _rule_errors(doc: dict, kinds: dict, actions: set[str]) -> tuple[dict[str, dict], list[str]]:
    """What `ontology.validate` refuses, for a document of the right shape."""
    errors: list[str] = []
    allowed = {k["id"]: set(k["relations"]) for k in kinds["kinds"]}
    targets_of = {r["id"]: r["to"] for r in kinds["relations"]}
    by_id: dict[str, dict] = {}
    for i, e in enumerate(doc["entities"]):
        eid, kind = e["id"], e["kind"]
        where = f"entities[{i}] {eid}"
        if eid in by_id:
            errors.append(f"{where}: duplicate id")
            continue
        by_id[eid] = e
        if kind not in allowed:
            errors.append(f"{where}: unknown kind {kind!r}")
        if eid.split(".", 1)[0] != kind:
            errors.append(f"{where}: id must be {kind}.<slug>")
        if kind == "action" and eid.removeprefix("action.") not in actions:
            errors.append(f"{where}: {eid.removeprefix('action.')} is not a catalog action")
    for e in doc["entities"]:
        eid, kind = e["id"], e["kind"]
        for rel, targets in e.get("relations", {}).items():
            if rel not in targets_of:
                errors.append(f"{eid}: unknown relation {rel!r}")
                continue
            if kind in allowed and rel not in allowed[kind]:
                errors.append(f"{eid}: relation {rel} is not allowed for kind {kind}")
                continue
            for t in targets:
                if targets_of[rel] == "path":
                    if not t:
                        errors.append(f"{eid}: {rel} has an empty path")
                    continue
                if rel == "shownBy" and LIBRARY_ASSET_RE.match(t):
                    continue
                to = ["asset"] if rel == "shownBy" else targets_of[rel]
                if t not in by_id:
                    errors.append(f"{eid}: {rel} target {t} does not exist")
                elif by_id[t]["kind"] not in to:
                    errors.append(f"{eid}: {rel} target {t} has kind {by_id[t]['kind']}")
    return by_id, errors


def convert_game_ontology(cat: Catalog, doc, source: str, base: str | None = None) -> tuple[str, list[str]]:
    """Returns (turtle, errors). Turtle is empty when there are errors."""
    if not isinstance(doc, dict):
        return "", ["not a game ontology: expected a JSON object"]
    if "extends" not in doc:
        return "", [f'not a game ontology: it has no "extends": "{EXTENDS}" (a design plan or other file)']
    errors = _text_errors(doc)
    if errors:
        return "", errors
    if doc["extends"] != EXTENDS:
        return "", [f"not a game ontology: \"extends\" is {_shown(doc['extends'])}, expected {EXTENDS}"]
    errors = _schema_errors(doc)
    if errors:
        return "", errors
    by_id, errors = _rule_errors(doc, _snapshot(cat, "kinds.json"),
                                 {a["id"] for a in _snapshot(cat, "actions.json")["actions"]})
    if errors:
        return "", errors

    name = doc["game"]
    slug = game_slug(name)
    base = base or f"{cat.base}data/{slug}/"
    if not (isinstance(base, str) and _IRI.fullmatch(base)):
        return "", [f"base: {base!r} is not an IRI"]

    left_out: dict[str, int] = {}

    def count(what: str, n: int) -> None:
        if n:
            left_out[what] = left_out.get(what, 0) + n

    def unique(values: list[str]) -> list[str]:
        kept = list(dict.fromkeys(values))
        count("repeated relation targets", len(values) - len(kept))
        return kept

    def action(t: str) -> str:
        return f"gact:{t.removeprefix('action.')}"

    out = TurtleDoc({**cat.prefixes, "": base}, "")
    elements = sorted(eid for eid, e in by_id.items() if e["kind"] not in ("asset", "task"))
    out.add(f"<{base}>", [
        ("a", ["game:GameDesign"]),
        ("rdfs:label", [Lit(name)]),
        ("dcterms:source", [Lit(source)]),
        ("game:hasElement", [f"<{base}{eid}>" for eid in elements]),
    ])
    library_assets: set[str] = set()
    for eid in sorted(by_id):
        e = by_id[eid]
        kind = e["kind"]
        cls = KIND_CLASS[kind]
        tags = e.get("tags", [])
        roles = [CHARACTER_TAGS[t] for t in tags if t in CHARACTER_TAGS] if kind == "character" else []
        if roles:
            cls = roles[0]
        count("tags", len(tags) - len(roles[:1]))
        rels = {rel: unique(targets) for rel, targets in e.get("relations", {}).items()}
        pairs: list[tuple[str, list[object]]] = [
            ("a", [cls]),
            ("rdfs:label", [Lit(e["name"])]),
            ("rdfs:comment", [Lit(e["summary"])] if e.get("summary") else []),
        ]
        if kind == "action":
            pairs.append(("game:abilityOfType", [action(eid)]))
        if rels.get("can"):
            pairs.append(("game:canPerform", sorted(map(action, rels["can"]))))
            pairs.append(("game:hasAbility", sorted(f"<{base}{t}>" for t in rels["can"])))
        pairs.append(("game:implementsAction", sorted(map(action, rels.get("implements", [])))))
        pairs.append(("game:usesAction", sorted(map(action, rels.get("usesAction", [])))))
        for rel in ENTITY_RELATIONS:
            prop = RELATION_TERMS[rel][0]
            if rel == "locatedIn" and kind in ("beat", "loop"):
                prop = "game:setIn"  # a beat or a loop is not a thing inside the game world
            targets = []
            for t in rels.get(rel, []):
                if rel == "shownBy" and t.startswith("asset:"):
                    lib = t.removeprefix("asset:")
                    library_assets.add(lib)
                    targets.append(f"<{_library_iri(cat, lib)}>")
                else:
                    targets.append(f"<{base}{t}>")
            pairs.append((prop, sorted(targets)))
        paths = rels.get("dataAt", [])
        # An asset and a task are not game elements, so their files are file paths.
        if kind in ("asset", "task"):
            pairs.append(("ia:hasPath", [f"<{base}{eid}/path/{i}>" for i in range(len(paths))]))
        else:
            pairs.append(("game:dataPath", [Lit(p) for p in paths]))
        out.add(f"<{base}{eid}>", pairs)
        if kind in ("asset", "task"):
            for i, p in enumerate(paths):
                out.add(f"<{base}{eid}/path/{i}>", [("a", ["ia:FilePath"]), ("ia:identifierText", [Lit(p)])])
    for lib in sorted(library_assets):
        out.add(f"<{_library_iri(cat, lib)}>", [
            ("a", ["gasset:GameAsset"]),
            ("rdfs:label", [Lit(lib)]),
            ("rdfs:comment", [Lit("An asset from a game-factory asset library, named by its library id.")]),
        ])
    out.header = f"Tier 4: the {slug} game design, converted from {source} by `ocat convert-game`."
    if slug != name:
        out.header += "\nThe game's name is not a lowercase slug, so its identifier is derived from it."
    if left_out:
        out.header += "\nLeft out, because the catalog has no place for it:"
        out.header += "".join(f"\n  {n} x {what}" for what, n in sorted(left_out.items()))
    text = out.render()
    if not _writable(text):  # the file's own name or --base, which are not part of the file's content
        return "", ["the source name or the base holds text that cannot be written as UTF-8"]
    return text, []


def _library_iri(cat: Catalog, lib: str) -> str:
    return f"{cat.base}data/library/{quote(lib, safe='-._~!$&()*+,;=:@/')}"


def convert_file(cat: Catalog, path: Path, base: str | None = None) -> tuple[str, list[str]]:
    data, errors = _load(path)
    if errors:
        return "", errors
    try:
        source = str(path.resolve().relative_to(cat.root))
    except ValueError:
        source = path.name
    return convert_game_ontology(cat, data, source=source, base=base)
