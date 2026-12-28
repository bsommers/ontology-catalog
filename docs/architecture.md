# Architecture

The catalog is Turtle files plus a small Python tool, `ocat` (`src/ontology_catalog/`), that
generates some modules from game-factory sources and checks all of them.

## Data flow

```mermaid
flowchart LR
  subgraph game-factory checkouts
    ac[game-factory<br/>actions.json, kinds.json, examples]
    gl[game-factory-lines<br/>vocab/*.vocab.json, flx.context.jsonld]
  end
  ac -- ocat import-game-factory --> snap[sources/game-factory/<br/>+ sources.lock.json]
  gl -- ocat import-game-factory --> snap
  snap -- ocat generate --> gen[game-action.ttl<br/>game-factory-lines.ttl<br/>examples/tier4/*.ttl]
  own[examples/game/<br/>invented game file] -- ocat generate --> gen
  map[mappings/game-factory-lines.json] -- ocat generate --> br[bridges/*.ttl<br/>alignment report]
  snap --> br
  hand[hand-written modules<br/>tier2, game-core, game-asset, game-production] --> br
  gen & br & hand -- ocat check / reason / pytest --> ok((findings))
```

Generation reads only the snapshot, never the live checkouts, so it is repeatable and
`ocat generate --check` can say whether committed files are current. The lock file records, for each
input, the repository commit, branch, whether the file is tracked and whether it had local changes.

The snapshot is taken from the main branches of `game-factory` and `game-factory-lines`. It holds 51
actions, 11 entity kinds and 13 relations, two game files and eight vocabulary packs. `gm`, `gf` and `fm` are at
version 1.2.0 and the other five at 1.0.0. `ocat generate` stops if a kind or relation of
`kinds.json` has no catalog term in `convert.py`, or if the mapping table names a term the packs lack.
The alignment report lists every pack class, property and concept scheme that is not mapped.

## Modules (`src/ontology_catalog/`)

| File | Responsibility |
|---|---|
| `catalog.py` | Reads `catalog.json`: modules, tiers, prefixes, declared shapes, import closure (cycles are an error), which module owns an IRI, loading a closure into one graph. |
| `turtle.py` | Deterministic Turtle writer: sorted, declares only the prefixes used, so generated files diff cleanly. |
| `sources.py` | Snapshots the inputs and verifies them against the lock. |
| `generate.py` | Builds the generated modules, the bridges, the Protégé catalog and the alignment report. Refuses to run if a pack's namespace differs from `catalog.json`. |
| `convert.py` | Converts game-factory/ontology@1 JSON to tier 4 Turtle. Checks the file against game-factory's schema and rules first, returns errors and never raises, invents nothing, and counts what it leaves out. See [convert-game](#convert-game). |
| `sarif.py` | Converts SARIF 2.1.0 scan results to tier 4 Turtle under `code-weakness`. Checks the file first, invents nothing, and counts what it leaves out. |
| `controls.py` | Converts a JSON index of NIST SP 800-53 controls to tier 4 Turtle under `control-assurance`, and reduces an index to NIST's facts. Checks the input first and counts what it leaves out. |
| `reading.py` | Converts corpus and taxonomy files of a reading collection to tier 4 Turtle under `scholarly`. Checks the files first, invents nothing, copies no abstract or note, and counts what it leaves out. |
| `capabilities.py` | Converts gateway service descriptors and a policy to tier 4 Turtle under `agent-capability`, and reduces a descriptor to the mapped fields. Checks the input first, invents nothing, and counts what it leaves out. |
| `routing.py` | Converts the conformance vectors of a message bridge, with a file written by hand, to tier 4 Turtle under `message-routing`, and reduces a vector file to the kept fields. Checks the input first and counts what it leaves out. |
| `logic.py` | Writes a module's declarations in OntoLogic from its Turtle and shapes files, and finds names in `.logic` files that nothing declares. The output for `control-assurance`, `agent-capability` and `message-routing` is in `logic/<module>/`, beside the hand-written rules, the conflict and near-miss files and `results.txt`. See [control assurance](control-assurance.md#logic-companion), [agent capability](agent-capability.md#logic-companion) and [message routing](message-routing.md#logic-companion). |
| `checks.py` | The structural checks and SHACL validation. |
| `bar.py` | The checks of [the bar for a domain](bar.md), for the modules marked in `catalog.json`. `bar_rules.py` holds those of rules and examples, `bar_data.py` the patterns for addresses and credentials, `bar_base.py` what they share. |
| `reason.py` | Merges the catalog to RDF/XML and runs HermiT through owlready2. |
| `cli.py` | The `ocat` command. |

