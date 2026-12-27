# Vendored upper and middle ontologies

| Module | File | Version | Source | Licence |
|---|---|---|---|---|
| BFO 2020 | `bfo/bfo-core.ttl` | 2020 (ISO/IEC 21838-2) | the copy inside the CCO repository | CC BY 4.0 |
| CCO | `cco/CommonCoreOntologiesMerged.ttl` | 2.x merged release of 2026-08-13 | [CommonCoreOntologies](https://github.com/CommonCoreOntology/CommonCoreOntologies), commit `5bbcfed7` | BSD-3-Clause (`cco/LICENSE`) |

The CCO merged file already contains BFO, so `catalog.json` marks the BFO module `load: false`: it
is kept for Protégé imports and for checking BFO term IRIs, and is not loaded twice.

CCO 2.x uses opaque IRIs (`cco:ont00000958` is Information Content Entity). Modules use the IRI,
and each definition names its CCO parent by label ("An Information Content Entity that ..."). To update: replace both files, run `uv run ocat check` (the
`declared` check catches any IRI that no longer exists), then `uv run ocat reason`, and update this
table.

# Vendored facts

| File | What it is | Source | Licence |
|---|---|---|---|
| `nist/sp800-53-r5-index.json` | identifiers, titles, family codes and names, enhancements and withdrawn identifiers of the NIST SP 800-53 Rev. 5 controls, version 5.2.0 | [usnistgov/oscal-content](https://github.com/usnistgov/oscal-content), tag `v1.6.0` | public domain in the United States as a work of the US government, and CC0 1.0 worldwide, as the source repository's [LICENSE.md](https://github.com/usnistgov/oscal-content/blob/v1.6.0/LICENSE.md) states at that tag |

The file it was made from:

- Name: `NIST_SP-800-53_rev5_catalog.json`
- URL: <https://raw.githubusercontent.com/usnistgov/oscal-content/v1.6.0/nist.gov/SP800-53/rev5/json/NIST_SP-800-53_rev5_catalog.json>
- SHA-256: `64ca6b4161de51ab6af098a7d101d326f14c95e1abf721396cd8a049e8115eeb`
- Version it states: 5.2.0

It is not committed. To rebuild the index, download it and run this from the repository root:

```
uv run ocat convert-controls NIST_SP-800-53_rev5_catalog.json --reduce \
  --source-url https://raw.githubusercontent.com/usnistgov/oscal-content/v1.6.0/nist.gov/SP800-53/rev5/json/NIST_SP-800-53_rev5_catalog.json \
  --out vendor/nist/sp800-53-r5-index.json
```

Descriptive text and every other field were left out. So were the titles of the 182 withdrawn
controls, and the links that say where they went: 166 `incorporated-into` and 34 `moved-to`. The
module has no property for those links.

| File | What it is | Source | Licence |
|---|---|---|---|
| `game-factory-gateway/*.service.json` | the four service descriptors, reduced to identifiers, versions, names, risks, modes, approval needs, cost models and amounts, estimators, logical names, concept tags and availability | `game-factory-gateway`, short commit `5499c52` | Apache-2.0 (`game-factory-gateway/LICENSE`) |
| `game-factory-gateway/default-policy.json` | the default policy, written by hand from `DEFAULT_POLICY` in `src/policy.mjs`, without the fields that are not mapped | the same | Apache-2.0 (`game-factory-gateway/LICENSE`) |

The files were changed: descriptions, summaries, commands, arguments, endpoints, environment names,
input schemas, paths and every other field were left out. Each descriptor is written from the
source's file of the same name, from the repository root:

```
uv run ocat convert-capabilities SOURCE/services/game-pipeline.service.json --reduce \
  --out vendor/game-factory-gateway/game-pipeline.service.json
```

The command prints what it leaves out. The data file is then written by the command in
[agent capability](../docs/agent-capability.md#importing-gateway-descriptors).
