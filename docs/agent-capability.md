# Agent capability

What a service offers to an AI agent or a person calling it, what each call is declared to risk,
need and cost, and which calls a policy lets through.

## Competency questions

Written before the classes. The module is done when data using it can answer each one.

1. Which capabilities are declared able to spend money, in which modes, by what cost model, and what
   estimates the cost?
2. Under a given policy, which capabilities need approval, in which mode, and why?
3. Which check refused this request, and which other checks failed?
4. Which capabilities may the HTTP and MCP surfaces call under a policy, and which are marked
   read-only or destructive?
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
`logicalName`, `conceptTag`, `proposed`, `readOnlyHint`, `destructiveHint`,
`requiresConfirmation`, `fixedUsd`, `restrictsServices`, `approvalPattern`, `grantPattern`,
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
- **A project policy is stated whole.** It is compared with the policy it `cap:narrows`, so write
  its modes, risks, surface limits and approval rules, not only what differs.
- **A grant is not a person's permission.** `gprod:Approval` is that, and nothing here maps to it.
- **A concept tag is text**, so that this module does not import the vocabulary it comes from.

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
| `BillableDeclaresModes` | a cost model other than no cost has modes |
| `FixedCostHasAmount` | a fixed cost states an amount of 0 or more |
| `EstimatedCostHasEstimator` | an estimated cost names its estimator |
| `EstimatorIsRead` | the estimator is a read capability of the same service |
| `PolicyStatesItsLists` | a policy states a default mode and whether it restricts services; an allow list needs the restriction |
| `ProjectPolicyNarrowsOnly` | a project policy names what it narrows and allows no further mode, risk or surface risk, drops no surface limit, keeps the default mode and raises no depth |
| `ProjectPolicyKeepsApproval` | it keeps every approval mode, risk and pattern |
| `ProjectPolicyNoPerCallBudget` | it sets no budget per call |
| `DecisionShape` | one request for one capability, one policy, one answer and at least one verdict |
| `AllowedHasNoFailedCheck` | allowed means no not met verdict, refused means at least one |
| `RefusedByFirstFailure` | a refusal names its not met verdict of lowest rank |
| `AllowedModeSupported` | an allowed request is in a supported mode, or in none for a capability without modes |
| `AllowedByModeAndRisk` | the policy allows the mode and the risk in that mode |
| `AllowedOnSurface` | the risk is inside the limit of the surface |
| `AllowedNotDenied` | neither capability nor service is denied, and the service is listed when the policy restricts |
| `AllowedNotProposed` | no proposed capability is allowed |
| `ApprovalHasGrant` | a request that needs approval presents a grant that covers it |
| `BillableNeedsCap` | an allowed billable request has a cost cap, its own or per call |
| `EstimateWithinCap` | its estimate or fixed cost is not above that cap |
| `UnknownCostRefused` | under the rule deny, a billable request of unknown cost is not allowed |
| `DestructiveNotReadOnly` | not both read-only and destructive |
| `DestructiveHasConfirmation` | a destructive capability requires confirmation |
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
- **Surfaces (4):** what HTTP and MCP may call under a policy, at the risk of its default mode.
  Proposed capabilities are left out, and so is what the policy denies or whose risk it does not
  allow.
- **Providers (5):** every capability with the logical name or concept tag asked for.

On the gateway data below, with its default policy: question 1 gives 4 rows, question 2 gives 19
(1 declared always, 4 declared real, 14 by the net risk), question 3 gives none, question 4 gives
113 rows for each surface with no hint on any, and `audio.gen` in question 5 gives `audio-build.gen`.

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

`--reduce` writes one descriptor with only the mapped fields, as kept under `vendor/`. Because of
that form, the importer requires `gw`, `id`, `version`, `kind`, `capabilities`, `name` and `risk`,
and not the other fields the gateway's schema requires.

A descriptor or policy that fails a check gives errors and no output. The output is in
`data/tier4/`, which `ocat check` and `ocat reason` do not load.

The 14 warnings of `NetWithoutCost` on this data are the net capabilities of `game-factory`, which
declare no cost.

## What the module does not see

- **Declared, not observed.** `game-factory.meshy.generate` can spend a provider's credits and
  declares no cost, so question 1 does not list it.
- **No recorded decision.** The gateway writes an event for a refusal, but no log is published, so
  decisions, requests and grants exist only as invented examples. None is imported.
- **Unknown cost and zero budgets.** The gateway's budget checks run only when there is an estimate.
  A call of unknown cost therefore passes a cap or a budget of zero. The rules follow the code and
  warn.
- **Budgets over a run, factory or day** need a record of what was spent, which the module does not
  have. No rule checks them.
- **Project policies are compared on modes, risks, surface limits, default mode, depth and approval.**
  Deny lists, service lists, budgets and the unknown cost rule are not compared. The gateway checks a
  project policy against its default policy, where those lists are empty.
- **Path confinement and hop depth** are checks a decision can state, and no rule works them out.
- **Routes**, which pick a provider for a logical name, are not modelled.
- There is no logic companion yet.
