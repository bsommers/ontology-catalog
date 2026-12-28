# ontology-catalog

Tiered OWL ontologies built on Basic Formal Ontology (BFO 2020) and the Common Core Ontologies (CCO 2.x).
The first domain is games: the game designs, assets and production factories of the game-factory
projects. Bridge modules align game-factory's own vocabularies with the catalog, so that data from
both shares one set of meanings. The second domain is repository ecosystems: repositories, their
owners and packages, and the evidence for how they depend on one another. A third is
code weakness: what detectors report about weaknesses in source code, and how a detector does on
samples whose answer is known. A fourth is scholarly reading: works, reading lists, the links between
works and what each statement cites. A fifth is music production: album forges, their personas, and what
listeners report. It shares a general module for digital factories with games. A sixth is agent capability:
what a service offers to a caller, what each call is declared to risk, need and cost, and which calls a
policy lets through. A seventh is message routing: the brokers and routes of a message bridge, the
rules that screen a message and what happens to one that no route matches.

## The stack

| Tier | What | Modules |
|---|---|---|
| 1 upper | BFO 2020 | `vendor/bfo` |
| 2 middle | CCO 2.x and the catalog's cross-domain extensions | `vendor/cco`, `information-asset` (`ia:`), `software-development` (`sd:`), `assessment` (`assess:`), `digital-production` (`dprod:`) |
| 3 domain | games | `game-action` (`gact:`), `game-core` (`game:`), `game-asset` (`gasset:`), `game-production` (`gprod:`), `game-factory-lines` (the source packs) |
| 3 domain | music | `music-production` (`mprod:`) |
| 3 domain | repository ecosystems | `repo-ecosystem` (`reco:`) |
| 3 domain | code weakness | `code-weakness` (`cw:`) |
| 3 domain | control assurance | `control-assurance` (`ca:`) |
| 3 domain | scholarly | `scholarly` (`sch:`) |
| 3 domain | agent capability | `agent-capability` (`cap:`) |
| 3 domain | message routing | `message-routing` (`mroute:`) |
| 4 instance | individual games, runs, fleets of repositories and scans | `examples/tier4/`, `data/tier4/` |
| bridge | alignments | `bridge-game-factory-lines`, `bridge-action-catalog` |

A module may only use terms from modules it imports, and never from a higher tier. `ocat check`
enforces this. `catalog.json` is the registry of modules, files, prefixes and imports.

```mermaid
graph BT
  bfo[BFO 2020] --> cco[CCO 2.x]
  cco --> ia[information-asset]
  ia --> sd[software-development]
  ia --> assess[assessment]
  sd --> dprod[digital-production]
  dprod --> mprod[music-production]
  sd --> gact[game-action]
  gact --> game[game-core]
  game --> gasset[game-asset]
  gasset --> gprod[game-production]
  dprod --> gprod
  sd --> reco[repo-ecosystem]
  assess --> reco
  sd --> cw[code-weakness]
  assess --> cw
  sd --> ca[control-assurance]
  assess --> ca
  ia --> sch[scholarly]
  sd --> cap[agent-capability]
  assess --> cap
  assess --> mroute[message-routing]
  cco --> lines[game-factory-lines packs]
  gprod --> b1[bridge: game-factory-lines]
  lines --> b1
  game --> b2[bridge: action catalog]
  lines --> b2
```

## Quick start

