"""Snapshot the game-factory inputs into sources/ with a lock file.

Generation reads only the snapshot, so the generated modules can be rebuilt and checked without the
game-factory checkouts. `ocat import-game-factory --source DIR` refreshes the snapshot.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from .catalog import Catalog, CatalogError

# (repository directory under --source, path in that repository, path under sources/game-factory/)
INPUTS: list[tuple[str, str, str]] = [
    ("game-factory", "spec/ontology/actions.json", "action-catalog/actions.json"),
    ("game-factory", "spec/ontology/kinds.json", "action-catalog/kinds.json"),
    ("game-factory", "spec/v4/examples/ontology/knights.ontology.json",
     "action-catalog/examples/knights.ontology.json"),
    ("game-factory", "templates/genres/isometric-builder/ontology.json",
     "action-catalog/examples/isometric-builder.ontology.json"),
    ("game-factory-lines", "schemas/flx.context.jsonld", "lines/flx.context.jsonld"),
]
VOCAB_REPO = "game-factory-lines"
VOCAB_DIR = "vocab"
SNAPSHOT = Path("sources/game-factory")
LOCK = SNAPSHOT / "sources.lock.json"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git(repo: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                             timeout=20, check=False, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def _repo_state(repo: Path, rel: str) -> dict[str, object]:
    commit = _git(repo, "rev-parse", "HEAD")
    branch = _git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    dirty = _git(repo, "status", "--porcelain", "--", rel)
    tracked = _git(repo, "ls-files", "--error-unmatch", rel) is not None
    return {"commit": commit, "branch": branch, "tracked": tracked, "modified": bool(dirty)}


def import_game_factory(source_root: Path, catalog: Catalog) -> dict:
    source_root = source_root.expanduser().resolve()
    plan: list[tuple[str, str, str]] = list(INPUTS)
    vocab_dir = source_root / VOCAB_REPO / VOCAB_DIR
    if not vocab_dir.is_dir():
        raise FileNotFoundError(f"{vocab_dir} not found")
    for f in sorted(vocab_dir.glob("*.vocab.json")):
        plan.append((VOCAB_REPO, f"{VOCAB_DIR}/{f.name}", f"lines/vocab/{f.name}"))

    missing = [str(source_root / repo / rel) for repo, rel, _ in plan if not (source_root / repo / rel).is_file()]
    if missing:
        raise FileNotFoundError("missing inputs: " + ", ".join(missing))

    dest_root = catalog.root / SNAPSHOT
    for sub in ("action-catalog", "lines"):
        if (dest_root / sub).exists():
            shutil.rmtree(dest_root / sub)
    entries = []
    for repo, rel, dest in plan:
        src = source_root / repo / rel
        out = dest_root / dest
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, out)
        entries.append({"repo": repo, "path": rel, "snapshot": f"{SNAPSHOT}/{dest}",
                        "sha256": sha256_file(out), **_repo_state(source_root / repo, rel)})
    lock = {"version": 1, "entries": entries}
    (catalog.root / LOCK).write_text(json.dumps(lock, indent=2) + "\n")
    return lock


def load_lock(catalog: Catalog) -> dict:
    path = catalog.root / LOCK
    if not path.is_file():
        raise FileNotFoundError(f"{LOCK} not found; run: ocat import-game-factory --source DIR")
    try:
        lock = json.loads(path.read_text(encoding="utf-8"))
        lock["entries"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise CatalogError(f"{LOCK}: cannot be read ({type(exc).__name__})") from exc
    return lock


def verify_snapshot(catalog: Catalog) -> list[str]:
    """Snapshot files whose bytes no longer match the lock."""
    problems = []
    for e in load_lock(catalog)["entries"]:
        p = catalog.root / e["snapshot"]
        if not p.is_file():
            problems.append(f"{e['snapshot']}: missing")
        elif sha256_file(p) != e["sha256"]:
            problems.append(f"{e['snapshot']}: sha256 differs from {LOCK}")
    return problems
