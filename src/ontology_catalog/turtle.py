"""A small deterministic Turtle writer for generated modules.

rdflib's serializer reorders blocks and names blank nodes differently between runs, which makes
generated files churn in diffs. This writer keeps blocks in the order they are added and objects in
the order given, so the same inputs always yield the same bytes.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_LOCAL_OK = re.compile(r"^[A-Za-z_][A-Za-z0-9_\-.]*(?<!\.)$")


@dataclass(frozen=True)
class Lit:
    value: str
    lang: str | None = None
    datatype: str | None = None


def _escape(s: str) -> str:
    return (s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
            .replace("\r", "\\r").replace("\t", "\\t"))


class TurtleDoc:
    def __init__(self, prefixes: dict[str, str], header: str):
        self.prefixes = dict(prefixes)
        self.header = header
        self.blocks: list[tuple[str, list[tuple[str, list[object]]], str | None]] = []
        self._used: set[str] = set()

    def term(self, t: object) -> str:
        if isinstance(t, Lit):
            if t.lang:
                return f'"{_escape(t.value)}"@{t.lang}'
            if t.datatype:
                return f'"{_escape(t.value)}"^^{self.term(t.datatype)}'
            return f'"{_escape(t.value)}"'
        s = str(t)
        if s == "a":
            return "a"
        if s.startswith("<") and s.endswith(">"):
            return self._compact(s[1:-1])
        if s.startswith("http://") or s.startswith("https://") or s.startswith("urn:"):
            return self._compact(s)
        prefix, sep, local = s.partition(":")
        if sep and prefix in self.prefixes:
            if _LOCAL_OK.match(local) or local == "":
                self._used.add(prefix)
                return s
            return f"<{self.prefixes[prefix]}{local}>"
        raise ValueError(f"not a term: {s!r}")

    def _compact(self, iri: str) -> str:
        best = None
        for p, ns in self.prefixes.items():
            if iri.startswith(ns) and (best is None or len(ns) > len(self.prefixes[best])):
                best = p
        if best is not None:
            local = iri[len(self.prefixes[best]):]
            if _LOCAL_OK.match(local):
                self._used.add(best)
                return f"{best}:{local}"
        return f"<{iri}>"

    def add(self, subject: str, pairs: list[tuple[str, list[object]]], comment: str | None = None) -> None:
        kept = [(p, objs) for p, objs in pairs if objs]
        if kept:
            self.blocks.append((subject, kept, comment))

    def render(self) -> str:
        body: list[str] = []
        for subject, pairs, comment in self.blocks:
            if comment:
                body.append(f"# {comment}")
            subj = self.term(subject)
            lines = []
            for i, (p, objs) in enumerate(pairs):
                pred = self.term(p)
                rendered = [self.term(o) for o in objs]
                joined = " ,\n        ".join(rendered) if len(rendered) > 2 else " , ".join(rendered)
                end = " ." if i == len(pairs) - 1 else " ;"
                lines.append(("" if i == 0 else "    ") + f"{pred} {joined}{end}")
            body.append(f"{subj} " + "\n".join(lines))
            body.append("")
        head = [f"# {line}" if line else "#" for line in self.header.splitlines()]
        decls = [f"@prefix {p}: <{ns}> ." for p, ns in sorted(self.prefixes.items()) if p in self._used]
        return "\n".join(head + decls + [""] + body).rstrip() + "\n"
