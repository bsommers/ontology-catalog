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
| `nist/sp800-53-r5-index.json` | identifiers, titles, family codes, enhancements and withdrawn identifiers of the controls, release 5.1.1 | [NIST SP 800-53 Rev. 5](https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final) | public domain (a work of the US government) |

Descriptive text and every other field were left out. `ocat convert-controls FILE --reduce` writes
this form from a fuller index.
