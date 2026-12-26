"""Convert a SARIF 2.1.0 file into tier 4 Turtle under the code-weakness and assessment classes.

The file is checked before anything is written, and a file that fails yields errors and no Turtle.
Three rules keep the result honest:

- Nothing is invented. A result with no level gets no severity, and a suppression with no
  justification is not written.
- A value the tool stated is kept on the tool's own scale. The five-level rating beside it is a
  mapping and names the rating it came from.
- What the classes cannot hold yet is left out and counted in the header of the output.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import quote, unquote

from .catalog import Catalog
from .turtle import Lit, TurtleDoc

LEVELS = {"none": "cw:noneLevel", "note": "cw:noteLevel", "warning": "cw:warningLevel", "error": "cw:errorLevel"}
LEVEL_TO_FIVE = {"none": "assess:informationalSeverity", "note": "assess:lowSeverity",
                 "warning": "assess:mediumSeverity", "error": "assess:highSeverity"}
SCORE_TO_FIVE = ((Decimal(9), "assess:criticalSeverity"), (Decimal(7), "assess:highSeverity"),
                 (Decimal(4), "assess:mediumSeverity"), (Decimal(0), "assess:lowSeverity"))
COMPUTED_FINGERPRINT = "ocat-rule-file-line/1"
_CWE_ID = re.compile(r"^CWE-0*([1-9][0-9]{0,6})$", re.IGNORECASE)
_CWE_TAG = re.compile(r"^(?:.*/)?cwe-0*([1-9][0-9]{0,6})$", re.IGNORECASE)
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*:")
# The UTC forms of SARIF 3.9: a date alone, or a date and a time to the hour, minute, second or less.
_UTC = re.compile(r"([0-9]{4}-[0-9]{2}-[0-9]{2})"
                  r"(?:T([0-9]{2})(?::([0-9]{2})(?::([0-9]{2})(\.[0-9]+)?)?)?Z|Z)?")
_IRI = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*:[^\s<>\"{}|\\^`]+$")
_LABEL_MAX = 200


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "unnamed"


def _as_list(value) -> list:
    return value if isinstance(value, list) else []


def _as_dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def _index(value, size: int) -> int | None:
    """value, when it is a position in a list of that size."""
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < size else None


def _utc_time(value) -> tuple[str | None, datetime | None, int] | None:
    """(xsd:dateTime text, moment, how many of hour, minute and second were stated) of a UTC time.
    None when value is not one. The text is None when the time exists but xsd:dateTime cannot hold it:
    hour 24 or a leap second."""
    m = _UTC.fullmatch(value) if isinstance(value, str) else None
    if not m:
        return None
    date, hour, minute, second = m.group(1), int(m.group(2) or 0), int(m.group(3) or 0), int(m.group(4) or 0)
    fraction = (m.group(5) or "")[:7]
    try:
        day = datetime.fromisoformat(f"{date}T00:00:00+00:00")
    except ValueError:
        return None
    if hour == 24:
        return (None, None, 0) if not (minute or second or (m.group(5) or "").strip(".0")) else None
    if hour > 23 or minute > 59 or second > 60:
        return None
    if second == 60:
        return None, None, 0
    moment = day.replace(hour=hour, minute=minute, second=second, microsecond=int(fraction[1:].ljust(6, "0")))
    precision = sum(m.group(i) is not None for i in (2, 3, 4))
    return f"{date}T{hour:02}:{minute:02}:{second:02}{fraction}Z", moment, precision


def _cwe(text, pattern=_CWE_ID) -> str | None:
    """The identifier as the list writes it, CWE-78, whatever padding the tool used."""
    m = pattern.match(text) if isinstance(text, str) else None
    return f"CWE-{m.group(1)}" if m else None


class _Run:
    """One SARIF run, read into plain values. Every problem found is added to `errors`."""

    def __init__(self, run: dict, where: str, strip_prefix: str | None, errors: list[str], left_out: dict[str, int]):
        self.where, self.strip_prefix, self.errors, self.left_out = where, strip_prefix, errors, left_out
        tool = _as_dict(run.get("tool"))
        driver = _as_dict(tool.get("driver"))
        self.tool = driver.get("name") if isinstance(driver.get("name"), str) else ""
        if not self.tool.strip():
            errors.append(f"{where}: tool.driver.name is missing")
        self.started, self.ended = self._times(_as_list(run.get("invocations")), where)
        if driver.get("version"):
            self._skip("tool versions")
        self.rules: dict[str, dict] = {}
        # Rule identifiers by tool component: the driver first, then tool.extensions in order.
        self.component_rules: list[list[str | None]] = []
        for c, component in enumerate([driver] + [_as_dict(e) for e in _as_list(tool.get("extensions"))]):
            path = f"{where}.tool.driver" if c == 0 else f"{where}.tool.extensions[{c - 1}]"
            ids: list[str | None] = []
            for i, r in enumerate(_as_list(component.get("rules"))):
                ids.append(self._read_rule(_as_dict(r), f"{path}.rules[{i}]", ids))
            self.component_rules.append(ids)
        self.files: set[str] = set()
        self.artifacts: list[str | None] = []
        for i, a in enumerate(_as_list(run.get("artifacts"))):
            uri = self._uri(_as_dict(_as_dict(a).get("location")), f"{where}.artifacts[{i}]")
            self.artifacts.append(uri)
            if uri:
                self.files.add(uri)
        self.findings: list[dict] = []
        results = run.get("results")
        if not isinstance(results, list):
            errors.append(f"{where}: results is not a list")
            results = []
        for i, r in enumerate(results):
            self._read_result(_as_dict(r), f"{where}.results[{i}]")

    def _times(self, invocations: list, where: str) -> tuple[str | None, str | None]:
        """When the run started and ended, as its one invocation states it. Nothing is worked out:
        several invocations would need the earliest start and the latest end, so they are left out."""
        if not any(_as_dict(i).get(key) is not None for i in invocations for key in ("startTimeUtc", "endTimeUtc")):
            return None, None
        if len(invocations) > 1:
            self._skip("times of a run with several invocations")
            return None, None
        times = {}
        for key in ("startTimeUtc", "endTimeUtc"):
            value = _as_dict(invocations[0]).get(key)
            if value is None:
                continue
            read = _utc_time(value)
            if read is None:
                shown = value if isinstance(value, str) and len(value) <= 40 else type(value).__name__
                self.errors.append(f"{where}.invocations[0].{key}: {shown!r} is not a UTC time such as 2026-03-02T09:00:00Z")
            elif read[0] is None:
                self._skip("times that xsd:dateTime cannot hold")
            else:
                times[key] = read
        started, start, start_precision = times.get("startTimeUtc", (None, None, 0))
        ended, end, end_precision = times.get("endTimeUtc", (None, None, 0))
        if started and ended and end < start:
            # An end stated more roughly than the start is compared only as far as it was stated.
            cut = start
            if end_precision < start_precision or end.microsecond == 0:
                dropped = ("hour", "minute", "second")[end_precision:]
                cut = start.replace(microsecond=0, **dict.fromkeys(dropped, 0))
            if end < cut:
                self.errors.append(f"{where}.invocations[0]: the run ends before it starts")
            else:
                self._skip("end times stated too roughly to follow the start")
                ended = None
        return started, ended

    def _skip(self, what: str) -> None:
        self.left_out[what] = self.left_out.get(what, 0) + 1

    def _uri(self, artifact_location: dict, where: str) -> str | None:
        uri = artifact_location.get("uri")
        if not isinstance(uri, str) or not uri:
            index = _index(artifact_location.get("index"), len(self.artifacts))
            return None if index is None else self.artifacts[index]
        if self.strip_prefix and uri.startswith(self.strip_prefix):
            uri = uri[len(self.strip_prefix):]
        path = unquote(uri)
        if _SCHEME.match(uri) or path.startswith("/"):
            self.errors.append(f"{where}: {uri!r} is not a path inside the scanned code; "
                               "pass --strip-prefix with the part to remove")
            return None
        while path.startswith("./"):
            path = path[2:]
        return path or None

    def _place(self, location: dict, where: str) -> tuple[str, int | None, int | None] | None:
        """(file, start line, end line) of a SARIF location, or None when it names no file."""
        physical = _as_dict(location.get("physicalLocation"))
        uri = self._uri(_as_dict(physical.get("artifactLocation")), where)
        if uri is None:
            return None
        region = _as_dict(physical.get("region"))
        start, end = region.get("startLine"), region.get("endLine")
        if start is None:
            return uri, None, None
        if isinstance(start, bool) or not isinstance(start, int) or start < 1:
            self.errors.append(f"{where}: startLine {start!r} is not a line number from 1")
            return None
        if end is not None and (isinstance(end, bool) or not isinstance(end, int) or end < start):
            self.errors.append(f"{where}: endLine {end!r} is before startLine {start}")
            return None
        return uri, start, end if end != start else None

    def _level(self, value, where: str) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str) or value not in LEVELS:
            self.errors.append(f"{where}: level {value!r} is not one of {', '.join(LEVELS)}")
            return None
        return value

    def _score(self, properties: dict, where: str) -> str | None:
        raw = properties.get("security-severity")
        if raw is None:
            return None
        value = None
        if isinstance(raw, str) and len(raw) <= 12:
            text = raw.strip()
        elif isinstance(raw, (int, float)) and not isinstance(raw, bool) and -1 < raw < 11:
            text = repr(raw)
        else:
            text = ""
        try:
            value = Decimal(text)
        except InvalidOperation:
            pass
        written = format(value, "f") if value is not None and value.is_finite() else ""
        if not written or not 0 <= value <= 10 or len(written) > 12:
            shown = raw if isinstance(raw, str) and len(raw) <= 40 else type(raw).__name__
            self.errors.append(f"{where}: security-severity {shown!r} is not a number from 0 to 10")
            return None
        return written

    def _taxa(self, references: list) -> set[str]:
        found = set()
        for ref in references:
            cwe = _cwe(_as_dict(ref).get("id"))
            if cwe:
                found.add(cwe)
            else:
                self._skip("references to taxonomies other than CWE")
        return found

    def _read_rule(self, r: dict, where: str, earlier: list) -> str | None:
        """The rule's identifier. A rule that an earlier tool component already defined keeps that definition."""
        rid = r.get("id")
        if not isinstance(rid, str) or not rid:
            self.errors.append(f"{where}: id is missing")
            return None
        if rid in earlier:
            self.errors.append(f"{where}: duplicate rule id {rid!r}")
            return None
        if rid in self.rules:
            return rid
        properties = _as_dict(r.get("properties"))
        cwes = self._taxa([_as_dict(rel).get("target") for rel in _as_list(r.get("relationships"))])
        cwes |= {c for c in (_cwe(t, _CWE_TAG) for t in _as_list(properties.get("tags"))) if c}
        if _cwe(rid):
            cwes.add(_cwe(rid))
        label = _as_dict(r.get("shortDescription")).get("text") or r.get("name") or rid
        self.rules[rid] = {
            "label": str(label), "cwes": cwes,
            "level": self._level(_as_dict(r.get("defaultConfiguration")).get("level"), where),
            "score": self._score(properties, where),
        }
        return rid

    def _rule_of(self, r: dict) -> str | None:
        ref = _as_dict(r.get("rule"))
        rid = r.get("ruleId") or ref.get("id")
        if isinstance(rid, str) and rid:
            if rid not in self.rules:
                cwe = _cwe(rid)
                self.rules[rid] = {"label": rid, "cwes": {cwe} if cwe else set(), "level": None, "score": None}
            return rid
        extension = _index(_as_dict(ref.get("toolComponent")).get("index"), len(self.component_rules) - 1)
        rules = self.component_rules[0 if extension is None else extension + 1]
        index = _index(r.get("ruleIndex", ref.get("index")), len(rules))
        return None if index is None else rules[index]

    def _read_result(self, r: dict, where: str) -> None:
        if r.get("kind", "fail") != "fail":
            self._skip("results that do not report a failure (kind is not fail)")
            return
        if r.get("baselineState") == "absent":
            self._skip("results that are absent since the baseline")
            return
        rule_id = self._rule_of(r)
        rule = self.rules.get(rule_id, {"cwes": set(), "level": None, "score": None})
        text = _as_dict(r.get("message")).get("text")
        if not isinstance(text, str) or not text.strip():
            text = rule_id
        if not text:
            self.errors.append(f"{where}: neither message.text nor a rule id")
            return
        places = [p for i, loc in enumerate(_as_list(r.get("locations")))
                  if (p := self._place(_as_dict(loc), f"{where}.locations[{i}]"))]
        if not places:
            self._skip("results without a location")
            return
        properties = _as_dict(r.get("properties"))
        cwes = set(rule["cwes"]) | self._taxa(_as_list(r.get("taxa")))
        stated = properties.get("cwe")
        cwes |= {c for c in (_cwe(x) for x in (stated if isinstance(stated, list) else [stated])) if c}
        flows = []
        for flow in _as_list(r.get("codeFlows")):
            for thread in _as_list(_as_dict(flow).get("threadFlows")):
                steps = []
                for j, tfl in enumerate(_as_list(_as_dict(thread).get("locations"))):
                    loc = _as_dict(_as_dict(tfl).get("location"))
                    place = self._place(loc, f"{where}.codeFlows step {j}")
                    if place and place[1] is not None:
                        steps.append((place, _as_dict(loc.get("message")).get("text")))
                if len(steps) >= 2:
                    flows.append(steps)
                else:
                    self._skip("code flows with fewer than two located steps")
        prints = [(k, v) for k, v in sorted(_as_dict(r.get("fingerprints")).items()) if isinstance(v, str) and v]
        prints += [(f"partial/{k}", v) for k, v in sorted(_as_dict(r.get("partialFingerprints")).items())
                   if isinstance(v, str) and v]
        if not prints and rule_id and places[0][1] is not None:
            digest = hashlib.sha256("\0".join([rule_id, places[0][0], str(places[0][1])]).encode()).hexdigest()
            prints = [(COMPUTED_FINGERPRINT, digest[:16])]
        reasons = []
        for s in _as_list(r.get("suppressions")):
            why = _as_dict(s).get("justification")
            if _as_dict(s).get("status", "accepted") != "accepted":
                self._skip("suppressions that are under review or rejected")
            elif isinstance(why, str) and why.strip():
                reasons.append(why.strip())
            else:
                self._skip("suppressions without a justification")
        for place in places + [p for steps in flows for p, _ in steps]:
            self.files.add(place[0])
        self.findings.append({
            "label": " ".join(text.split())[:_LABEL_MAX], "rule": rule_id, "places": places, "cwes": sorted(cwes),
            "level": self._level(r.get("level"), where) or rule["level"],
            "score": self._score(properties, where) or rule["score"],
            "flows": flows, "prints": prints, "reasons": reasons,
        })


