"""Convert gateway service descriptors (gw/1), and one policy, into tier 4 agent-capability data.

Every input is checked before anything is written, and one that fails yields errors and no output.

- Only the fields that the module has terms for are written: identifiers, versions, names, risks,
  modes, approval needs, cost models and amounts, estimators, logical names, concept tags and whether
  a capability is proposed. Descriptions, commands, addresses, environment names and every other field
  are left out and counted in the header of the output.
- Nothing is invented. A missing cost or approval need stays missing. Where the gateway's code uses a
  default (the billable modes of a cost, and the fields of a policy) the default is written and counted.
- No request, grant or decision is written, because no input file holds one.

`reduce_descriptor` writes a descriptor with only the mapped fields, which is the form kept under
vendor/.
"""
from __future__ import annotations

import json
import math
import re
import stat
from decimal import Decimal
from pathlib import Path

from .catalog import Catalog
from .controls import _IRI, _count, _load, _shown, _writable
from .turtle import Lit, TurtleDoc

_MAX_BYTES = 5_000_000
_MAX_USD = 10 ** 12  # far above any price, and keeps every amount short to write
_ID = re.compile(r"[a-z][a-z0-9-]{0,63}")
_NAME = re.compile(r"[a-z][a-z0-9_.-]{0,63}")
_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.\-]+)?")
_LOGICAL = re.compile(r"[a-z][a-z0-9_]{0,63}\.[a-z][a-z0-9_.\-]{0,62}")
_TAG = re.compile(r"[a-z][a-z0-9_]{0,63}:[a-z][a-z0-9_.]{0,95}")
_QUALIFIED = re.compile(r"[a-z][a-z0-9-]{0,63}\.[a-z][a-z0-9_.-]{0,63}")
_APPROVAL_PATTERN = re.compile(r"\*|[a-z][a-z0-9-]{0,63}\.\*|[a-z][a-z0-9-]{0,63}\.[a-z][a-z0-9_.-]{0,63}")
_STEM = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.\-]{0,63}")

_KINDS = ("cli", "http", "mcp", "inproc")
_RISKS = ("read", "write", "exec", "net")
_MODES = ("fake", "offline", "real")
_APPROVALS = {"never": "cap:approvalNever", "real": "cap:approvalReal", "always": "cap:approvalAlways"}
_COSTS = {"none": "cap:noCost", "fixed": "cap:fixedCost", "estimated": "cap:estimatedCost",
          "unknown": "cap:unknownCost"}
_AVAILABILITY = ("available", "proposed")

_SERVICE_FIELDS = ("gw", "id", "version", "kind", "capabilities")
_CAPABILITY_FIELDS = ("name", "risk", "riskByMode", "modes", "approval", "cost", "logical", "implements",
                      "availability")
_COST_FIELDS = ("model", "fixedUsd", "billableModes", "estimator")

_BUDGETS = ("perCallUsd", "perRunUsd", "perFactoryUsd", "perDayUsd")
_SURFACES = ("http", "mcp")
# The gateway's DEFAULT_POLICY (src/policy.mjs), for the fields a policy file leaves out.
_DEFAULTS = {"defaultMode": "fake", "allowModes": list(_MODES), "allowRisks": list(_RISKS),
             "surfaceRisks": {"http": ["read", "write"], "mcp": ["read", "write"]},
             "approval": {"modes": ["real"], "risks": ["net"], "capabilities": []},
             "unknownCost": "reserve", "maxDepth": 3}
_POLICY_DROPPED = ("routes", "roots", "allowRemoteHttp")
_POLICY_FIELDS = ("gw", *_DEFAULTS, "budgets", "allowServices", "denyServices", "denyCapabilities",
                  *_POLICY_DROPPED)


def _tally(left_out: dict[str, int], what: str) -> None:
    left_out[what] = left_out.get(what, 0) + 1


def _others(obj: dict, kept: tuple, prefix: str, left_out: dict[str, int]) -> None:
    for key in obj:
        if key not in kept:
            _count(left_out, key, prefix)


def _is(value, choices) -> bool:
    return isinstance(value, str) and value in choices


def _matches(value, pattern: re.Pattern) -> bool:
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _is_gw1(value) -> bool:
    return type(value) is int and value == 1