## convert-game

A file must hold what the source's schema asks for:

- `version` (the number 1), `extends` (`game-factory/ontology@1`), `game` (a name that is not empty)
  and `entities` (a list). No other property.
- Each entity has `id`, `kind` and `name`, and may have `summary`, `tags` and `relations`. No other
  property.
- Kinds, relations and relation targets must pass the rules of `kinds.json`. A library asset is
  `asset:` followed by at least one character that is not a line break.
- Every key and value must be text that can be written as UTF-8.

Unknown properties are rejected. Duplicate JSON keys are rejected too. This is stricter than the
source on purpose: the source keeps the last value, which hides data. A file written for the older
converter may need `"version": 1`. A file whose `extends` names something else gets one message that
says it is not a game ontology.

A game name that is a lowercase slug is the game's identifier. Any other name stays the label. Its
identifier is the folded name, then `_`, then 8 hex digits of the SHA-256 of the name. A slug cannot
hold `_`, so a derived identifier is never the same as a slug name. Two different names that are not
slugs get one identifier only if both the folded text and the 8 hex digits agree.

`ocat generate` converts three game files into `examples/tier4/`: the two in the snapshot (knights and
isometric-builder) and `examples/game/lantern-ferry.ontology.json`. The last one is invented here,
because no source file uses the kinds beat, loop or task.

## Checks

| Check | Fails when |
|---|---|
| parse | a module or declared shapes file is missing or is not valid Turtle |
| header | the `owl:Ontology` IRI, `owl:imports` or `ocat:tier` disagree with `catalog.json` |
| tiers | a module uses a term from a module it does not import, or from a higher tier |
| declared | a term in a known namespace is used but declared nowhere (a mistyped CCO number) |
| documented | a catalog class or property lacks exactly one English label and definition |
| grounded | a tier 2 or 3 class does not reach `bfo:entity` |
| generated | the snapshot changed or a generated file is stale |
| shacl | an example in `examples/tier4/` violates a declared shape |
| bar | a module held to [the bar for a domain](bar.md) does not meet an item that files can show |

`ocat reason` adds what only a reasoner sees: inconsistency and unsatisfiable classes, almost always
a placement that breaks a BFO or CCO disjointness.

### Shapes

A module lists its SHACL files under `"shapes"` in `catalog.json`. `ocat check`, `validate` and
`convert-game --validate` load all of them together, and `ocat site` publishes them. Shapes target
classes of their own module, so data that uses none of those terms is unaffected.

### SHACL and inference

The shapes need the superclasses of each node's stated types (a `game:Boss` is a `game:Character`).
pyshacl's built-in RDFS inference provides this but recomputes the closure of all of CCO on every
call (about 80 s). `checks.rdfs_entail` adds the same triples directly (about 1 s): super-properties
of each statement and the superclasses of each stated type, including types the ontology states for
nodes the data mentions, such as catalog action types.

It deliberately does **not** infer types from `rdfs:domain` or `rdfs:range`. Under RDFS,
`game:canPerform`'s range would make any value an action type, and the `sh:class` check that exists
to catch a wrong value could never fail. `tests/test_shacl.py` covers this case.

## Tests

`uv run pytest` runs everything; `-m "not reasoner"` skips the HermiT tests, which need Java.
Negative tests copy the catalog to a temporary directory and break one thing (an import cycle, a
wrong pack namespace, an unknown mapping term, a descriptive/prescriptive clash) to show each check
fires.

`tests/test_assessment.py` checks that each file in `examples/fixtures/` breaks the one rule its first
line names, that every rule has such a file, and that each query in `queries/assessment/` returns the
answer in `expected.json`. `tests/test_repo_ecosystem.py` does the same for `examples/fixtures/repo/`
and `queries/repo/`, and also checks that the lists in the shapes name exactly the relations and
levels the module declares.