Needs Python 3.12+ and [uv](https://docs.astral.sh/uv/). The reasoner also needs Java.

```bash
uv sync                      # rdflib, pyshacl; add --all-extras for the HermiT reasoner
uv run ocat modules          # list modules by tier
uv run ocat check            # structure, tiers, documentation, grounding, freshness, SHACL (about 28 s)
                             # shapes come from the modules that declare them in catalog.json
uv run ocat reason           # HermiT: consistency and unsatisfiable classes
uv run pytest                # 2182 tests; -m "not reasoner" skips the Java ones
```

Open `ontologies/tier3/game/game-production.ttl` in Protégé. `catalog-v001.xml` resolves all imports
to local files.

## Commands

| Command | Does |
|---|---|
| `ocat import-game-factory --source DIR` | Snapshots the inputs from the `game-factory` and `game-factory-lines` checkouts under `DIR` into `sources/game-factory/` and records the commit and SHA-256 of each in `sources.lock.json`. |
| `ocat generate [--check]` | Rebuilds the generated modules, both bridges, the Protégé catalog, the three game examples and `docs/reports/game-factory-alignment.md`. With `--check`, lists stale files and exits 1. |
| `ocat check [--json]` | Runs every structural check and validates `examples/tier4/` against every declared SHACL file. |
| `ocat bar [--deep] [MODULE]` | Prints how each tier 3 module stands against [the bar for a domain](docs/bar.md). Exits 1 if a module held to it fails an item, or if a module or shapes file does not parse. `--deep` also validates every broken example, which is slow. |
| `ocat reason [--no-examples]` | Runs HermiT over the merged catalog. |
| `ocat convert-game FILE [--base IRI] [--out F] [--validate]` | Converts a game's `*.ontology.json` (game-factory/ontology@1) to tier 4 Turtle. The file must hold `version` 1, `extends`, `game` and `entities`, and must pass game-factory's schema and rules. Unknown properties are rejected. Duplicate JSON keys are rejected. A file written for the older converter may need `"version": 1`. See [convert-game](docs/architecture.md#convert-game). |
| `ocat convert-sarif FILE [--base IRI] [--scan NAME] [--strip-prefix P] [--baseline IRI] [--out F] [--validate]` | Converts scan results in SARIF 2.1.0 to tier 4 Turtle under `code-weakness`. |
| `ocat convert-controls FILE [--base IRI] [--out F] [--validate \| --reduce]` | Converts a JSON index of NIST SP 800-53 controls to tier 4 Turtle under `control-assurance`. `--reduce` writes the index from NIST's OSCAL catalog. |
| `ocat convert-reading FILE... --base IRI [--taxonomy FILE] [--out F] [--validate]` | Converts corpus files of a reading collection to tier 4 Turtle under `scholarly`. |
| `ocat convert-capabilities FILE... [--policy FILE] [--base IRI] [--attribution TEXT] [--out F] [--validate \| --reduce]` | Converts gateway service descriptors and a policy to tier 4 Turtle under `agent-capability`. `--reduce` writes one descriptor with only the mapped fields. |
| `ocat convert-routing FILE... [--base IRI] [--attribution TEXT] [--out F] [--validate \| --reduce]` | Converts the conformance vectors of a message bridge, with a file written by hand, to tier 4 Turtle under `message-routing`. `--reduce` writes one vector file with only the kept fields. |
| `ocat logic MODULE [--out F] [--check]` | Writes a module's declarations for its OntoLogic logic companion. With `--check`, exits 1 if the file is stale or a `.logic` file of the module uses an undeclared name, or is malformed. A `.logic` file with only comments is malformed. Three modules have a companion: [control assurance](docs/control-assurance.md#logic-companion), [agent capability](docs/agent-capability.md#logic-companion) and [message routing](docs/message-routing.md#logic-companion). |
| `ocat validate FILES` | Checks Turtle instance files against every declared SHACL file. |
| `ocat site [--out DIR]` | Builds the static site that serves each module at its IRI (`<iri>.html` with one anchor per term, and `<iri>.ttl`). |

Pushing to `main` runs `.github/workflows/pages.yml`, which runs `ocat check` and publishes the site
to [bsommers.github.io/ontology-catalog](https://bsommers.github.io/ontology-catalog/), so the
module and term IRIs resolve.

Exit codes: 0 means passed, 1 means findings, and 2 means the command could not run (a missing input,
or no Java).

## What is generated and what is hand-written

Hand-written: `ontologies/meta.ttl`, `ontologies/tier2/*`, `game-core`, `game-asset`,
`game-production`, `repo-ecosystem`, `code-weakness`, `control-assurance`, `scholarly`, `music-production`,
`agent-capability`, `message-routing`, `shapes/`,
`examples/tier4/` other than `knights.ttl`, `isometric-builder.ttl`, `lantern-ferry.ttl` and
`alphascan-import.ttl`, `examples/game/`, `examples/sarif/`, `examples/fixtures/`,
`queries/`, and `mappings/game-factory-lines.json` (the alignment table).

Generated (do not edit them; edit the inputs and run `ocat generate`): `game-action.ttl` (from the
action catalog), `game-factory-lines.ttl` (from the vocabulary packs), both bridges,
`examples/tier4/knights.ttl`, `examples/tier4/isometric-builder.ttl`, `examples/tier4/lantern-ferry.ttl`,
`catalog-v001.xml` and the alignment report. `ocat check` fails when any
of them is stale. `examples/tier4/alphascan-import.ttl` is written by `ocat convert-sarif` from
`examples/sarif/alphascan.sarif.json`, and a test fails when it is stale.
`data/tier4/sp800-53-r5.ttl` is written by `ocat convert-controls` from
`vendor/nist/sp800-53-r5-index.json`, and a test fails when it is stale.
`data/tier4/game-factory-gateway-capabilities.ttl` is written by `ocat convert-capabilities` from
`vendor/game-factory-gateway/`, and a test fails when it is stale.
`data/tier4/postoffice-routing.ttl` is written by `ocat convert-routing` from `vendor/postoffice/`,
and a test fails when it is stale.

## Further reading

- [docs/bar.md](docs/bar.md): the bar for a domain, what `ocat check` enforces and what a person checks.
- [docs/assessment.md](docs/assessment.md): the assessment module, its rules and competency questions.
- [docs/repo-ecosystem.md](docs/repo-ecosystem.md): the repository ecosystem module, its rules and
  competency questions.
- [docs/control-assurance.md](docs/control-assurance.md): the control assurance module, its rules,
  competency questions and logic companion.
- [docs/code-weakness.md](docs/code-weakness.md): the code weakness module, its rules and competency
  questions.
- [docs/music-production.md](docs/music-production.md): albums, takes, masters and what listeners report.
- [docs/digital-production.md](docs/digital-production.md): factories and forges in general, the persona
  archetypes, and how the game modules use them.
- [docs/scholarly.md](docs/scholarly.md): the scholarly module, its rules, competency questions and
  importer.
- [docs/agent-capability.md](docs/agent-capability.md): the agent capability module, its rules,
  competency questions, importer and logic companion.
- [docs/message-routing.md](docs/message-routing.md): the message routing module, its rules,
  competency questions, importer and logic companion.
- [docs/modeling-decisions.md](docs/modeling-decisions.md): why things sit where they do in BFO and CCO.
- [docs/architecture.md](docs/architecture.md): the tooling, the generation pipeline and the checks.
- [docs/reports/game-factory-alignment.md](docs/reports/game-factory-alignment.md): every
  game-factory term, where it lands, and why.
- [vendor/README.md](vendor/README.md): pinned BFO and CCO versions.

## Licence

The catalog's own modules are Apache-2.0. BFO is CC BY 4.0 and CCO is BSD-3-Clause; the NIST control facts are public domain in the United States and CC0 1.0 worldwide; see `vendor/`. The gateway descriptors under `vendor/game-factory-gateway/` and the data made from them are from the repository `game-factory-gateway` at commit `5499c52`, Apache-2.0, with fields left out. The vectors and inputs under `vendor/postoffice/` and the data made from them are from the repository `PostOffice` at commit `a9ccd3c`, Apache-2.0, with fields left out; its records were generated by that project's own code from inputs written by hand.