def _amount(value, where: str, errors: list[str]) -> str | None:
    """The amount as a decimal numeral."""
    if type(value) not in (int, float) or (type(value) is float and not math.isfinite(value)) \
            or not 0 <= value <= _MAX_USD:
        errors.append(f"{where}: expected an amount in US dollars, from 0")
        return None
    if value == 0:
        return "0" if type(value) is int else "0.0"
    dec = Decimal(repr(value))
    if dec.adjusted() < -18:
        errors.append(f"{where}: amount has too many decimal places")
        return None
    return format(dec, "f")


def _listed(value, where: str, good, errors: list[str]) -> list[str]:
    """A list of texts that pass `good`, without repeats."""
    if not (isinstance(value, list) and all(good(item) for item in value)):
        errors.append(f"{where}: expected a list of allowed values")
        return []
    return list(dict.fromkeys(value))


def _cost(cost, where: str, errors: list[str], left_out: dict[str, int], modes: list[str]) -> dict:
    if not isinstance(cost, dict):
        errors.append(f"{where}: expected an object")
        return {}
    _others(cost, _COST_FIELDS, "cost ", left_out)
    model = cost.get("model")
    if not _is(model, _COSTS):
        errors.append(f"{where}.model: expected one of {', '.join(_COSTS)}")
        return {}
    out: dict = {"model": model}
    if "fixedUsd" in cost:
        if model != "fixed":
            errors.append(f"{where}: fixedUsd is only allowed when model is fixed")
        else:
            out["fixedUsd"] = _amount(cost["fixedUsd"], f"{where}.fixedUsd", errors)
    elif model == "fixed":
        errors.append(f"{where}: a fixed cost needs fixedUsd")
    billable = None
    if "billableModes" in cost:
        billable = _listed(cost["billableModes"], f"{where}.billableModes", lambda m: _is(m, _MODES), errors)
    if "estimator" in cost:
        if model != "estimated":
            errors.append(f"{where}: estimator is only allowed when model is estimated")
        else:
            estimator = cost["estimator"]
            if not (isinstance(estimator, dict) and _matches(estimator.get("capability"), _NAME)):
                errors.append(f"{where}.estimator: expected an object that names a capability")
            else:
                _others(estimator, ("capability",), "estimator ", left_out)
                out["estimator"] = estimator["capability"]
    elif model == "estimated":
        errors.append(f"{where}: an estimated cost needs an estimator")
    if model != "none":
        if not modes:
            errors.append(f"{where}: a cost needs the capability to declare modes")
        if billable is None:
            if modes and "real" not in modes:
                errors.append(f"{where}: billableModes omitted, but 'real' is not in modes")
            else:
                billable = ["real"]  # the gateway's default
                _tally(left_out, "billableModes left out, real written")
        elif billable == []:
            errors.append(f"{where}.billableModes: expected at least one mode")
        elif modes and not set(billable) <= set(modes):
            errors.append(f"{where}.billableModes: must be a subset of the capability's modes")
        if billable is not None:
            out["billableModes"] = billable
    elif billable is not None:
        _tally(left_out, "billableModes of no cost")
    return out


def _capability(cap, where: str, errors: list[str], left_out: dict[str, int]) -> dict | None:
    if not isinstance(cap, dict):
        errors.append(f"{where}: expected an object")
        return None
    name = cap.get("name")
    if not _matches(name, _NAME):
        errors.append(f"{where}.name: {_shown(name)} is not a capability name")
        return None
    where = f"{where} ({name})"
    _others(cap, _CAPABILITY_FIELDS, "capability ", left_out)
    out: dict = {"name": name}
    if _is(cap.get("risk"), _RISKS):
        out["risk"] = cap["risk"]
    else:
        errors.append(f"{where}.risk: expected one of {', '.join(_RISKS)}")
    modes: list[str] = []
    if "modes" in cap:
        modes = _listed(cap["modes"], f"{where}.modes", lambda m: _is(m, _MODES), errors)
        if cap["modes"] == []:
            errors.append(f"{where}.modes: expected at least one mode")
        out["modes"] = [m for m in _MODES if m in modes]
    if "riskByMode" in cap:
        by_mode = cap["riskByMode"]
        if not (isinstance(by_mode, dict) and all(k in _MODES and _is(v, _RISKS) for k, v in by_mode.items())):
            errors.append(f"{where}.riskByMode: expected modes, each with a risk")
        elif not set(by_mode) <= set(modes):
            errors.append(f"{where}.riskByMode: must be a subset of the capability's modes")
        else:
            out["riskByMode"] = {m: by_mode[m] for m in _MODES if m in by_mode}
    for key, choices in (("approval", _APPROVALS), ("availability", _AVAILABILITY)):
        if key in cap:
            if _is(cap[key], choices):
                out[key] = cap[key]
            else:
                errors.append(f"{where}.{key}: expected one of {', '.join(choices)}")
    if "cost" in cap:
        out["cost"] = _cost(cap["cost"], f"{where}.cost", errors, left_out, modes)
    for key, pattern in (("logical", _LOGICAL), ("implements", _TAG)):
        if key in cap:
            out[key] = sorted(_listed(cap[key], f"{where}.{key}", lambda v, p=pattern: _matches(v, p), errors))
    return out