def _five_level(level: str | None, score: str | None) -> tuple[str, str] | None:
    """(five-level individual, which native rating it was mapped from), or None with nothing to map."""
    if score is not None and Decimal(score) > 0:
        return next(five for floor, five in SCORE_TO_FIVE if Decimal(score) >= floor), "score"
    if level is not None:
        return LEVEL_TO_FIVE[level], "level"
    return None


def convert_sarif(cat: Catalog, doc: dict, source: str, base: str | None = None, scan: str | None = None,
                  strip_prefix: str | None = None, baseline: str | None = None) -> tuple[str, list[str]]:
    """Returns (turtle, errors). Turtle is empty when there are errors.

    `base` is the IRI prefix for the scanned code. Give two files the same base when they are scans of
    the same code, so that their files, regions and fingerprints are the same nodes; give each its own
    `scan` name so that the scans stay apart.
    """
    errors: list[str] = []
    left_out: dict[str, int] = {}
    if not isinstance(doc, dict) or doc.get("version") != "2.1.0":
        return "", ["version: expected SARIF 2.1.0"]
    if not isinstance(doc.get("runs"), list) or not doc["runs"]:
        return "", ["runs: expected at least one run"]
    scan_slug = _slug(scan or Path(source).name.split(".")[0])
    base = base or f"{cat.base}data/code/{scan_slug}/"
    for name, value in (("base", base), ("baseline", baseline)):
        if value is not None and not _IRI.match(value):
            return "", [f"{name}: {value!r} is not an IRI"]
    if not base.endswith("/") or "#" in base:
        return "", [f"base: {base!r} must end with / and hold no #, because names are added straight after it"]
    runs = [_Run(_as_dict(r), f"runs[{i}]", strip_prefix, errors, left_out) for i, r in enumerate(doc["runs"])]
    if errors:
        return "", errors

    def file_iri(uri: str) -> str:
        return f"{base}file/{quote(uri, safe='/')}"

    def place_iri(place: tuple) -> str:
        uri, start, end = place
        if start is None:
            return file_iri(uri)
        return f"{file_iri(uri)}#L{start}" + (f"-{end}" if end else "")

    def weakness_iri(cwe: str) -> str:
        return f"{cat.base}data/weakness-type/{cwe}"

    def print_iri(algorithm: str, text: str) -> str:
        return f"{base}fingerprint/{quote(algorithm, safe='')}/{quote(text, safe='')}"

    out = TurtleDoc(cat.prefixes, "")
    files, regions, weaknesses, prints = set(), set(), set(), set()
    for i, run in enumerate(runs):
        scan_iri = f"{base}scan/{scan_slug}" + (f"-{i}" if len(runs) > 1 else "")
        tool = _slug(run.tool)
        detector = f"{base}detector/{tool}"
        rule_iri = {rid: f"{base}rule/{tool}/{quote(rid, safe='')}" for rid in run.rules}
        finding_iri = [f"{scan_iri}/result/{j}" for j in range(len(run.findings))]
        files |= run.files
        out.add(f"<{scan_iri}>", [
            ("a", ["cw:WeaknessScan"]),
            ("rdfs:label", [Lit(f"{run.tool} scan" + ("" if scan_slug == tool else f" {scan_slug}")
                                + (f", run {i}" if len(runs) > 1 else ""))]),
            ("dcterms:source", [Lit(source)]),
            ("sd:executesSoftware", [f"<{detector}>"]),
            ("assess:startedAt", [Lit(run.started, datatype="xsd:dateTime")] if run.started else []),
            ("assess:endedAt", [Lit(run.ended, datatype="xsd:dateTime")] if run.ended else []),
            ("cw:hasBaseline", [f"<{baseline}>"] if baseline else []),
            ("cw:examinesFile", [f"<{file_iri(u)}>" for u in sorted(run.files)]),
            ("cco:ont00001986", [f"<{f}>" for f in finding_iri]),
        ])
        out.add(f"<{detector}>", [("a", ["cw:Detector"]), ("rdfs:label", [Lit(run.tool)])])
        out.add(f"<{base}rules/{tool}>", [
            ("a", ["assess:CriterionSet"]),
            ("rdfs:label", [Lit(f"{run.tool} rules")]),
            ("ia:hasPart", [f"<{rule_iri[rid]}>" for rid in sorted(run.rules)]),
        ])
        for rid in sorted(run.rules):
            rule = run.rules[rid]
            weaknesses |= rule["cwes"]
            out.add(f"<{rule_iri[rid]}>", [
                ("a", ["cw:DetectionRule"]),
                ("rdfs:label", [Lit(rule["label"])]),
                ("cw:ruleId", [Lit(rid)]),
                ("cw:ofWeaknessType", [f"<{weakness_iri(c)}>" for c in sorted(rule["cwes"])]),
            ])
        for j, f in enumerate(run.findings):
            me = finding_iri[j]
            weaknesses |= set(f["cwes"])
            regions |= {p for p in f["places"] if p[1] is not None}
            ratings = []
            if f["level"]:
                ratings.append((f"{me}/severity/level", "cw:resultLevelScale", ("assess:hasLevel", LEVELS[f["level"]]), None))
            if f["score"]:
                ratings.append((f"{me}/severity/score", "cw:securitySeverityScale",
                                ("assess:score", Lit(f["score"], datatype="xsd:decimal")), None))
            if mapped := _five_level(f["level"], f["score"]):
                ratings.append((f"{me}/severity/mapped", "assess:fiveLevelScale", ("assess:hasLevel", mapped[0]),
                                f"{me}/severity/{mapped[1]}"))
            flows = [f"{me}/flow/{k}" for k in range(len(f["flows"]))]
            prints |= set(f["prints"])
            out.add(f"<{me}>", [
                ("a", ["cw:WeaknessFinding"]),
                ("rdfs:label", [Lit(f["label"])]),
                ("assess:hasSubject", [f"<{place_iri(p)}>" for p in f["places"]]),
                ("assess:againstCriterion", [f"<{rule_iri[f['rule']]}>"] if f["rule"] else []),
                ("cw:ofWeaknessType", [f"<{weakness_iri(c)}>" for c in f["cwes"]]),
                ("assess:hasSeverity", [f"<{r[0]}>" for r in ratings]),
                ("cw:hasCodeFlow", [f"<{x}>" for x in flows]),
                ("cw:hasFingerprint", [f"<{print_iri(a, t)}>" for a, t in f["prints"]]),
            ])
            for iri, scale, value, came_from in ratings:
                out.add(f"<{iri}>", [
                    ("a", ["assess:SeverityRating"]),
                    ("assess:onScale", [scale]),
                    (value[0], [value[1]]),
                    ("assess:derivedFrom", [f"<{came_from}>"] if came_from else []),
                ])
            for flow, steps in zip(flows, f["flows"]):
                out.add(f"<{flow}>", [("a", ["cw:CodeFlow"]),
                                      ("cw:hasStep", [f"<{flow}/step/{n}>" for n in range(len(steps))])])
                for n, (place, text) in enumerate(steps):
                    regions.add(place)
                    out.add(f"<{flow}/step/{n}>", [
                        ("a", ["cw:FlowStep"]),
                        ("rdfs:label", [Lit(" ".join(text.split())[:_LABEL_MAX])] if isinstance(text, str) and text.strip() else []),
                        ("cw:stepIndex", [Lit(str(n), datatype="xsd:integer")]),
                        ("cw:atRegion", [f"<{place_iri(place)}>"]),
                    ])
            for k, reason in enumerate(f["reasons"]):
                out.add(f"<{me}/suppression/{k}>", [
                    ("a", ["assess:Suppression"]),
                    ("assess:suppresses", [f"<{me}>"]),
                    ("assess:reason", [Lit(reason)]),
                ])
    for cwe in sorted(weaknesses, key=lambda c: int(c.removeprefix("CWE-"))):
        out.add(f"<{weakness_iri(cwe)}>", [("a", ["cw:WeaknessType"]), ("rdfs:label", [Lit(cwe)]),
                                           ("cw:weaknessId", [Lit(cwe)])])
    for uri in sorted(files):
        out.add(f"<{file_iri(uri)}>", [("a", ["ia:DigitalFile"]), ("rdfs:label", [Lit(uri)]),
                                       ("ia:hasPath", [f"<{file_iri(uri)}#path>"])])
        out.add(f"<{file_iri(uri)}#path>", [("a", ["ia:FilePath"]), ("ia:identifierText", [Lit(uri)])])
    for place in sorted(regions, key=lambda p: (p[0], p[1], p[2] or 0)):
        out.add(f"<{place_iri(place)}>", [
            ("a", ["cw:CodeRegion"]),
            ("cw:inFile", [f"<{file_iri(place[0])}>"]),
            ("cw:startLine", [Lit(str(place[1]), datatype="xsd:integer")]),
            ("cw:endLine", [Lit(str(place[2]), datatype="xsd:integer")] if place[2] else []),
        ])
    for algorithm, text in sorted(prints):
        out.add(f"<{print_iri(algorithm, text)}>", [("a", ["cw:Fingerprint"]), ("ia:identifierText", [Lit(text)]),
                                                    ("cw:fingerprintAlgorithm", [Lit(algorithm)])])
    out.header = f"Tier 4: weakness scan results, converted from {source} by `ocat convert-sarif`."
    if left_out:
        out.header += "\nLeft out, because the catalog cannot hold it yet or the file gave too little:"
        out.header += "".join(f"\n  {n} x {what}" for what, n in sorted(left_out.items()))
    text = out.render()
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return "", ["the file holds text that cannot be written as UTF-8 (half of a surrogate pair)"]
    return text, []


def convert_sarif_file(cat: Catalog, path: Path, **options) -> tuple[str, list[str]]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        return "", [f"{path.name}: not JSON ({exc.msg} at line {exc.lineno})"]
    except UnicodeDecodeError:
        return "", [f"{path.name}: not UTF-8 text"]
    except RecursionError:
        return "", [f"{path.name}: nested too deeply to read"]
    try:
        source = str(path.resolve().relative_to(cat.root))
    except ValueError:
        source = path.name
    return convert_sarif(cat, doc, source=source, **options)
