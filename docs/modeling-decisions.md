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
- The six verdict values are individuals of a closed, pairwise different set. A missing check is
  stated (`notAssessed`, with a reason), so it cannot be mistaken for a pass.
- Evidence is a relation, not a class: any information can serve.
- A suppression is prescriptive: it directs how a finding is treated and leaves the finding in place.
- A severity rating is a CCO Measurement: it places a finding on a scale, as CCO's own priority
  measurement and priority scale do. It is not an Ordinal Measurement, because some scales are a
  range of numbers. It is reified, not a value on the finding, because one finding has a value on
  each scale and a mapped value must point at the one it came from. A scale is a CCO Reference
  System. `assess:onScale` is not under CCO's `uses reference system`, whose domain is Information
  Bearing Entity.
- No property is called confidence. The source tools use the word for the proof behind a finding,
  for a probability and for how a severity was worked out, and merging them would lose all three.
- The start and end of an assessment are dateTime values on the process, as a suppression's expiry
  already is. BFO would have the process occupy a temporal region, and CCO would name that region
  with a date identifier; that is three nodes for each time and nothing here needs them. The time is
  on the assessment and not on each result, because a result is as old as the assessment that output
  it.
- "Partly met" and "not applicable" are verdict values, not new classes or flags. A verdict states
  one outcome, and these are outcomes. "Not applicable" is a judgement and needs a reason; "not
  assessed" means nobody looked.

See [assessment.md](assessment.md).

## Tier 2: digital production

- **Factories are general; games were the first domain.** `gprod:` was written when every factory made
  games. A second domain, music, showed which of its classes say nothing about games, and only those
  moved up. Ports, reports and register records wait for a second domain with data.
- **A forge is a factory, not a synonym.** Each run of a forge takes one source and yields one
  finished product. A factory may have several forges as parts.
- **An archetype is an individual, not a class of persona.** Personas are data that each factory
  names for itself, and a query asks which duty nobody holds. Classes would hide that question.
- **A persona specification is information and a persona role is a role.** Merging them would make a
  prompt file something a person bears.
- **A take is not a version of a master.** It is a kept output of a generator. Which take was used is
  stated by the master.
- **Listening is reported, not measured.** A listening report describes what one listener said. It is
  not a quality of the sound and not a CCO Measurement, so reports can disagree.

See [digital-production.md](digital-production.md).

## Tier 3: code weakness

- A weakness is a feature of source code, and code is information, so a weakness is not a BFO
  disposition of a material thing. The module has no class for the weakness itself: a
  `cw:WeaknessFinding` states that a region of code has one, and a `cw:WeaknessType` is the published
  entry that describes the kind. This rules out saying that a file "bears" a weakness.
- Weakness types are individuals, not classes. They come from a published list of about a thousand
  entries that changes with each release, and data refers to them by identifier.
- A rule and a weakness type are separate, because the source tools use the rule identifier for
  three different things: the weakness identifier, an attack technique identifier and a name of the
  tool's own.
- The subject of a finding is a `cw:CodeRegion`, not a file with a line number on the finding, because
  a finding and each step of its code flow point at places in the same way, and a flow can cross
  files.
- A ground truth label is not an `assess:Finding`. If it were, every label would be listed as an open
  finding, and a label saying "this sample is safe" would be a finding of nothing.
- A declared capability is reified, because it holds for a detector, a set of weakness types and
  often one language together.
- A fingerprint is a CCO Code Identifier, like `ia:ContentHash`. Several findings can share one; that
  is its purpose.

See [code-weakness.md](code-weakness.md).

## Tier 3: control assurance

- **A control is a criterion, one individual each.** Verdicts, evidence and sets then work unchanged.
  It is not also typed a CCO Process Regulation: many controls regulate no process.
- **A claim, a verdict and a remediation item are three records.** A claim is what an owner says, a
  verdict is what an assessment found, and a remediation item is what someone intends to do. None
  changes another, and a remediation item is not a suppression.
- **Which controls need a person is data.** A `ca:HumanAssessmentRequirement` names them, so each
  organization names its own.
- **A criterion set is a set whose parts are criteria.** A family and a baseline are criterion sets,
  because their parts are controls. An overlay's parts are tailoring rules and a catalog's direct
  parts are families, so both are plain prescriptive information. A query for what applies reads
  baselines and overlays.
- **A review states its decision.** `accept` and `reject` are a closed set. Only an accepting review
  counts toward an accepted mapping.
- **Queries for forbidden data list every case.** Questions 3 and 5 ask for data the rules refuse, so
  their queries list each case with a verdict on it and can run before or without validation.

## Tier 3: scholarly

See [scholarly.md](scholarly.md).

- **A work is not an information asset.** `ia:InformationAsset` is content that an agent manages and
  stores as files. A cited book on a reading list is neither. So `sch:Work` sits directly under CCO's
  information content entity. A work whose files are held can also be typed `ia:InformationAsset`,
  which gives it files, a licence and a version. No tier 2 file changed.
- **A reading list is not a manifest of assets**, for the same reason. It is a descriptive ICE with its
  own `sch:listsWork`, under the CCO property that `ia:listsAsset` sits under.
