# Repository ecosystems

A vocabulary for the repositories a person or team keeps: where each one lives, who owns it, which
packages it publishes, how one repository depends on, refers to or mentions another, and what the
evidence for each of those links is. It is not tied to one forge or one language.

## Competency questions

Written before the classes. The module is done when data using it can answer each one.

1. What does one repository depend on, refer to or link to, by which relation, on what evidence and
   how strong?
2. Which repositories depend on one repository, directly or through others?
3. Which packages does each repository provide, in which ecosystem, and which repositories depend on
   some package of that repository?
4. Which hosted repositories have no clone on this machine?
5. Which pairs of repositories are linked by nothing stronger than a mention?
6. How many repositories does each owner hold, and how many of them are private?

## Terms

Module `ontologies/tier3/repo/repo-ecosystem.ttl`, prefix `reco:`. It imports `software-development`
and `assessment`.

| Class | Parent | What it is |
|---|---|---|
| `reco:HostedRepository` | `sd:SoftwareRepository` | A repository a forge keeps under an owner's account. |
| `reco:LocalRepository` | `sd:SoftwareRepository` | A repository in a directory of one computer. A clone is one with `reco:cloneOf`. |
| `reco:RepositoryOwnerRole` | BFO role | What a person or organization bears as the owner of a hosted repository. |
| `reco:Package` | `sd:SoftwareModule` | Software published under a name in a package ecosystem. |
| `reco:PackageEcosystem` | Prescriptive ICE | How packages of one kind are named, published and fetched: `pypi`, `npm`, `cargo`, `goModules`. |
| `reco:RelationEvidence` | `assess:Finding` | One place in one file of a repository that names another repository. |
| `reco:EvidenceLevel` | Descriptive ICE | Exactly `mention`, `reference`, `manifest`, `declared`. |

Relations between repositories:

| Relation | Under | Holds when |
|---|---|---|
| `reco:relatesToRepository` | | A file of x names y or something y provides. The top relation. |
| `reco:dependsOnRepository` | `relatesToRepository` | Software in x cannot be built, tested, released or used as intended without software in y. |
| `reco:declaresDependencyOn` | `dependsOnRepository` | A file kept for the purpose says x depends on y. |
| `reco:dependsOnPackageOf` | `dependsOnRepository` | A package manifest of x names a package y provides. |
| `reco:dependsOnSourceOf` | `dependsOnRepository` | A package manifest of x names y by its address. |
| `reco:includesSubmodule` | `dependsOnRepository` | x records y as a submodule. |
| `reco:usesActionFrom` | `dependsOnRepository` | An automation workflow of x runs an action or workflow held in y. |
| `reco:referencesPathIn` | `relatesToRepository` | A script, configuration or agent instruction file of x names a path inside y. |
| `reco:linksTo` | `relatesToRepository` | A document of x gives the address of y. |

Other properties: `cloneOf`, `hasOwner`, `providesPackage`, `inEcosystem`, `pointsAt` (under CCO is
about), `hasEvidenceLevel`, `supportsRelation`, and the literals `forgeHost`, `repositorySlug`,
`isPrivate`, `isArchived`, `isFork`, `directoryPath`, `checkedOutBranch`, `packageName`, `filePath`,
`lineNumber`, `detailText`, `levelRank`.

## Using it

A link between two repositories is written twice, and each form answers different questions:

- the statement itself, `<x> reco:usesActionFrom <y>`, once however much evidence there is. Property
  paths work on it: `reco:dependsOnRepository+` is everything a change can reach.
- one `reco:RelationEvidence` for each place the link was read. It names the repository it was read
  in (`assess:hasSubject`), the repository it points at (`reco:pointsAt`), the relation it supports
  (`reco:supportsRelation`), its level, the file and, when known, the line and a detail such as a
  version constraint.

The level says how directly the evidence supports the relation, weakest first:

| Level | Meaning |
|---|---|
| `reco:mention` | A document, or a file that lists many repositories, names the other repository without using it. |
| `reco:reference` | A script, configuration file or agent instruction file names a path inside it. |
| `reco:manifest` | A file that tools read to fetch or build dependencies names it or a package it provides. |
| `reco:declared` | A person wrote, in a file kept for the purpose, that the dependency exists. |

The level belongs to the evidence, not the relation: a path reference read in an inventory file is
still a `reco:referencesPathIn`, at the level `reco:mention`. `reco:levelRank` orders the levels for
queries.

Reused rather than redefined:

| Need | Term |
|---|---|
| The repository a piece of evidence was read in | `assess:hasSubject` |
| A person or an organization as owner | CCO Person (`cco:ont00001262`), Organization (`cco:ont00001180`) |
| The run that produced the evidence | type it `assess:Assessment` and `sd:SoftwareExecution`, with CCO `has output` |
| A dependency between the software itself | `sd:dependsOnSoftware` |
| Setting a piece of evidence aside | `assess:Suppression` |

## Rules

`shapes/repo.shacl.ttl` names each rule. `examples/fixtures/repo/` holds one broken file per rule,
and its first line says which rule it breaks.

| Shape | Rule |
|---|---|
| `HostedForgeHost` | a hosted repository has exactly one forge host name |
| `HostedSlug` | a hosted repository has exactly one slug, `owner/name` |
| `HostedOwner` | at most one owner, a person or an organization |
| `HostedFlags` | private, archived and fork are each true or false |
| `LocalPath` | a local repository has exactly one directory path |
| `LocalCloneOf` | a local repository is a clone of at most one repository |
| `PackageName` | a package has exactly one name |
| `PackageEcosystem` | a package is in exactly one ecosystem |
| `EvidenceSubject` | evidence is read in one repository (that it has a subject at all is `assess`'s rule) |
| `EvidenceTarget` | evidence points at exactly one repository |
| `EvidenceRelation` | evidence supports exactly one of the seven specific relations |
| `EvidenceLevel` | evidence has exactly one of the four levels |
| `EvidenceFile` | evidence names one file, by a path from the top of its repository |
| `EvidenceLine` | at most one line number, counted from 1 |
| `EvidenceBacksRelation` | the relation the evidence supports is stated between its subject and its target |
| `NoSelfRelation` | a repository does not depend on, refer to or link to itself |

The queries in `queries/repo/` answer the competency questions over `examples/tier4/repo-fleet.ttl`,
an invented fleet of seven repositories; `expected.json` holds the answers.

## Names for the things described

The module does not fix how data names its individuals. The example uses the forge address for a
hosted repository and its owner (`https://github.com/acme/widgets`), which lets data from different
tools meet on the same name, and `urn:` names for what has no address: clones, packages, evidence.

## Not covered

No revisions, branches other than the one checked out, releases, issues or pull requests: `sd:` has
terms for most of these and data can use them beside this module. No licence, language or activity
dates for a repository. No version of a package and no registry it is published to. Evidence
names the repository it points at, not which of that repository's packages was meant.
