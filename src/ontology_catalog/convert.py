"""Convert a game's ontology.json (game-factory/ontology@1) into tier 4 Turtle under catalog classes.

The checks mirror game-factory's `ontology.validate`: known kinds, id prefix equal to the kind, unique
ids, allowed relations per kind, targets that exist and have the right kind, and action entities that
name catalog actions.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .catalog import Catalog
from .turtle import Lit, TurtleDoc

KIND_CLASS = {
    "action": "game:Ability",
    "asset": "gasset:GameAsset",
    "character": "game:Character",
    "faction": "game:Faction",
    "item": "game:Item",
    "move": "game:Move",
    "place": "game:GamePlace",
    "status": "game:StatusCondition",
}
CHARACTER_TAGS = {"boss": "game:Boss", "enemy": "game:Enemy", "player": "game:PlayerCharacter",
                  "npc": "game:NonPlayerCharacter"}
ALLOWED = {
    "action": {"dataAt", "shownBy"},
    "asset": {"dataAt"},
    "character": {"can", "dataAt", "locatedIn", "memberOf", "shownBy", "wields"},
    "faction": {"dataAt", "hostileTo", "shownBy"},
    "item": {"dataAt", "locatedIn", "shownBy"},
    "move": {"dataAt", "implements", "shownBy"},
    "place": {"dataAt", "locatedIn", "shownBy"},
    "status": {"dataAt", "shownBy"},
}
TARGET_KIND = {"can": {"action"}, "hostileTo": {"faction"}, "implements": {"action"},
               "locatedIn": {"place"}, "memberOf": {"faction"}, "wields": {"item"}, "shownBy": {"asset"}}
RELATION_PROPERTY = {"hostileTo": "game:hostileTo", "locatedIn": "game:locatedIn",
                     "memberOf": "game:memberOfFaction", "wields": "game:wields",
                     "shownBy": "gasset:presentedBy"}
ID_RE = re.compile(r"^[a-z0-9]+(\.[a-z0-9-]+)+$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def _catalog_actions(cat: Catalog) -> set[str]:
    data = json.loads((cat.root / "sources/game-factory/action-catalog/actions.json").read_text(encoding="utf-8"))
    return {a["id"] for a in data["actions"]}


def convert_game_ontology(cat: Catalog, doc: dict, source: str, base: str | None = None) -> tuple[str, list[str]]:
    """Returns (turtle, errors). Turtle is empty when there are errors."""
    errors: list[str] = []
    game = doc.get("game", "")
    if not isinstance(game, str) or not SLUG_RE.match(game):
        return "", [f"game: {game!r} is not a lowercase slug"]
    if doc.get("extends") != "game-factory/ontology@1":
        errors.append(f"extends: expected game-factory/ontology@1, got {doc.get('extends')!r}")
    base = base or f"{cat.base}data/{game}/"
    actions = _catalog_actions(cat)
    entities = doc.get("entities", [])
    by_id: dict[str, dict] = {}
    for i, e in enumerate(entities):
        eid, kind = e.get("id", ""), e.get("kind", "")
        where = f"entities[{i}] {eid}"
        if kind not in KIND_CLASS:
            errors.append(f"{where}: unknown kind {kind!r}")
        elif not ID_RE.match(eid) or eid.split(".", 1)[0] != kind:
            errors.append(f"{where}: id must be {kind}.<slug> in lowercase [a-z0-9.-]")
        if eid in by_id:
            errors.append(f"{where}: duplicate id")
        by_id[eid] = e
        if kind == "action" and eid.removeprefix("action.") not in actions:
            errors.append(f"{where}: {eid.removeprefix('action.')} is not a catalog action")
    for eid, e in by_id.items():
        for rel, targets in (e.get("relations") or {}).items():
            if rel not in ALLOWED.get(e.get("kind"), set()):
                errors.append(f"{eid}: relation {rel} is not allowed for kind {e.get('kind')}")
                continue
            for t in targets:
                if rel == "dataAt":
                    continue
                if rel == "shownBy" and isinstance(t, str) and t.startswith("asset:"):
                    continue
                if t not in by_id:
                    errors.append(f"{eid}: {rel} target {t} does not exist")
                elif by_id[t].get("kind") not in TARGET_KIND[rel]:
                    errors.append(f"{eid}: {rel} target {t} has kind {by_id[t].get('kind')}")
    if errors:
        return "", errors

    prefixes = {**cat.prefixes, "": base}
    out = TurtleDoc(prefixes, f"Tier 4: the {game} game design, converted from {source} by `ocat convert-game`.")
    elements = sorted(eid for eid, e in by_id.items() if e["kind"] != "asset")
    out.add(f"<{base}>", [
        ("a", ["game:GameDesign"]),
        ("rdfs:label", [Lit(game)]),
        ("dcterms:source", [Lit(source)]),
        ("game:hasElement", [f"<{base}{eid}>" for eid in elements]),
    ])
    library_assets: set[str] = set()
    for eid in sorted(by_id):
        e = by_id[eid]
        kind = e["kind"]
        cls = KIND_CLASS[kind]
        if kind == "character":
            tagged = [CHARACTER_TAGS[t] for t in e.get("tags", []) if t in CHARACTER_TAGS]
            cls = tagged[0] if tagged else cls
        rels = e.get("relations") or {}
        pairs: list[tuple[str, list[object]]] = [
            ("a", [cls]),
            ("rdfs:label", [Lit(e["name"])]),
            ("rdfs:comment", [Lit(e["summary"])] if e.get("summary") else []),
        ]
        if kind == "action":
            pairs.append(("game:abilityOfType", [f"gact:{eid.removeprefix('action.')}"]))
        if kind == "character" and rels.get("can"):
            pairs.append(("game:canPerform", sorted(f"gact:{t.removeprefix('action.')}" for t in rels["can"])))
            pairs.append(("game:hasAbility", sorted(f"<{base}{t}>" for t in rels["can"])))
        if kind == "move" and rels.get("implements"):
            pairs.append(("game:implementsAction", sorted(f"gact:{t.removeprefix('action.')}" for t in rels["implements"])))
        for rel, prop in RELATION_PROPERTY.items():
            targets = []
            for t in rels.get(rel, []):
                if rel == "shownBy" and t.startswith("asset:"):
                    lib = t.removeprefix("asset:")
                    library_assets.add(lib)
                    targets.append(f"<{cat.base}data/library/{lib}>")
                else:
                    targets.append(f"<{base}{t}>")
            pairs.append((prop, sorted(targets)))
        paths = rels.get("dataAt", [])
        if kind == "asset":
            pairs.append(("ia:hasPath", [f"<{base}{eid}/path/{i}>" for i in range(len(paths))]))
        else:
            pairs.append(("game:dataPath", [Lit(p) for p in paths]))
        out.add(f"<{base}{eid}>", pairs)
        if kind == "asset":
            for i, p in enumerate(paths):
                out.add(f"<{base}{eid}/path/{i}>", [("a", ["ia:FilePath"]), ("ia:identifierText", [Lit(p)])])
    for lib in sorted(library_assets):
        out.add(f"<{cat.base}data/library/{lib}>", [
            ("a", ["gasset:GameAsset"]),
            ("ia:hasPath", []),
            ("rdfs:label", [Lit(lib)]),
            ("rdfs:comment", [Lit("An asset from a game-factory asset library, named by its library id.")]),
        ])
    return out.render(), []


def convert_file(cat: Catalog, path: Path, base: str | None = None) -> tuple[str, list[str]]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    try:
        source = str(path.resolve().relative_to(cat.root))
    except ValueError:
        source = path.name
    return convert_game_ontology(cat, data, source=source, base=base)
