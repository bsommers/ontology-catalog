# Handoff

Read `docs/CHECKPOINT.md` first and verify its claims (`uv run ocat check`, `uv run pytest -q`).

## Where things are

- Registry: `catalog.json`. Hand-written modules: `ontologies/meta.ttl`, `ontologies/tier2/`,
  `ontologies/tier3/game/game-{core,asset,production}.ttl`. Alignment table:
  `mappings/game-factory-lines.json`. Shapes: `shapes/`, declared per module in `catalog.json`.
- Assessment: `ontologies/tier2/assessment.ttl`, `examples/fixtures/`, `queries/assessment/`,
  `docs/assessment.md`.
- Repository ecosystems: `ontologies/tier3/repo/repo-ecosystem.ttl`, `shapes/repo.shacl.ttl`,
  `examples/tier4/repo-fleet.ttl`, `examples/fixtures/repo/`, `queries/repo/`,
  `docs/repo-ecosystem.md`. The example is the output of an inventory tool for an invented
  fleet; if that tool's output changes, replace the example and rerun the queries.
- Digital and music production: `ontologies/tier2/digital-production.ttl`,
  `ontologies/tier3/music/music-production.ttl`, `examples/tier4/album-forge.ttl`,
  `docs/digital-production.md`, `docs/music-production.md` (held to the bar).
- Generated (never edit): `game-action.ttl`, `game-factory-lines.ttl`, `ontologies/bridges/`,
  `examples/tier4/knights.ttl`, `catalog-v001.xml`, `docs/reports/game-factory-alignment.md`.
- Docs: `README.md`, `docs/modeling-decisions.md`, `docs/architecture.md`, `vendor/README.md`.

## Common tasks

- New game-factory inputs: `uv run ocat import-game-factory --source ~/src/fun && uv run ocat generate`.
  If a pack adds terms, `ocat generate` lists them under "Unmapped source terms" in the report; add
  rows to `mappings/game-factory-lines.json`. If a pack changes namespace, generation stops until
  `catalog.json` matches.
- Convert a game: `uv run ocat convert-game path/to/x.ontology.json --out examples/tier4/x.ttl --validate`.

## Possible next work

- More tier 3 modules (game economy, narrative, multiplayer) or tier 4 data for real games.
- Align the `sd:` and `gprod:` terms listed in `docs/assessment.md` with `assess:`.
- Repository ecosystems: terms for a repository's description, language and activity dates, and a
  link from a clone to its head `sd:Revision`, when data needs them.
- A PROV-O or DCAT bridge for `ia`/`sd`, if outside tools need it.
- Upstream fixes in game-factory-lines (fm context prefix, CCO label mappings).
