"""ocat: build and check the ontology catalog.

Exit codes: 0 ok, 1 findings (checks failed, data does not conform, ontology inconsistent),
2 could not run (bad arguments, missing files or tools).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from rdflib import Graph

from .catalog import Catalog, CatalogError


def _cmd_import(cat: Catalog, args: argparse.Namespace) -> int:
    from .sources import import_game_factory
    lock = import_game_factory(Path(args.source), cat)
    for e in lock["entries"]:
        state = "modified" if e["modified"] else ("untracked" if not e["tracked"] else "clean")
        commit = (e["commit"] or "no commit")[:12]
        print(f"{e['snapshot']}  {e['repo']}@{commit} ({e['branch']}, {state})")
    print("next: ocat generate")
    return 0


def _cmd_generate(cat: Catalog, args: argparse.Namespace) -> int:
    from .generate import stale_outputs, write_outputs
    if args.check:
        stale = stale_outputs(cat)
        for p in stale:
            print(f"stale: {p}")
        return 1 if stale else 0
    for p in write_outputs(cat):
        print(f"wrote {p}")
    return 0


def _cmd_check(cat: Catalog, args: argparse.Namespace) -> int:
    from .checks import run_all
    state: dict = {}
    findings = run_all(cat, state)
    noted = state.get("notices", [])
    if args.json:
        print(json.dumps({"ok": not findings, "findings": [f.__dict__ for f in findings],
                          "notices": noted}, indent=2))
    else:
        for n in noted:
            print(f"notice: {n}")
        for f in findings:
            print(f)
        print("no findings" if not findings else f"{len(findings)} findings")
    return 1 if findings else 0


def _cmd_bar(cat: Catalog, args: argparse.Namespace) -> int:
    from . import bar
    from .checks import run_all
    tier3 = [m for m in cat.modules.values() if m.tier == "3"]
    if args.module:
        tier3 = [m for m in tier3 if m.id == args.module]
        if not tier3:
            raise CatalogError(f"{args.module} is not a tier 3 module")
    state: dict = {}
    findings = run_all(cat, state) if any(m.bar for m in tier3) else []
    if any(f.check == "parse" for f in findings):
        for f in findings:
            print(f)
        return 1
    code = 0
    for mod in tier3:
        print(f"{mod.id} ({'held' if mod.bar else 'not held'} to the bar)")
        deep = bar.deep_check(cat, mod.id, state["merged"]) if args.deep and mod.bar else []
        for item, status, failed in bar.status(cat, mod, findings, deep):
            note = bar.REMAINDER.get(item, "") if status == "met" else ""
            if item == 5 and args.deep:
                note = ""
            if item == 4 and mod.bar:
                note = (f"{len(failed)} findings in its files and imports; run ocat check" if failed
                        else "ocat check has no finding in its files and imports; HermiT is run by ocat reason")
                if others := len(findings) - len(failed):
                    note += f"; {others} findings elsewhere in the catalog"
            print(f"  item {item}  {status:<22}  {bar.ITEMS[item]}" + (f" ({note})" if note else ""))
            if item != 4:
                for f in failed:
                    print(f"          {f}")
            code = 1 if status == "not met" else code
    for n in state.get("notices", []):
        if any(n.startswith(f"{m.id}: ") for m in tier3):
            print(f"notice: {n}")
    return code


def _cmd_reason(cat: Catalog, args: argparse.Namespace) -> int:
    from .reason import reason
    r = reason(cat, with_examples=not args.no_examples)
    if r.error and not r.unsatisfiable and not r.consistent:
        print(f"error: {r.error}", file=sys.stderr)
        return 2 if "not installed" in r.error or "Java" in r.error or "FileNotFound" in r.error else 1
    for c in r.unsatisfiable:
        print(f"unsatisfiable: {c}")
    print("consistent, no unsatisfiable catalog classes" if r.consistent else "inconsistent")
    return 0 if r.consistent else 1


def _emit(text: str, out: str | None) -> int:
    """Write UTF-8 to `out`, or to standard output whatever encoding the locale gives it."""
    if not out:
        sys.stdout.flush()
        sys.stdout.buffer.write(text.encode("utf-8"))
        return 0
    try:
        Path(out).write_text(text, encoding="utf-8")
    except OSError as exc:
        print(f"error: cannot write {out} ({exc.strerror})", file=sys.stderr)
        return 1
    print(f"wrote {out}")
    return 0


def _is_same_file(out: str, path: str) -> bool:
    """False when either cannot be looked at; reading or writing it then says why."""
    try:
        return Path(out).samefile(path)
    except OSError:
        return False


def _cmd_convert(cat: Catalog, args: argparse.Namespace) -> int:
    from .checks import shacl_validate
    from .convert import convert_file
    text, errors = convert_file(cat, Path(args.file), base=args.base)
    if errors:
        for e in errors:
            print(f"error: {e}", file=sys.stderr)
        return 1
    if args.validate:
        ok, report = shacl_validate(cat, Graph().parse(data=text, format="turtle"))
        if not ok:
            print(report, file=sys.stderr)
            return 1
    return _emit(text, args.out)


def _cmd_convert_sarif(cat: Catalog, args: argparse.Namespace) -> int:
    from .checks import shacl_validate
    from .sarif import convert_sarif_file
    text, errors = convert_sarif_file(cat, Path(args.file), base=args.base, scan=args.scan,
                                      strip_prefix=args.strip_prefix, baseline=args.baseline)
    if errors:
        for e in errors:
            print(f"error: {e}", file=sys.stderr)
        return 1
    if args.validate:
        ok, report = shacl_validate(cat, Graph().parse(data=text, format="turtle"))
        if not ok:
            print(report, file=sys.stderr)
            return 1
    return _emit(text, args.out)


def _cmd_convert_controls(cat: Catalog, args: argparse.Namespace) -> int:
    from .checks import shacl_validate
    from .controls import convert_controls_file, reduce_index_file
    if args.out and _is_same_file(args.out, args.file):
        print("error: --out is the input file, which would be overwritten", file=sys.stderr)
        return 1
    if args.source_url is not None and not args.reduce:
        print("error: --source-url goes with --reduce", file=sys.stderr)
        return 1
    left_out: dict[str, int] = {}
    if args.reduce:
        text, errors = reduce_index_file(Path(args.file), source_url=args.source_url, left_out=left_out)
    else:
        text, errors = convert_controls_file(cat, Path(args.file), base=args.base)
    if errors:
        for e in errors:
            print(f"error: {e}", file=sys.stderr)
        return 1
    if args.validate:
        ok, report = shacl_validate(cat, Graph().parse(data=text, format="turtle"))
        if not ok:
            print(report, file=sys.stderr)
            return 1
    for what, n in sorted(left_out.items()):
        print(f"left out: {n} x {what}", file=sys.stderr)
    return _emit(text, args.out)


def _cmd_convert_capabilities(cat: Catalog, args: argparse.Namespace) -> int:
    from .capabilities import convert_capabilities_files, reduce_descriptor_file
    from .checks import shacl_report
    inputs = [*args.files, *([args.policy] if args.policy else [])]
    if args.out and any(_is_same_file(args.out, f) for f in inputs):
        print("error: --out is an input file, which would be overwritten", file=sys.stderr)
        return 1
    left_out: dict[str, int] = {}
    if args.reduce:
        if len(args.files) != 1 or any(x is not None for x in (args.policy, args.base, args.attribution)) \
                or args.validate:
            print("error: --reduce takes one descriptor and no --policy, --base, --attribution or --validate",
                  file=sys.stderr)
            return 1
        text, errors = reduce_descriptor_file(cat, Path(args.files[0]), left_out=left_out)
    else:
        text, errors = convert_capabilities_files(
            cat, [Path(f) for f in args.files], Path(args.policy) if args.policy else None,
            base=args.base, attribution=args.attribution)
    if errors:
        for e in errors:
            print(f"error: {e}", file=sys.stderr)
        return 1
    if args.validate:
        ok, results, report = shacl_report(cat, Graph().parse(data=text, format="turtle"))
        if not ok:
            print(report, file=sys.stderr)
            return 1
        _print_warnings(results)
    for what, n in sorted(left_out.items()):
        print(f"left out: {n} x {what}", file=sys.stderr)
    return _emit(text, args.out)


def _cmd_convert_routing(cat: Catalog, args: argparse.Namespace) -> int:
    from .checks import shacl_report
    from .routing import convert_routing_files, reduce_vectors_file
    if args.out and any(_is_same_file(args.out, f) for f in args.files):
        print("error: --out is an input file, which would be overwritten", file=sys.stderr)
        return 1
    left_out: dict[str, int] = {}
    if args.reduce:
        if len(args.files) != 1 or args.base is not None or args.attribution is not None or args.validate:
            print("error: --reduce takes one vector file and no --base, --attribution or --validate",
                  file=sys.stderr)
            return 1
        text, errors = reduce_vectors_file(cat, Path(args.files[0]), left_out=left_out)
    else:
        text, errors = convert_routing_files(cat, [Path(f) for f in args.files], base=args.base,
                                             attribution=args.attribution)
    if errors:
        for e in errors:
            print(f"error: {e}", file=sys.stderr)
        return 1
    if args.validate:
        ok, results, report = shacl_report(cat, Graph().parse(data=text, format="turtle"))
        if not ok:
            print(report, file=sys.stderr)
            return 1
        _print_warnings(results)
    for what, n in sorted(left_out.items()):
        print(f"left out: {n} x {what}", file=sys.stderr)
    return _emit(text, args.out)


def _print_warnings(results: Graph) -> None:
    """The warnings of a report that conforms: their number, then each rule and focus node."""
    from rdflib import Namespace
    sh = Namespace("http://www.w3.org/ns/shacl#")
    found = sorted((str(results.value(r, sh.sourceShape)).rsplit("#", 1)[-1], str(results.value(r, sh.focusNode)))
                   for r in results.objects(None, sh.result))
    print(f"warnings: {len(found)}", file=sys.stderr)
    for rule, focus in found:
        print(f"warning: {rule} on {focus}", file=sys.stderr)


def _cmd_convert_reading(cat: Catalog, args: argparse.Namespace) -> int:
    from .checks import shacl_validate
    from .reading import convert_reading_files
    paths, taxonomies = [Path(f) for f in args.files], [Path(f) for f in args.taxonomy]
    if args.out and any(_is_same_file(args.out, f) for f in [*args.files, *args.taxonomy]):
        print("error: --out is an input file, which would be overwritten", file=sys.stderr)
        return 1
    text, errors = convert_reading_files(cat, paths, taxonomies, args.base)
    if errors:
        for e in errors:
            print(f"error: {e}", file=sys.stderr)
        return 1
    if args.validate:
        ok, report = shacl_validate(cat, Graph().parse(data=text, format="turtle"))
        if not ok:
            print(report, file=sys.stderr)
            return 1
    return _emit(text, args.out)


def _cmd_validate(cat: Catalog, args: argparse.Namespace) -> int:
    from .checks import shacl_validate
    data = Graph()
    for f in args.files:
        data.parse(f, format="turtle")
    ok, report = shacl_validate(cat, data)
    print(report.strip())
    return 0 if ok else 1


def _cmd_site(cat: Catalog, args: argparse.Namespace) -> int:
    from .site import build_site
    out = Path(args.out)
    written = build_site(cat, out)
    print(f"wrote {len(written)} files to {out}")
    return 0


def _cmd_logic(cat: Catalog, args: argparse.Namespace) -> int:
    from .logic import LogicError, check_problems, declarations
    if not args.check:
        return _emit(declarations(cat, args.module), args.out)
    out = Path(args.out) if args.out else None
    try:
        problems = check_problems(cat, args.module, declarations_file=out)
    except LogicError as exc:
        print(f"malformed: {exc}")
        return 1
    for f, name in problems:
        print(f"stale: {f}" if name is None else f"undeclared: {f.name}: {name}")
    return 1 if problems else 0


def _cmd_modules(cat: Catalog, args: argparse.Namespace) -> int:
    for m in cat.modules.values():
        flag = " (generated)" if m.generated else (" (vendored)" if m.vendored else "")
        print(f"tier {m.tier:<6} {m.id:<26} {m.file}{flag}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ocat", description="Build and check the tiered BFO/CCO ontology catalog.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("modules", help="list modules by tier")
    s.set_defaults(fn=_cmd_modules)
    s = sub.add_parser("import-game-factory", help="snapshot game-factory inputs into sources/")
    s.add_argument("--source", required=True, help="directory holding the game-factory and game-factory-lines checkouts")
    s.set_defaults(fn=_cmd_import)
    s = sub.add_parser("generate", help="write the generated modules, Protégé catalog and alignment report")
    s.add_argument("--check", action="store_true", help="only report stale files; exit 1 if any")
    s.set_defaults(fn=_cmd_generate)
    s = sub.add_parser("check", help="run the structural checks and SHACL over the examples")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=_cmd_check)
    s = sub.add_parser("bar", help="print how each tier 3 module stands against the bar for a domain")
    s.add_argument("module", nargs="?", help="module id, such as scholarly (default: every tier 3 module)")
    s.add_argument("--deep", action="store_true",
                   help="also validate every broken example against the shapes (slow)")
    s.set_defaults(fn=_cmd_bar)
    s = sub.add_parser("reason", help="run HermiT for consistency and unsatisfiable classes (needs Java)")
    s.add_argument("--no-examples", action="store_true", help="leave out examples/tier4")
    s.set_defaults(fn=_cmd_reason)
    s = sub.add_parser("convert-game", help="convert a game's ontology.json to tier 4 Turtle")
    s.add_argument("file")
    s.add_argument("--base", help="IRI prefix for the game's entities (default: catalog base + data/<game>/)")
    s.add_argument("--out", help="write here instead of standard output")
    s.add_argument("--validate", action="store_true", help="also check the result against the SHACL shapes")
    s.set_defaults(fn=_cmd_convert)
    s = sub.add_parser("convert-sarif", help="convert a SARIF 2.1.0 file of scan results to tier 4 Turtle")
    s.add_argument("file")
    s.add_argument("--base", help="IRI prefix for the scanned code; give scans of the same code the same one "
                                  "(default: catalog base + data/code/<scan>/)")
    s.add_argument("--scan", help="name of this scan within the base (default: the file name up to its first dot)")
    s.add_argument("--strip-prefix", help="leading part to remove from file locations, such as file:///build/src/")
    s.add_argument("--baseline", help="IRI of the earlier scan this one is compared with")
    s.add_argument("--out", help="write here instead of standard output")
    s.add_argument("--validate", action="store_true", help="also check the result against the SHACL shapes")
    s.set_defaults(fn=_cmd_convert_sarif)
    s = sub.add_parser("convert-controls", help="convert a JSON index of NIST SP 800-53 controls to tier 4 Turtle")
    s.add_argument("file")
    s.add_argument("--base", help="IRI prefix for the catalog and its controls "
                                  "(default: catalog base + data/nist/sp800-53-r5/)")
    s.add_argument("--out", help="write here instead of standard output")
    s.add_argument("--source-url", help="with --reduce: where the input was taken from")
    either = s.add_mutually_exclusive_group()
    either.add_argument("--validate", action="store_true", help="also check the result against the SHACL shapes")
    either.add_argument("--reduce", action="store_true",
                        help="write the index with only NIST's facts instead of Turtle, as kept under vendor/; "
                             "also reads NIST's OSCAL catalog")
    s.set_defaults(fn=_cmd_convert_controls)
    s = sub.add_parser("convert-reading", help="convert corpus files of a reading collection to tier 4 Turtle")
    s.add_argument("files", nargs="+", metavar="FILE")
    s.add_argument("--taxonomy", action="append", default=[], metavar="FILE",
                   help="topics of the works; give it once for each corpus file, in the same order, or not at all")
    s.add_argument("--base", required=True, help="IRI prefix, ending with /, for the works, lists and topics")
    s.add_argument("--out", help="write here instead of standard output")
    s.add_argument("--validate", action="store_true", help="also check the result against the SHACL shapes")
    s.set_defaults(fn=_cmd_convert_reading)
    s = sub.add_parser("convert-capabilities",
                       help="convert gateway service descriptors and a policy to tier 4 Turtle")
    s.add_argument("files", nargs="+", metavar="FILE")
    s.add_argument("--policy", metavar="FILE", help="a gateway policy file to convert with them")
    s.add_argument("--base", help="IRI prefix, ending with /, for what is written "
                                  "(default: catalog base + data/gateway/)")
    s.add_argument("--attribution", help="one line for the header: where the inputs come from and on what terms")
    s.add_argument("--out", help="write here instead of standard output")
    s.add_argument("--validate", action="store_true", help="also check the result against the SHACL shapes")
    s.add_argument("--reduce", action="store_true",
                   help="write one descriptor with only the mapped fields instead of Turtle, as kept under vendor/")
    s.set_defaults(fn=_cmd_convert_capabilities)
    s = sub.add_parser("convert-routing",
                       help="convert the conformance vectors of a message bridge to tier 4 Turtle")
    s.add_argument("files", nargs="+", metavar="FILE")
    s.add_argument("--base", help="IRI prefix for what is written (default: catalog base + data/postoffice/)")
    s.add_argument("--attribution", metavar="TEXT", help="a line for the header: where the inputs come from")
    s.add_argument("--out", help="write here instead of standard output")
    s.add_argument("--validate", action="store_true", help="also check the result against the SHACL shapes")
    s.add_argument("--reduce", action="store_true", help="write one vector file with only the kept fields")
    s.set_defaults(fn=_cmd_convert_routing)
    s = sub.add_parser("validate", help="check Turtle instance files against the SHACL shapes")
    s.add_argument("files", nargs="+")
    s.set_defaults(fn=_cmd_validate)
    s = sub.add_parser("logic", help="write a module's declarations for the OntoLogic logic companion")
    s.add_argument("module", help="module id, such as control-assurance")
    s.add_argument("--out", help="write here instead of standard output")
    s.add_argument("--check", action="store_true",
                   help="exit 1 if --out (default: logic/MODULE/declarations.logic) is stale, or if a file "
                        "in logic/MODULE/ uses a name that nothing declares")
    s.set_defaults(fn=_cmd_logic)
    s = sub.add_parser("site", help="build the GitHub Pages site that serves each module at its IRI")
    s.add_argument("--out", default="output/site", help="directory to write (emptied first)")
    s.set_defaults(fn=_cmd_site)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        cat = Catalog()
        return args.fn(cat, args)
    except (CatalogError, FileNotFoundError, ValueError) as exc:
        where = ""
        if "recursive rdf:rest" in str(exc):  # rdflib does not say which file
            from .checks import parse_modules
            where = "".join(f"{f.where}: " for f in parse_modules(cat)[1])
        print(f"error: {where}{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