def _service(doc, source: str, errors: list[str], left_out: dict[str, int]) -> dict | None:
    if not isinstance(doc, dict):
        errors.append(f"{source}: expected a JSON object")
        return None
    before = len(errors)
    if not _is_gw1(doc.get("gw")):
        errors.append(f"{source}: gw is not 1")
    _others(doc, _SERVICE_FIELDS, "service ", left_out)
    out: dict = {}
    for key, good, what in (("id", lambda v: _matches(v, _ID), "a service identifier"),
                            ("version", lambda v: _matches(v, _VERSION), "a version such as 1.0.0"),
                            ("kind", lambda v: _is(v, _KINDS), f"one of {', '.join(_KINDS)}")):
        if good(doc.get(key)):
            out[key] = doc[key]
        else:
            errors.append(f"{source}: {key} is not {what}")
    listed = doc.get("capabilities")
    if not (isinstance(listed, list) and listed):
        errors.append(f"{source}: expected a list of at least one capability")
        return None
    capabilities: dict[str, dict] = {}
    for i, item in enumerate(listed):
        cap = _capability(item, f"{source}: capabilities[{i}]", errors, left_out)
        if cap is None:
            continue
        if cap["name"] in capabilities:
            errors.append(f"{source}: the capability {cap['name']} appears twice")
        capabilities[cap["name"]] = cap
    for cap in capabilities.values():
        estimator = cap.get("cost", {}).get("estimator")
        if estimator is not None:
            if estimator == cap["name"]:
                errors.append(f"{source}: {cap['name']}: a capability cannot estimate its own cost")
            else:
                target = capabilities.get(estimator)
                if target is None or target.get("risk") != "read" \
                        or any(r != "read" for r in target.get("riskByMode", {}).values()):
                    errors.append(f"{source}: {cap['name']}: the estimator {estimator} is not a read capability "
                                  "of this service")
    out["capabilities"] = [capabilities[n] for n in sorted(capabilities)]
    return out if len(errors) == before else None


def reduce_descriptor(doc, left_out: dict[str, int] | None = None) -> tuple[str, list[str]]:
    """Returns (json, errors): the descriptor with only the mapped fields, one capability to a line."""
    errors: list[str] = []
    dropped: dict[str, int] = {}
    service = _service(doc, "descriptor", errors, dropped)
    if service is None or errors:
        return "", errors
    if left_out is not None:
        left_out.update(dropped)
    lines = []
    for cap in doc["capabilities"]:  # in the source's order, with the source's values
        kept = {k: cap[k] for k in _CAPABILITY_FIELDS if k in cap}
        if "cost" in kept:
            cost = {k: kept["cost"][k] for k in _COST_FIELDS if k in kept["cost"]}
            if cost.get("model") == "none":
                cost.pop("billableModes", None)
            if "estimator" in cost:
                cost["estimator"] = {"capability": cost["estimator"]["capability"]}
            kept["cost"] = cost
        lines.append(json.dumps({"name": cap["name"], **kept}))
    head = "".join(f'"{k}": {json.dumps(doc[k])},\n' for k in _SERVICE_FIELDS[:-1])
    return "{\n" + head + '"capabilities": [\n' + ",\n".join(lines) + "\n]\n}\n", []


