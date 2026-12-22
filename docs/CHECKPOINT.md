# Checkpoint (2026-12-20)

## Request

Non: "use the stuff over in ~/src/fun for the game-factory and related things ... build out a set of
game domain ontologies ... at tier 3 in the BFO stack. They should also integrate with Common Core
Ontologies at tier 2, like information assets and software development domain. Bridge ontologies so
that we can have integrated semantics."

## State

- Not a git repository. Nothing committed; the user has not asked for commits.
- All files are new: `catalog.json`, `pyproject.toml`, `src/ontology_catalog/`, `ontologies/`,
  `shapes/`, `mappings/`, `sources/game-factory/`, `vendor/`, `examples/`, `tests/`, `docs/`, `README.md`.
- Last verified on the Linux build host: `uv run pytest` 44 passed (including HermiT),
  `ocat generate --check` clean, `ocat check` no findings. Locally `ocat check` takes about 2 s.
- No background processes.

## Decisions

- Tier 2 = CCO 2.x (vendored, commit 5bbcfed7) + catalog `ia` and `sd` modules; no IAO/SWO.
- In-game things are prescriptive ICEs (`game:GameElement`); play sessions, executions and records
  are the real-world side.
- Factory, line and station are plans. Execution state is information, not a quality.
- Game-factory packs keep their own namespaces; their BFO parents are annotations; the bridge
  asserts the alignment (agrees 25, revised 33, unaligned 4).
- fm v1.2.0 lives at `https://bsommers.github.io/game-factory-foreman/vocab/fm#`; game-factory-lines'
  `schemas/flx.context.jsonld` still maps fm to the lines namespace. The catalog follows the pack and
  the alignment report lists the drift.
- SHACL uses `checks.rdfs_entail` (no domain/range typing) instead of pyshacl's RDFS inference.

## Dead ends

- pyshacl `inference="rdfs"` over CCO: 80 s per validation, and range inference hid wrong
  `game:canPerform` values.
- pyshacl does not mix `ont_graph` into the data when `inference="none"`; `rdfs_entail` copies the
  ontology's statements about the data's nodes instead.

## Open items (for the user)

- Fix fm prefix in game-factory-lines `schemas/flx.context.jsonld` (upstream repo).
- Upstream packs map to CCO by label (`cco:PlannedAct`); `cco:Artifact` and `cco:ObjectAggregate`
  do not resolve in CCO 2.x.
- Decide whether to commit / init git and publish under `https://bsommers.github.io/ontology-catalog/`.

## Next command

`uv run ocat check && uv run pytest -q`
