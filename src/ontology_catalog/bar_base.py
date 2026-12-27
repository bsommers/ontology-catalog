"""What the parts of the bar for a domain share."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .catalog import BOM, BOM_MESSAGE, Catalog, Module
from .checks import Finding


@dataclass(frozen=True)
class BarFinding(Finding):
    item: int = 0
    module: str = ""

    def __str__(self) -> str:
        return f"[bar item {self.item}] {self.module}: {self.where}: {self.message}"


def finding(item: int, mod: Module, where: str, message: str) -> BarFinding:
    return BarFinding("bar", where, message, item, mod.id)


def local(term: object) -> str:
    return re.split(r"[#/]", str(term))[-1]


def relative(cat: Catalog, path: Path | str) -> str:
    path = Path(path)
    return path.relative_to(cat.root).as_posix() if path.is_relative_to(cat.root) else path.name


def read_text(cat: Catalog, item: int, mod: Module, path: Path, out: list) -> str | None:
    """The text of a file, or None and a finding that names it."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        out.append(finding(item, mod, relative(cat, path), f"cannot be read ({type(exc).__name__})"))
        return None
    if text.startswith(BOM):
        out.append(finding(item, mod, relative(cat, path), BOM_MESSAGE))
        return None
    return text