def _policy(doc, source: str, errors: list[str], left_out: dict[str, int]) -> dict | None:
    """The policy with the gateway's defaults filled in."""
    before = len(errors)
    if not isinstance(doc, dict):
        errors.append(f"{source}: expected a JSON object")
        return None
    if not _is_gw1(doc.get("gw")):
        errors.append(f"{source}: gw is not 1")
    for key in doc:  # a misspelt field would change what the policy allows, so it is not dropped
        if key not in _POLICY_FIELDS:
            errors.append(f"{source}: {_shown(key)} is not a field of a policy")
    for key in _POLICY_DROPPED:
        if key in doc:
            _tally(left_out, f"policy {key}")

    def taken(key: str, given: dict, default, label: str | None = None):
        if key in given:
            return given[key]
        if default != []:
            _tally(left_out, f"policy {label or key} taken from the code's default")
        return default

    def section(key: str, fields: tuple) -> dict:
        value = doc.get(key, {})
        if not (isinstance(value, dict) and all(k in fields for k in value)):
            errors.append(f"{source}.{key}: expected an object with {', '.join(fields)}")
            return {}
        return value

    def matched(value, where: str, pattern: re.Pattern) -> list[str]:
        return sorted(_listed(value, where, lambda v, p=pattern: _matches(v, p), errors))

    def of(value, where: str, choices: tuple) -> list[str]:
        found = _listed(value, where, lambda v: _is(v, choices), errors)
        return [c for c in choices if c in found]

    out: dict = {}
    for key, choices in (("defaultMode", _MODES), ("unknownCost", ("reserve", "deny"))):
        value = taken(key, doc, _DEFAULTS[key])
        if _is(value, choices):
            out[key] = value
        else:
            errors.append(f"{source}.{key}: expected one of {', '.join(choices)}")
    for key, choices in (("allowModes", _MODES), ("allowRisks", _RISKS)):
        out[key] = of(taken(key, doc, _DEFAULTS[key]), f"{source}.{key}", choices)
    surfaces = section("surfaceRisks", _SURFACES)
    out["surfaces"] = {s: of(taken(s, surfaces, _DEFAULTS["surfaceRisks"][s], f"surfaceRisks.{s}"),
                             f"{source}.surfaceRisks.{s}", _RISKS) for s in _SURFACES}
    approval = section("approval", ("modes", "risks", "capabilities"))
    given = {k: taken(k, approval, _DEFAULTS["approval"][k], f"approval.{k}")
             for k in ("modes", "risks", "capabilities")}
    out["approvalModes"] = of(given["modes"], f"{source}.approval.modes", _MODES)
    out["approvalRisks"] = of(given["risks"], f"{source}.approval.risks", _RISKS)
    out["patterns"] = matched(given["capabilities"], f"{source}.approval.capabilities", _APPROVAL_PATTERN)
    out["budgets"] = {k: _amount(v, f"{source}.budgets.{k}", errors)
                      for k, v in section("budgets", _BUDGETS).items() if v is not None}
    depth = taken("maxDepth", doc, _DEFAULTS["maxDepth"])
    if type(depth) is int and 1 <= depth <= 10:
        out["maxDepth"] = depth
    else:
        errors.append(f"{source}.maxDepth: expected a whole number from 1 to 10")
    allowed = taken("allowServices", doc, None)
    out["allowServices"] = None if allowed is None else matched(allowed, f"{source}.allowServices", _ID)
    out["denyServices"] = matched(doc.get("denyServices", []), f"{source}.denyServices", _ID)
    out["denyCapabilities"] = matched(doc.get("denyCapabilities", []), f"{source}.denyCapabilities", _QUALIFIED)
    return out if len(errors) == before else None


def _boolean(value: bool) -> list:
    return [Lit("true" if value else "false", datatype="xsd:boolean")]


def _decimal(value: str | None) -> list:
    return [] if value is None else [Lit(value, datatype="xsd:decimal")]


def _values(kind: str, values) -> list[str]:
    return [f"cap:{v}{kind}" for v in values]