- **A work identifier sits beside `ia:AssetIdentifier`**, under CCO's non-name identifier.
- **A link between works is an individual**, not a triple, because it carries a relation and a basis.
  A link without a reference list behind it cannot say "cites".
- **A credit is a record, not a person.** A name on a work does not say who it is.
- **Closed values are individuals** (link relation, link basis, reading status). Priority and
  assignment method are strings, as priority and method are in control assurance.
- **A publication date has no range**, because HermiT handles no date type that can say "a year".
- **Citing a source is not being about it.** A statement that cites a work is about its own subject,
  not about the work. So `sch:citesSource` has no parent property. CCO has no property for citing.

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

- **A prop can be a hazard.** The two are not disjoint: the gm pack's unstable platform is a walkable
  surface (a prop) that is also a hazard. Each stays disjoint from the other entity kinds.

## Story beats, loops and planned work

- A story beat and a gameplay loop are `game:GameElement`s: authored parts of a design. They are not
  game entities, because the game world does not contain them.
- So a beat or a loop is placed with `game:setIn`, not `game:locatedIn`, which places game entities.
- A task is a `gprod:DesignTask`, a kind of `sd:WorkItem` (a Plan). It is not a game element: it is
  not listed with `game:hasElement`, and its files are file paths, as an asset's are.
- `game:setIn` places a beat or a loop, so its domain is the union `game:SituatedElement`. The catalog
  writes an end of several classes as a named class that is equivalent to a union.
- `gprod:requiresForDelivery` runs from a beat, character, place, loop or task to an asset or a task,
  as the source's `kinds.json` allows. Its ends are the unions `gprod:DeliveryDependent` and
  `gprod:DeliveryPrerequisite`. The shapes check both ends of each of these relations.
- The source says a task belongs to a production station. Only the design plan holds that link, so
  none is recorded.
- The bridge makes `gm:Entrance`, `gm:Exit` and `gm:WalkableSurface` props. It follows the parents the
  source gives and does not sort the source's terms again. An entrance or a floor is a thing in a
  place, not the place.
- `gprod:requiresForDelivery` is a need of production. It is not `gasset:usesAsset`, which is what the
  running game loads.
- `game:nextBeat` and `game:leadsTo` are not transitive and may form loops.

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

A pack term gets an axiom only where the catalog has a class or property for it. The rest are listed
under `notModelled` in the mapping table, each with its reason, and in the alignment report. These are
the level layout and backdrop terms, playability checks, build targets and launch profiles, and
generation origin, among others. They stay in the vocabulary module under their own IRIs.

Two definitions in `gprod` follow the vocabulary and differ from the running `game-factory-gateway`.
`gprod:Approval` and `gprod:GatewayJob` each carry a scope note that says how.

Main revisions, all in the [alignment report](reports/game-factory-alignment.md):

| Source | Declared | Catalog | Why |
|---|---|---|---|
| `flx:Factory` | independent continuant | plan (`dprod:Factory`) | Everything it has is a plan its runs follow. |
| `flx:Line` | object aggregate | plan | Aggregate members must be material objects. |
| `flx:Station` | function | prescriptive ICE | A function needs a material bearer. |
| `flx:Port` | dependent continuant of its station | interface specification | Information cannot bear a dependent continuant. |
| `flx:ExecutionState` | quality of an execution | descriptive ICE | Processes do not bear qualities. |
| `flx:Machine` | independent continuant | `gprod:Machinery` | Machines are software, repositories and products. |

## Tier 3: repository ecosystems

See [repo-ecosystem.md](repo-ecosystem.md).

- **A clone is a repository, not a copy of one.** `reco:LocalRepository` covers a clone and a
  repository that exists only on disk; `reco:cloneOf` tells them apart. A class for "a copy of a
  repository" is ruled out: a clone has its own branches and may hold revisions the other lacks, so
  it is not the same information in a second place.
- **Relations hold between repositories.** Strictly it is the software that depends, and
  `sd:dependsOnSoftware` says so. What a manifest names is a repository or a package, so
  `reco:dependsOnRepository` is a shortcut, with a scope note, and data does not have to invent a
  software individual for every repository.
- **A reference or a link is not a dependency.** `reco:referencesPathIn` and `reco:linksTo` sit
  under `reco:relatesToRepository` only. A query over `reco:dependsOnRepository+` therefore follows
  what tools and people have stated, and never a link in a document.
- **A relation stays a plain statement; its evidence is a finding.** Each link is one triple plus
  one `reco:RelationEvidence` (an `assess:Finding`) per place it was read, and a rule requires the
  triple to be there. A class of relation individuals between the two repositories is ruled out: it
  would take property paths away from the most common question, what a change reaches.
- **`reco:supportsRelation` is an annotation property.** Its value is one of the seven relations.
  As an object property it would make each relation an individual as well as a property.
- **The level of evidence is a described value**, one of four ranked individuals, like a verdict
  value. It is not a quality of the relation and not a measurement, so the same relation can have
  strong and weak evidence side by side, and a file that lists many repositories can lower the level
  of what it says without changing what it says.
