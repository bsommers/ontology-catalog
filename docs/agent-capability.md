# Agent capability

What a service offers to an AI agent or a person calling it, what each call is declared to risk,
need and cost, and which calls a policy lets through.

## Competency questions

Written before the classes. The module is done when data using it can answer each one.

1. Which capabilities are declared able to spend money, in which modes, by what cost model, and what
   estimates the cost?
2. Under a given policy, which capabilities need approval, in which mode, and why?
3. Which check refused this request, and which other checks failed?
4. Which capabilities may the HTTP and MCP surfaces call under a policy, in which modes, and which
   are marked read-only or destructive? Approval and cost are not part of this question.
5. Which capabilities provide this logical name or concept tag?

## Scope

In: services and their capabilities; operation modes; risk classes; approval needs; cost models, cost
caps and estimators; policies with allow and deny lists, surface limits, approval rules and budgets;
project policies that only tighten; approval grants; policy decisions with the check that refused;
read-only and destructive hints; logical names and concept tags.

Waiting: authorisation scopes, skills, claims graded by evidence, and everything about runs, retries,
locks and spending records.

## Limits

- A capability states what is **declared**. It may be wrong about what the software does. A call that
  spends a provider's credits and declares no cost is missing from question 1.
- Refusal decisions exist here only as invented example data. No recorded decision of a real gateway
  is in the catalog, so question 3 has no answer on real data.