def convert_capabilities(inputs: list[tuple[str, object]], policy: tuple[str, object] | None = None,
                         base: str | None = None, attribution: str | None = None,
                         catalog: Catalog | None = None) -> tuple[str, list[str]]:
    """Returns (turtle, errors). Turtle is empty when there are errors.

    `inputs` are (name, parsed descriptor); `policy` is (file name, parsed policy). `base` is the IRI
    prefix of what is written. `attribution` is one line for the header that says where the inputs
    come from and on what terms.
    """
    cat = catalog or Catalog()
    errors: list[str] = []
    left_out: dict[str, int] = {}
    base = base or f"{cat.base}data/gateway/"
    if not _IRI.fullmatch(base) or not base.endswith("/") or "#" in base:
        errors.append(f"base: {_shown(base)} must be an IRI that ends with / and holds no #")
    if attribution is not None and (not attribution or not attribution.isprintable()):
        errors.append("attribution: expected one line of printable text")
    if not inputs:
        errors.append("no descriptor was given")
    services: dict[str, tuple[str, dict]] = {}
    for source, doc in inputs:
        service = _service(doc, source, errors, left_out)
        if service is None:
            continue
        if service["id"] in services:
            errors.append(f"{source}: the service {service['id']} appears twice")
        services[service["id"]] = (source, service)
    rules, stem = None, None
    if policy is not None:
        source, doc = policy
        stem = Path(source).stem
        if not _STEM.fullmatch(stem):
            errors.append(f"policy: the file name {_shown(stem)} cannot be used in an IRI")
        rules = _policy(doc, source, errors, left_out)
    if errors:
        return "", errors

    def service_iri(sid: str) -> str:
        return f"<{base}service/{sid}>"

    def capability_iri(sid: str, name: str) -> str:
        return f"<{base}capability/{sid}/{name}>"

    out = TurtleDoc(cat.prefixes, "")
    for sid, (_, service) in sorted(services.items()):
        version = f"<{base}version/{sid}/{service['version']}>"
        out.add(service_iri(sid), [
            ("a", ["cap:Service"]),
            ("rdfs:label", [Lit(sid)]),
            ("cap:serviceId", [Lit(sid)]),
            ("cap:serviceKind", [Lit(service["kind"])]),
            ("ia:hasVersion", [version]),
            ("cap:offers", [capability_iri(sid, c["name"]) for c in service["capabilities"]]),
        ])
        out.add(version, [("a", ["ia:VersionIdentifier"]), ("ia:identifierText", [Lit(service["version"])])])
        for cap in service["capabilities"]:
            cost = cap.get("cost", {})
            qualified = f"{sid}.{cap['name']}"
            out.add(capability_iri(sid, cap["name"]), [
                ("a", ["cap:Capability"]),
                ("rdfs:label", [Lit(qualified)]),
                ("cap:capabilityName", [Lit(cap["name"])]),
                ("cap:qualifiedName", [Lit(qualified)]),
                ("cap:risk", _values("Risk", [cap["risk"]])),
                *((f"cap:riskWhen{m.title()}", _values("Risk", [r])) for m, r in cap.get("riskByMode", {}).items()),
                ("cap:supportsMode", _values("Mode", cap.get("modes", []))),
                ("cap:approvalNeed", [_APPROVALS[cap["approval"]]] if "approval" in cap else []),
                ("cap:costModel", [_COSTS[cost["model"]]] if cost else []),
                ("cap:fixedUsd", _decimal(cost.get("fixedUsd"))),
                ("cap:billableIn", _values("Mode", [m for m in _MODES if m in cost.get("billableModes", [])])),
                ("cap:estimatedBy", [capability_iri(sid, cost["estimator"])] if "estimator" in cost else []),
                ("cap:logicalName", [Lit(v) for v in cap.get("logical", [])]),
                ("cap:conceptTag", [Lit(v) for v in cap.get("implements", [])]),
                ("cap:proposed", _boolean(True) if cap.get("availability") == "proposed" else []),
            ])
    if rules is not None:
        _add_policy(out, f"{base}policy/{stem}", stem, rules, services, left_out, service_iri, capability_iri)
    out.header = ("Tier 4: services, their capabilities and a call policy, converted by "
                  "`ocat convert-capabilities` from\n"
                  + "\n".join(f"  {s}" for s in sorted([s for s, _ in services.values()]
                                                       + ([policy[0]] if policy else []))))
    if attribution:
        out.header += f"\n{attribution}"
    if left_out:
        out.header += "\nLeft out or filled in, because only what the module has terms for is written:"
        out.header += "".join(f"\n  {n} x {what}" for what, n in sorted(left_out.items()))
    return _writable(out.render(), label="the output")