- **An owner is a person or an organization**, and `reco:hasOwner` is a shortcut for bearing a
  `reco:RepositoryOwnerRole`. Its range is BFO material entity because this CCO version has no class
  that holds both; the shape narrows it to the two.
- **Names and paths are literals.** `reco:repositorySlug`, `reco:directoryPath` and `reco:filePath`
  are text on the thing they belong to, not `ia:FilePath` individuals. An identifier individual for
  each would triple the size of fleet data and answer none of the competency questions; the scope
  note on `reco:directoryPath` gives the long form.

## Tier 3: agent capability

See [agent-capability.md](agent-capability.md).

- **A capability is a specification.** It is under `sd:InterfaceSpecification`. A BFO disposition
  is ruled out: it inheres in an independent continuant, and software is information. A CCO Agent
  Capability is ruled out: software is not an agent. A descriptive claim about the software is ruled
  out for what a descriptor says, because a gateway obeys these values and some describe operations
  that do not exist yet. It is not `sd:InvocableOperation` either, which is the software itself.
  A capability may be wrong about what the software does. Claims graded by evidence would be a later,
  descriptive class about a capability.
- **Risk class, mode, approval need and cost model are value individuals**, like verdict values.
  Risk is not a severity scale: no order among the four is stated.
- **A policy is directive information**, a CCO Process Regulation. Its list rules are properties. A
  surface limit is a class because it pairs one surface with a set of risks, and a project policy is
  a class because it has a rule of its own.
- **A policy decision is an `assess:Assessment`**, with one `assess:Verdict` per check and the check
  as its criterion. The subject is a call request and not an `sd:OperationInvocation`, because a
  refused call never runs. A request directs what to run, so it is prescriptive.
- **An approval grant is an Action Permission with no agent.** It is a name pattern from a command
  line or an environment variable. `gprod:Approval`, which a person grants for one job, is left as
  it is and not mapped.
- **A policy is the effective policy**, after the gateway has merged a file with its defaults, so it
  states every field a project policy is compared on. Project rules compare a project policy with the
  policy it names, and no rule inherits a value from it.
- **A verdict belongs to one decision.** `cap:refusedBy` is a sub-property of CCO `has output`, so
  naming another decision's verdict would otherwise make it this decision's own.
- **Near duplicates in the game modules** are left as they are. This module does not import them.

| Game module or vocabulary term | Term here | How they differ |
|---|---|---|
| `gprod:ProductionPolicy` | `cap:Policy` | Both are Process Regulations. The first limits station executions. The second states which calls a gateway may make, by mode, risk, surface, name and budget. |
| `gprod:GatewayService` | `cap:Service` | Both are software. The first is a factory subsystem that station calls are routed to. The second is any software under one identifier that offers capabilities. |
| `gprod:FactoryCapability` | `cap:Capability` | The first is the invocable operation itself, which is software. The second is the specification of an operation: what a call of it is declared to risk, need and cost. |
| `gw:Service` | `cap:Service` | The pack's word for a factory subsystem behind the gateway. The bridge makes it equivalent to `gprod:GatewayService`, and its own placement is under a machine. |
| `gw:Policy` | `cap:Policy` | The pack's word for a risk, cost, budget and approval policy, with no structure. The bridge makes it equivalent to `gprod:ProductionPolicy`. |

No mapping is asserted for these pairs until one data set uses both.
- **A cost cap is a number**, on a request or a policy. Nothing is said about a cap but its value.
- **A logic conflict is between a policy and a need.** A policy alone rarely contradicts itself,
  because a deny wins. The [logic companion](agent-capability.md#logic-companion) therefore states
  what somebody needs from a policy, as a kind of request that must be allowed.
- **Numbers and name patterns stay in SHACL.** The logic files use four helpers of their own, which
  are not terms of the ontology. `cap:budgetIsZero`, `cap:costsAboveZero` and `cap:covers` stand for
  what the rules compute from numbers and name patterns. `cap:callRisk` stands for the risk in a
  mode. Written out from the four risk properties, that risk left CVC5 without an answer.

## Tier 3: message routing

See [message-routing.md](message-routing.md).

- **A route and a routing configuration are CCO Process Regulations.** A route states no objective,
  so it is not a plan.
- **A topic filter is an individual**, because routes and deny rules both point at filters. A topic
  name is text on its message.
- **A broker connection is not `sd:Software`.** The data holds a name, not a program.
- **A message is a CCO Message.** The module's class is a subclass of it, for a message sent under a
  topic name.
- **The ingress rules are `assess:Criterion`, their chain an `assess:CriterionSet`, and a screening an
  `assess:Assessment`.** Nothing was added to tier 2.
- **The action is on the screening, not in a verdict.** `assess:VerdictValue` has no allow, drop or
  reject, so they are a closed set of their own. An allowed message has no verdict: the code states
  no rule for it, and a verdict needs a criterion. No `met` verdict is invented for each rule.
- **A rule that failed gives an `inconclusive` verdict**, and the action then comes from the firewall's
  setting for errors, not from the rule.
- **Near terms** in `agent-capability` and `game-production` are not mapped. See the table on the
  module page.