More limits are listed at the [end of the page](#what-the-module-does-not-see).

## Terms

Module `ontologies/tier3/agent/agent-capability.ttl`, prefix `cap:`. It imports
`software-development` and `assessment`.

| Class | Parent | What it is |
|---|---|---|
| `cap:Service` | `sd:Software` | Software under one identifier that offers capabilities. |
| `cap:Capability` | `sd:InterfaceSpecification` | One operation: its name and what calling it is declared to risk, need and cost. |
| `cap:RiskClass` | Descriptive ICE | Exactly `readRisk`, `writeRisk`, `execRisk`, `netRisk`. |
| `cap:Mode` | Descriptive ICE | Exactly `fakeMode`, `offlineMode`, `realMode`. |
| `cap:ApprovalNeed` | Descriptive ICE | Exactly `approvalNever`, `approvalReal`, `approvalAlways`. |
| `cap:CostModel` | Descriptive ICE | Exactly `noCost`, `fixedCost`, `estimatedCost`, `unknownCost`. |
| `cap:Surface` | Descriptive ICE | A way in: command line, HTTP, MCP, WebSocket, command palette. Not closed. |
| `cap:Policy` | CCO Process Regulation | Which calls may be made, with what approval and budget. |
| `cap:ProjectPolicy` | `cap:Policy` | A policy found in a project, which may only make another stricter. |
| `cap:SurfaceLimit` | CCO Process Regulation | The risks one surface may call. |
| `cap:ApprovalGrant` | CCO Action Permission | A name pattern that lets requests pass the approval check. It names no person. |
| `cap:CallRequest` | Prescriptive ICE | A request to run one capability. |
| `cap:PolicyDecision` | `assess:Assessment` | One request examined against the checks of a policy. |
| `cap:Check` | `assess:Criterion` | One condition a request must meet. Fifteen, ranked in the order they are made. |

Object properties: `offers`, `risk`, `riskWhenFake`, `riskWhenOffline`, `riskWhenReal`,
`supportsMode`, `billableIn`, `approvalNeed`, `costModel`, `estimatedBy`, `offeredOn`,
`defaultMode`, `allowsMode`, `allowsRisk`, `allowsOnlyService`, `deniesService`,
`deniesCapability`, `approvalForMode`, `approvalForRisk`, `hasSurfaceLimit`, `limitsSurface`,
`surfaceAllowsRisk`, `narrows`, `requests`, `inMode`, `onSurface`, `decidesRequest`,
`underPolicy`, `presentsGrant`, `refusedBy`.

Datatype properties: `serviceId`, `serviceKind`, `capabilityName`, `qualifiedName`,
`logicalName`, `conceptTag`, `proposed`, `readOnlyHint`, `destructiveHint`, `fixedUsd`, `restrictsServices`, `approvalPattern`, `grantPattern`,
`perCallUsd`, `perRunUsd`, `perFactoryUsd`, `perDayUsd`, `unknownCostRule`, `maxDepth`,
`costCapUsd`, `estimatedUsd`, `allowed`, `refusalCode`, `checkRank`.

A service has its version through `ia:hasVersion`.

## Using it

Reused rather than redefined:

| Need | Term |
|---|---|
| The result of one check | `assess:Verdict`, with `assess:againstCriterion` naming the `cap:Check` |
| What a decision gave | CCO `has output` (`cco:ont00001986`) |
| What a verdict rests on | `assess:hasEvidence`: the policy, and for the approval check the grant |
| Why a check did not apply | `assess:reason`, on a not applicable verdict only |

Points that are easy to get wrong:

- **The check that failed is the criterion of a not met verdict**, not a reason.
  `cap:refusedBy` points at the first one in rank order.
- **A declared approval need switches off the policy's mode and risk rules.** Only a named pattern
  of the policy still asks for approval.
- **A capability without modes** takes no mode in a request, and no risk or billing by mode applies.
- **State the billable modes.** A rule treats a mode as billable only when `cap:billableIn` names
  it. The gateway's code takes `real` when a descriptor names none, and the importer writes that.
- **A policy is the effective policy.** It is what the gateway holds, not what a file says. See
  [Policies and project policies](#policies-and-project-policies).
- **A grant is not a person's permission.** `gprod:Approval` is that, and nothing here maps to it.
- **A concept tag is text**, so that this module does not import the vocabulary it comes from.
- **The hints are claims.** `cap:readOnlyHint` and `cap:destructiveHint` follow the tool annotations
  of the Model Context Protocol. No imported data carries them yet, and the gateway's descriptors
  have no such fields.

## Policies and project policies

A policy in the data is the effective policy: what the gateway holds after it merges a policy file
with its built-in defaults. A project policy file may leave fields out. The data does not: state
what the gateway would inherit. Every policy states a default mode, a maximum depth, a surface limit
for HTTP and for MCP, at least one allowed mode and at least one allowed risk. An empty approval
list, deny list or budget is written as no value. The importer fills each field that a policy file
leaves out with the code's default and counts it. It writes `cap:Policy` only, never a project policy.

The gateway's code compares a project policy with its built-in default. The module compares it with
the policy it names by `cap:narrows`, field by field, in the code's direction:

| Field | A project policy |
|---|---|
| default mode | has the same one |
| allowed modes, allowed risks | allows none that the base does not |
| surface limits | allows through no surface a risk that the base's limit for it does not; where the base has no limit, it allows none |
| approval modes, risks and name patterns | holds every one the base holds. Patterns are compared as text, so `*` in place of `svc.op` is refused |
| maximum depth | is not deeper |
| budget per call | has none where the base has none, and no higher one where it has one |

The code does not compare, and so no rule compares, the unknown-cost rule, the list of allowed
services, the deny lists, the routes, or the budgets per run, factory and day. The rules on a
decision read only the policy it was made under, so state all of these as the gateway would hold
them.

## Decisions

A verdict belongs to one decision, is about its request, and is met, not met or not applicable.
An allowed decision needs no verdict. A refused one needs at least one that is not met. Verdicts for
checks that passed are optional. This accepts both forms the gateway produces: the full list of
checks from a plan, and the failed checks only in an event. The cost check is recorded and cannot
fail. No real decision has been recorded yet, so every decision in the catalog is invented.

## Terms of other modules

| Game module or vocabulary term | Term here | How they differ |
|---|---|---|
| `gprod:ProductionPolicy` | `cap:Policy` | Both are Process Regulations. The first limits station executions. The second states which calls a gateway may make, by mode, risk, surface, name and budget. |
| `gprod:GatewayService` | `cap:Service` | Both are software. The first is a factory subsystem that station calls are routed to. The second is any software under one identifier that offers capabilities. |
| `gprod:FactoryCapability` | `cap:Capability` | The first is the invocable operation itself, which is software. The second is the specification of an operation: what a call of it is declared to risk, need and cost. |
| `gw:Service` | `cap:Service` | The pack's word for a factory subsystem behind the gateway. The bridge makes it equivalent to `gprod:GatewayService`, and its own placement is under a machine. |
| `gw:Policy` | `cap:Policy` | The pack's word for a risk, cost, budget and approval policy, with no structure. The bridge makes it equivalent to `gprod:ProductionPolicy`. |

No mapping is asserted for these pairs until one data set uses both.

## Rules

`shapes/agent-capability.shacl.ttl` names each rule. `examples/fixtures/agent-capability/` holds one
broken file per rule, and its first line says which rule it breaks. The two warnings are shown by
`ocat validate` and do not fail `ocat check`.

| Shape | Rule |
|---|---|
| `ServiceShape` | a service has exactly one identifier of small letters, digits and hyphens |
| `ServiceIdUnique` | no two services share an identifier |
| `CapabilityShape` | one name, qualified name and risk, offered by one service; the qualified name is identifier, dot, name |
| `CapabilityNameUnique` | names are unique within a service |
| `BillableDeclaresModes` | a cost model other than no cost has supported and billable modes, and every billable mode is supported |
| `FixedCostHasAmount` | a fixed cost states an amount of 0 or more |
| `EstimatedCostHasEstimator` | an estimated cost names its estimator |
| `EstimatorIsRead` | the estimator is a read capability of the same service |
| `PolicyStatesItsLists` | a policy states one default mode and whether it restricts services, one surface limit for a surface at most; an allow list needs the restriction |
| `PolicyStatesWhatIsCompared` | a policy states a depth, limits for HTTP and MCP, an allowed mode and an allowed risk |
| `ProjectPolicyNarrowsOnly` | a project policy names what it narrows and allows no further mode, risk or surface risk, drops no surface limit, keeps the default mode and states no greater or missing depth |
| `ProjectPolicyKeepsApproval` | it keeps every approval mode, risk and pattern |
| `ProjectPolicyPerCallBudget` | its budget per call is absent where the base has none, and no higher where the base has one |
| `ServiceValues`, `CapabilityValues`, `PolicyValues`, `SurfaceLimitValues`, `CallRequestValues` | each property with a closed set takes only its values, one where one is meant; an amount is a decimal of 0 or more; a mark is a boolean |
| `GrantHasOnePattern` | a grant has one pattern: `*`, `svc.*` or `svc.cap` |
| `DecisionShape` | one request for one capability, one policy and one answer; each verdict is its own, about the request, against a check, met, not met or not applicable; the cost check is never not met |
| `AllowedHasNoFailedCheck` | allowed means no not met verdict, refused means at least one |
| `RefusedByFirstFailure` | a refusal names its not met verdict of lowest rank |
| `AllowedModeSupported` | an allowed request is in a supported mode, or in none for a capability without modes |
| `AllowedByModeAndRisk` | the policy allows the mode and the risk in that mode |
| `AllowedOnSurface` | the risk is inside the limit of the surface |
| `AllowedNotDenied` | neither capability nor service is denied, and the service is listed when the policy restricts |
| `AllowedNotProposed` | no proposed capability is allowed |
| `ApprovalHasGrant` | a request that needs approval presents a grant that covers it |
| `BillableNeedsCap` | an allowed billable request has a cost cap, its own or per call |
| `EstimateWithinCap` | its known cost, the fixed amount or else the estimate, is not above that cap or any budget of the policy |
| `UnknownCostRefused` | under the rule deny, a billable request of unknown cost is not allowed |
| `DestructiveNotReadOnly` | not both read-only and destructive |
| `NetWithoutCost` | warning: a capability that reaches the network declares no cost model |
| `ZeroBudgetUnknownCost` | warning: a call of unknown cost is allowed under a cap or budget of zero |

## Queries

The queries in `queries/agent-capability/` answer the competency questions over
`examples/tier4/tool-gateway.ttl`; `expected.json` holds the answers. The example is invented,
and so are its four decisions. Change the text in `VALUES` to ask about another policy, name or tag.

- **Spending (1):** every capability with a cost model other than no cost, once for each billable
  mode, with its estimator.
- **Approval (2):** one row for each capability, mode and reason: `declared always`, `declared real`,
  `policy mode`, `policy risk`, `policy names it`. Grants are not looked at.
- **Refusals (3):** every failed check of every refused request, and which one refused it.
- **Surfaces (4):** surface, capability and mode. A row means the service is allowed, the
  capability is not proposed and not denied, it supports the mode, the policy allows the mode, and
  the risk in that mode is allowed by the policy and by the surface's limit. A capability without
  modes has one row with no mode. Approval and cost are not looked at.
- **Providers (5):** every capability with the logical name or concept tag asked for.

On the gateway data below, with its default policy: question 1 gives 4 rows, question 2 gives 19
(1 declared always, 4 declared real, 14 by the net risk), question 3 gives none, question 4 gives
119 rows for each surface (108 without a mode, 5 fake, 3 offline, 3 real) with no hint on any, and
`audio.gen` in question 5 gives `audio-build.gen`.

## Importing gateway descriptors

`ocat convert-capabilities FILE...` turns service descriptors of the `game-factory-gateway` format
(`gw/1`) into data for this module, with `--policy` for one policy file.
`data/tier4/game-factory-gateway-capabilities.ttl` is the result for the files under
`vendor/game-factory-gateway/`, and a test keeps the two in step. It holds 4 services and 159
capabilities, 2 of them proposed: 78 read, 37 write, 29 exec and 15 net, 4 with a cost model.

```
uv run ocat convert-capabilities vendor/game-factory-gateway/*.service.json \
  --policy vendor/game-factory-gateway/default-policy.json \
  --attribution "Source: the descriptors of the repository game-factory-gateway at commit 5499c52, licensed Apache-2.0, reduced to the fields that are mapped." \
  --validate --out data/tier4/game-factory-gateway-capabilities.ttl
```

What is read and what is written:

| In a descriptor | In the data |
|---|---|
| `id`, `version`, `kind` | a `cap:Service` with `serviceId`, `ia:hasVersion` and `serviceKind` |
| `capabilities[].name` | a `cap:Capability` labelled `<id>.<name>`, offered by the service |
| `risk`, `riskByMode` | `cap:risk`, `cap:riskWhenFake`, `riskWhenOffline`, `riskWhenReal` |
| `modes`, `approval` | `cap:supportsMode`, `cap:approvalNeed` |
| `cost.model`, `fixedUsd`, `billableModes`, `estimator.capability` | `costModel`, `fixedUsd`, `billableIn`, `estimatedBy` |
| `logical`, `implements` | `cap:logicalName`, `cap:conceptTag` |
| `availability: proposed` | `cap:proposed true` |
| a policy file | a `cap:Policy` named by the file's stem, with a `cap:SurfaceLimit` for HTTP and for MCP |

`--base` sets the IRI prefix; the default begins
`https://bsommers.github.io/ontology-catalog/data/gateway/`.

Where a descriptor gives a cost and no billable modes, `real` is written, as the gateway's code
does. Where a policy leaves a field out, the code's default is written. Those defaults (except empty
list defaults such as `approval.capabilities`) are counted in a comment at the top of the output, as
is every field that is left out: titles, descriptions, summaries, input schemas, commands, endpoints,
environment names and the rest. In a policy,
`routes`, `roots` and `allowRemoteHttp` are counted and dropped, and so is a denied or allowed name
that no input has. A field that a policy does not have is an error, because a misspelt one would
change what is allowed.

`--validate` checks the result against the shapes. A violation exits 1. Warnings are counted and
listed by rule and node on standard error, and the exit is 0.

`--reduce` writes one descriptor with only the mapped fields, as kept under `vendor/`. Because of
that form, the importer requires `gw`, `id`, `version`, `kind`, `capabilities`, `name` and `risk`,
and not the other fields the gateway's schema requires.

A descriptor or policy that fails a check gives errors and no output. The output is in
`data/tier4/`, which `ocat check` and `ocat reason` do not load.

The 14 warnings of `NetWithoutCost` on this data are the net capabilities of `game-factory`, which
declare no cost.

## Logic companion

SHACL checks data. It cannot say that a policy and a need clash before there is any data. The files
in `logic/agent-capability/` state some rules of this module in OntoLogic, a small first-order
language that SMT solvers check (public project bsommers/OntoLogic, release v1.8.3). A clash shows
as a class that can have no instances.

A policy alone rarely contradicts itself: a deny simply wins. The clash is between a policy and what
somebody needs from it. So each conflict file states a need, as a kind of call request that must get
an allowed decision.

| File | What it is |
|---|---|
| `declarations.logic` | Generated from the Turtle and shapes files by `ocat logic`. Do not edit it. |
| `policy.logic` | Written by hand: `AllowedNotDenied`, `ApprovalHasGrant`, `AllowedOnSurface` and `EstimateWithinCap`. |
| `conflict-required-but-denied.logic` | Adds: the policy denies a service, and a request to it must be allowed. |
| `near-required-but-denied.logic` | The same, but the denied service is another one. |
| `conflict-approval-never-given.logic` | Adds: a capability always needs approval, no grant covers the requests, and they must be allowed. |
| `near-approval-never-given.logic` | The same, but a grant covers each request. |
| `conflict-surface-forbids.logic` | Adds: a job through MCP runs other programs and must be allowed, and the MCP limit allows read and write only. |
| `near-surface-forbids.logic` | The same, but the MCP limit also lists exec. |
| `conflict-zero-budget.logic` | Adds: the budget per call is zero, and a request with a known cost above zero must be allowed. |
| `near-zero-budget.logic` | The same, but the budget per call is not zero. |
| `results.txt` | The recorded exit code and answer for each file with Z3 and CVC5. |

`policy.logic` and the four near misses are consistent and every class can have instances. Each
conflict has one class that can have none, and tests one axiom of `policy.logic`:

| Axiom | Conflict | Empty class |
|---|---|---|
| `AllowedNotDenied` | `conflict-required-but-denied.logic` | `ex:NeededButDenied` |
| `ApprovalHasGrant` | `conflict-approval-never-given.logic` | `ex:NeededButUnapprovable` |
| `AllowedOnSurface` | `conflict-surface-forbids.logic` | `ex:ExecOverMcp` |
| `EstimateWithinCap` | `conflict-zero-budget.logic` | `ex:PaidCallUnderZero` |

Each conflict passed with Z3 and CVC5 once its axiom was taken out of `policy.logic`. Each near miss
differs from its conflict in one form. This shows that these four needs cannot be met under these
policies and the rules. It does not show that the rules are complete or right, or that a policy
meets some other need.

The solver is open-world: what is not ruled out may be true. So the approval and surface conflicts
state by hand what is closed: no grant covers the requests, and the MCP limit lists only read and
write.

The companion speaks of requests that state their mode. A request with no mode takes its policy's
default mode, which is not modelled, so one request is not to be put under two policies.

Numbers and name patterns are not sent to the solver. `policy.logic` declares four helpers that stand
for what the SHACL rules compute. They are names of the logic files, not terms of the ontology.

| Helper | What it stands for |
|---|---|
| `cap:budgetIsZero` | the budget per call of the policy is zero |
| `cap:costsAboveZero` | the request is billable and its known cost is above zero |
| `cap:covers` | the pattern of the grant covers the capability the request asks for |
| `cap:callRisk` | the risk the call has in its mode |

The zero budget conflict holds for known costs only. A call of unknown cost passes a budget of zero,
as [What the module does not see](#what-the-module-does-not-see) says.

```bash
uv run ocat logic agent-capability --out logic/agent-capability/declarations.logic
uv run ocat logic agent-capability --check
ontologic-exe -i logic/agent-capability/policy.logic --solve -p z3 -T 60
ONTOLOGIC=ontologic-exe uv run pytest tests/test_logic.py
```

The solvers, the locale and how to read the output are as for
[the control assurance companion](control-assurance.md#logic-companion).

### Limits of the companion

- `AllowedNotDenied` restates the service-deny part of the rule. The capability-deny and
  service-list parts are left to SHACL.
- The other SHACL rules are not stated. Modes, proposed capabilities, budgets per run, factory and
  day, unknown costs and project policies are among what is left out.
- `ApprovalHasGrant` states only the case of a capability that always needs approval.
- `EstimateWithinCap` states only the case of a zero budget per call.
- An individual is declared only if its class is closed with `owl:oneOf` or a shapes file of the
  module names it. A companion that needs another one will be told by `--check` that the name is
  undeclared. So of the fifteen checks only `cap:costCheck` is there. With all of them, CVC5 gave
  no answer on the declarations within the time limit.
- The risk in a mode is not worked out in OntoLogic. With the four risk properties written out in the
  axiom, CVC5 gave no answer on the conflict.

## What the module does not see

- **Declared, not observed.** `game-factory.meshy.generate` can spend a provider's credits and
  declares no cost, so question 1 does not list it.
- **No recorded decision.** The gateway writes an event for a refusal, but no log is published, so
  no real decision is recorded here. Decisions, requests and grants exist only as invented examples.
  None is imported.
- **A cost is what a descriptor declares**, or an estimate made before the call. It is not what was
  spent.
- **Unknown cost and zero budgets.** The gateway's budget checks run only when there is an estimate.
  A call of unknown cost therefore passes a cap or a budget of zero. The rules follow the code and
  warn.
- **What a run, factory or day has already spent** is not modelled. The budget rule is a lower
  bound: it refuses a known cost above the whole budget, and passes one that is only above what is
  left of it.
- **Path confinement and hop depth** are checks a decision can state, and no rule works them out.
- **Routes**, which pick a provider for a logical name, are not modelled.