def _add_policy(out: TurtleDoc, iri: str, label: str, rules: dict, services: dict, left_out: dict[str, int],
                service_iri, capability_iri) -> None:
    qualified = {f"{sid}.{c['name']}": capability_iri(sid, c["name"])
                 for sid, (_, s) in services.items() for c in s["capabilities"]}
    by_id = {sid: service_iri(sid) for sid in services}

    def known(key: str, table: dict) -> list[str]:
        for name in rules[key] or []:
            if name not in table:
                _tally(left_out, f"{key} name not in the input")
        return [table[n] for n in rules[key] or [] if n in table]

    out.add(f"<{iri}>", [
        ("a", ["cap:Policy"]),
        ("rdfs:label", [Lit(label)]),
        ("cap:defaultMode", _values("Mode", [rules["defaultMode"]])),
        ("cap:allowsMode", _values("Mode", rules["allowModes"])),
        ("cap:allowsRisk", _values("Risk", rules["allowRisks"])),
        ("cap:hasSurfaceLimit", [f"<{iri}/surface/{s}>" for s in _SURFACES]),
        ("cap:approvalForMode", _values("Mode", rules["approvalModes"])),
        ("cap:approvalForRisk", _values("Risk", rules["approvalRisks"])),
        ("cap:approvalPattern", [Lit(p) for p in rules["patterns"]]),
        *((f"cap:{k}", _decimal(rules["budgets"].get(k))) for k in _BUDGETS),
        ("cap:unknownCostRule", [Lit(rules["unknownCost"])]),
        ("cap:maxDepth", [Lit(str(rules["maxDepth"]), datatype="xsd:positiveInteger")]),
        ("cap:restrictsServices", _boolean(rules["allowServices"] is not None)),
        ("cap:allowsOnlyService", known("allowServices", by_id)),
        ("cap:deniesService", known("denyServices", by_id)),
        ("cap:deniesCapability", known("denyCapabilities", qualified)),
    ])
    for surface in _SURFACES:
        out.add(f"<{iri}/surface/{surface}>", [
            ("a", ["cap:SurfaceLimit"]),
            ("cap:limitsSurface", [f"cap:{surface}Surface"]),
            ("cap:surfaceAllowsRisk", _values("Risk", rules["surfaces"][surface])),
        ])


def _read_file(cat: Catalog, path: Path) -> tuple[str, object, list[str]]:
    """(the name to write, the parsed file, errors). A missing file raises FileNotFoundError."""
    try:
        name = str(path.resolve().relative_to(cat.root))
    except (ValueError, OSError, RuntimeError):
        name = path.name
    try:
        st = path.stat()
        if not stat.S_ISREG(st.st_mode):
            return name, None, [f"{path.name}: not a regular file"]
        if st.st_size > _MAX_BYTES:
            return name, None, [f"{path.name}: larger than {_MAX_BYTES} bytes"]
    except FileNotFoundError:
        raise
    except OSError as exc:
        return name, None, [f"{path.name}: cannot be read ({exc.strerror})"]
    doc, errors = _load(path)
    return name, doc, errors


def convert_capabilities_files(cat: Catalog, paths: list[Path], policy: Path | None = None,
                               base: str | None = None, attribution: str | None = None) -> tuple[str, list[str]]:
    errors: list[str] = []
    read = []
    for path in [*paths, *([policy] if policy else [])]:
        name, doc, problems = _read_file(cat, path)
        errors += problems
        read.append((name, doc))
    if errors:
        return "", errors
    return convert_capabilities(read[:len(paths)], policy=read[len(paths)] if policy else None, base=base,
                                attribution=attribution, catalog=cat)


def reduce_descriptor_file(cat: Catalog, path: Path,
                           left_out: dict[str, int] | None = None) -> tuple[str, list[str]]:
    _, doc, errors = _read_file(cat, path)
    return ("", errors) if errors else reduce_descriptor(doc, left_out=left_out)
