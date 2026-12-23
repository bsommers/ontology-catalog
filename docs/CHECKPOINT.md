# Checkpoint (2026-12-22)

## Request

Non: "use the stuff over in ~/src/fun for the game-factory and related things ... build out a set of
game domain ontologies ... at tier 3 in the BFO stack. They should also integrate with Common Core
Ontologies at tier 2, like information assets and software development domain. Bridge ontologies so
that we can have integrated semantics."

## State

- Git repo on `main`, pushed to https://github.com/bsommers/ontology-catalog (public).
- GitHub Pages (workflow `pages.yml`) publishes each module at its IRI; verified that
  `https://bsommers.github.io/ontology-catalog/tier3/game-core` and its `.ttl` return 200.
- Last verified on the Linux build host: `uv run pytest` 44 passed (including HermiT),
  `ocat generate --check` clean, `ocat check` no findings. Locally `ocat check` takes about 2 s.
- No background processes.

## Branch `feat/tier3-repo-ecosystem` (2026-12-23, pushed, pull request open)

- Adds the tier 3 module `repo-ecosystem` (`reco:`): `ontologies/tier3/repo/repo-ecosystem.ttl`,
  `shapes/repo.shacl.ttl`, `examples/tier4/repo-fleet.ttl`, sixteen fixtures in
  `examples/fixtures/repo/`, six queries in `queries/repo/`, `tests/test_repo_ecosystem.py`,
  `docs/repo-ecosystem.md`, and a section in `docs/modeling-decisions.md`.
- Verified locally on this branch: `ocat check` no findings, `ocat generate --check` clean,
  `ocat reason` consistent with the examples, `uv run pytest` 97 passed (including HermiT).
- The owner approved pushing the branch and opening a pull request on 2026-12-23. Merging is
  the owner's call: a merge to `main` publishes the module through the Pages workflow.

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
- Upstream issues in game-factory-lines not yet filed.

## Next command

`uv run ocat check && uv run pytest -q`
