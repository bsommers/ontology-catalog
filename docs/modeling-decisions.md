# Modelling decisions

Why the catalog places things where it does. Each decision names what it rules out, because that is
what a reviewer will want to change.

## Tier 2: what CCO lacks

CCO 2.x has information content entities but no Software class and no notion of a file, hash,
licence or repository. The catalog adds two tier 2 modules rather than pulling in IAO or SWO, so the
whole stack keeps one upper ontology and one set of disjointness axioms.

- `information-asset` (`ia:`): information assets, files, manifests, hashes, paths, licences.
  `ia:identifierText` replaces CCO's `has text value`, whose domain is Information Bearing Entity: a
  path or hash is used as content, not as a particular bearer.
- `software-development` (`sd:`): `sd:Software` is a Prescriptive Information Content Entity (it
  prescribes what a computer does). Running it is an `sd:SoftwareExecution`, a BFO process and not a
  CCO Act, because CCO Acts need an Agent and a computer is not one. Repositories, revisions, builds
  and releases are information assets; work items and pipeline definitions are CCO Plans.

## Tier 2: assessment

- `assess:Assessment` is a BFO process and not a CCO Act, for the same reason as
  `sd:SoftwareExecution`: software also assesses. A person's assessment is an
  `assess:ActOfAssessment`, which is also a CCO Act of Appraisal.
- A verdict is information about a subject (a Descriptive ICE), never a quality of it, so two
  assessments can disagree without making the data inconsistent. It is not a CCO Measurement, which
  would tie it to a measured quality.
- The four verdict values are individuals of a closed, pairwise different set. A missing check is
  stated (`notAssessed`, with a reason), so it cannot be mistaken for a pass.
- Evidence is a relation, not a class: any information can serve.
- A suppression is prescriptive: it directs how a finding is treated and leaves the finding in place.

See [assessment.md](assessment.md).

## Tier 3: two sides of a game

A game has an in-world side and a real-world side, and the catalog keeps them apart.

- **In-world**: characters, items, levels, abilities and rules are `game:GameElement`s, which are
  Prescriptive Information Content Entities. A knight in a game is not a person or a material object;
  it is part of a design that prescribes what the running game holds in memory. This is why
  `game:locatedIn` is its own (fictional) relation and not BFO's `located in`.
- **Real-world**: a play session is a CCO Act of Entertainment, a game execution is an
  `sd:SoftwareExecution`, a player bears `game:PlayerRole`, and a gameplay event record is a
  Descriptive ICE about the execution.

`game:GameEntity` and the other element kinds (ability, move, rule, mode, and so on) are pairwise
disjoint, so a reasoner catches a design that makes a character an ability.

## Actions

The game-factory action catalog (`<category>.<verb>`, with implementation status) becomes
`game-action`: each action is a SKOS concept and an instance of `gact:ActionType`, a Descriptive ICE.
They are individuals, not classes, because games refer to them as values (`game:canPerform`,
`game:abilityOfType`) and the catalog records per-action facts such as `ocat:implementationStatus`.
A game's own "action" entities become `game:Ability` instances that point to one catalog action type.

## Production: the factory is a plan

`gprod:GameFactory`, `ProductionLine` and `Station` are plans (prescriptive information), not
facilities, aggregates or functions. Every station in a game factory is a call to software or a
request to a person; what exists is the plan those calls follow. The real-world side is
`gprod:ProductionRun` and `StationExecution` (BFO processes), the artifacts they output (information
assets), and the reports and register records written about them (Descriptive ICEs).

- A station's state (queued, running, failed) is a **record about** the execution
  (`gprod:ExecutionStatusValue`), not a BFO quality: qualities inhere in independent continuants, and
  an execution is a process.
- `gprod:ProductionActor` and `gprod:Machinery` are unions, not kinds. They group what factory data
  names as an actor or machine (people, organisations, software, computers; tools, repositories,
  games, releases) without claiming those share a nature.
- `gprod:performedBy` is a sub-property of BFO `has participant`, not CCO `has agent`, because
  software is not a CCO Agent.

## Bridging the game-factory vocabularies

The game-factory-lines packs (flx, gm, gf, gp, gw, fm, aa, ab) are rendered as RDF under their own
published namespaces, unchanged. Where a pack declares a BFO parent, the catalog keeps it as an
`ocat:declaredParent` annotation rather than an axiom, so a wrong declaration cannot make the merged
ontology inconsistent. The bridge then asserts the catalog's placement and marks each class:

- `agrees`: the declared BFO parent is also an ancestor of the catalog target;
- `revised`: the catalog places it elsewhere, with the reason recorded in the bridge and the report;
- `unaligned`: only a `skos:closeMatch` (for example `gm:Action`, which the packs use for both a kind
  of act and a kind of move).

The packs name CCO terms by label (`cco:PlannedAct`). CCO 2.x uses opaque IRIs, so the bridge
resolves each name by label and the report lists any it cannot resolve.

Main revisions, all in the [alignment report](reports/game-factory-alignment.md):

| Source | Declared | Catalog | Why |
|---|---|---|---|
| `flx:Factory` | independent continuant | plan (`gprod:GameFactory`) | Everything it has is a plan its runs follow. |
| `flx:Line` | object aggregate | plan | Aggregate members must be material objects. |
| `flx:Station` | function | prescriptive ICE | A function needs a material bearer. |
| `flx:Port` | dependent continuant of its station | interface specification | Information cannot bear a dependent continuant. |
| `flx:ExecutionState` | quality of an execution | descriptive ICE | Processes do not bear qualities. |
| `flx:Machine` | independent continuant | `gprod:Machinery` | Machines are software, repositories and products. |
