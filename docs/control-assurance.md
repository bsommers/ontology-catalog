# Control assurance

Which security and privacy controls apply to a system, what its owner says is done, what was checked
and by whom, and what is still to be put right.

## Competency questions

Written before the classes. The module is done when data using it can answer each one.

1. For one system, which controls apply under its chosen baseline and overlays, and what selected
   each?
2. Which applicable controls have neither an implementation claim nor a remediation item for that
   system?
3. Which "met" verdicts on controls that need a person came from something other than a person?
4. For one system and one control, what was each verdict over time, and which is the latest?
5. Which accepted mappings that need two reviews lack a second reviewer who is neither the first
   reviewer nor the author?

## Terms

Module `ontologies/tier3/security/control-assurance.ttl`, prefix `ca:`. It imports
`software-development` and `assessment`.

| Class | Parent | What it is |
|---|---|---|
| `ca:Control` | `assess:Criterion` | A security or privacy requirement, published in a catalog. |
| `ca:ControlEnhancement` | `ca:Control` | A control that adds to one base control. |
| `ca:ControlFamily` | `assess:CriterionSet` | The controls of a catalog that share one family code. |
| `ca:ControlCatalog` | Prescriptive ICE | One published release of a list of controls. |
| `ca:Baseline` | `assess:CriterionSet` | A published starting set of controls. |
| `ca:Overlay` | Prescriptive ICE | Tailoring rules for one use, applied on top of a baseline. |
| `ca:ControlSelection` | Prescriptive ICE | One system applies one baseline and some overlays. |
| `ca:TailoringRule` | Prescriptive ICE | How one control applies under an overlay. |
| `ca:ParameterSlot` | ICE | A blank in a control that an organization fills. |
| `ca:ParameterAssignment` | Prescriptive ICE | Fills one slot with one value. |
| `ca:ImplementationClaim` | Descriptive ICE | A subject implements, or plans to implement, a control. |
| `ca:ClaimStatus` | Descriptive ICE | Exactly `planned`, `implemented`. |
| `ca:RemediationItem` | CCO Plan | A plan to close a gap in one control by a target date. |
| `ca:HumanAssessmentRequirement` | Prescriptive ICE | Named controls may be judged met only by a person. |
| `ca:Observation` | Descriptive ICE | Something seen, with when and how, usable as evidence. |
| `ca:RequirementMapping` | Descriptive ICE | How one control relates to another. |
| `ca:MappingPredicate` | Descriptive ICE | Exactly `equal`, `subsetOf`, `supersetOf`, `intersectsWith`, `notRelatedTo`, `relatedOnly`. |
| `ca:MappingReview` | `assess:ActOfAssessment` | A person accepts or rejects a mapping. |
| `ca:ReviewDecision` | Descriptive ICE | Exactly `accept`, `reject`. |

A family and a baseline are criterion sets because their parts are controls. A catalog and an overlay
are not: a catalog's direct parts are families, and an overlay's parts are tailoring rules.

Properties: `enhances`, `hasRule`, `assigns`, `hasSlot` (the last three under `ia:hasPart`), `tailors`,
`fillsSlot`, `selectionFor`, `selectsBaseline`, `selectsOverlay`, `aboutControl`, `concernsSubject`,
`restrictsControl`, `mapsFrom`, `mapsTo` (under is about), `hasClaimStatus`, `hasPredicate`,
`authoredBy`, `firstReview`, `secondReview`, `hasDecision`, `controlId`, `familyCode`, `withdrawnControlId`, `slotId`,
`parameterValue`, `priority`, `narrative`, `targetDate`, `requiresDualReview`, `rationale`,
`collectedAt`, `method`, `sensorTier`.

## Using it

Reused rather than redefined:

| Need | Term |
|---|---|
| A verdict on a control | `assess:Verdict`, with `assess:againstCriterion` naming the control |
| What an assessment or review gave | CCO `has output` (`cco:ont00001986`) |
| The person who assessed | CCO `has agent` (`cco:ont00001833`) |
| The software that assessed | type the assessment as `sd:SoftwareExecution` too, then `sd:executesSoftware` |
| The members of a catalog, family or baseline | `ia:hasPart` |
| What a mapping reviewer decided | `ca:hasDecision`, `ca:accept` or `ca:reject` |
| When an assessment was made | `assess:endedAt`, `assess:startedAt` |

Points that are easy to get wrong:

- **One control is one individual**, never a class.
- **A claim is not a verdict.** It is what an owner says was done. It has no verdict value and may be
  wrong.
- **A remediation item changes no verdict** and suppresses no finding.
- **State membership directly.** A catalog has families, a family has controls, a baseline has
  controls.
- **A rejected mapping does not stay accepted.** A mapping with no accepting review fails the rules
  unless it states `relatedOnly`. Change the predicate or remove the mapping.
- **A target date is a dateTime.** The reasoner does not handle `xsd:date`, so write the end of the
  day, such as `2026-10-31T23:59:59Z`.
- **A withdrawn identifier is a literal on the catalog**, not a control.
- **Which controls need a person is your policy.** Write it as a `ca:HumanAssessmentRequirement`. The
  module names no control.
- **A claim, gap or remediation item holds for the subject it names.** A claim about a part says
  nothing about the whole.
- **A review is pending when no person has attested.** Record `assess:notAssessed` with a reason, not
  `assess:notMet`.

## Rules

`shapes/control-assurance.shacl.ttl` names each rule. `examples/fixtures/control-assurance/` holds one
broken file per rule, and its first line says which rule it breaks. `OverlaysAgree` is a warning.
`ocat validate` shows it. `ocat check` does not.

| Shape | Rule |
|---|---|
| `ControlIdOne` | a control has exactly one identifier of the form AC-2 or AC-2(1) |
| `ControlIdUnique` | no two controls of a catalog share an identifier |
| `ControlInOneFamily` | a control is in exactly one family |
| `ControlIdFamilyCode` | the identifier starts with the family code |
| `NotWithdrawn` | no control has an identifier its catalog lists as withdrawn |
| `EnhancesOne` | an enhancement enhances exactly one control |
| `EnhancementId` | its identifier starts with that of its base control |
| `RuleTailorsOne` | a tailoring rule tailors exactly one control |
| `RulePriority` | at most one priority, P1 or P2 |
| `OneRulePerControl` | an overlay has at most one rule for each control |
| `AssignmentSlot` | an assignment fills exactly one slot |
| `AssignmentValue` | it has exactly one value that is not empty |
| `OneAssignmentPerSlot` | a rule has at most one assignment for each slot |
| `SlotOfTailoredControl` | the slot belongs to the tailored control |
| `SelectionSubject` | a selection is for exactly one system |
| `SelectionBaseline` | and selects exactly one baseline |
| `OverlaysAgree` | warning: two overlays of a selection give one slot different values |
| `ClaimControl` | a claim is about exactly one control |
| `ClaimSubject` | and exactly one subject |
| `ClaimStatusOne` | with exactly one status |
| `ClaimNarrative` | and a narrative that is not empty |
| `VerdictFromAssessment` | a verdict on a control is the output of an assessment |
| `ClaimIsNotEvidence` | a met or partly met verdict needs more than a claim as evidence |
| `HumanOnly` | a restricted control is judged met only by a person |
| `GapHasRemediation` | a not met or partly met verdict has a remediation item |
| `RequirementRestricts` | a human assessment requirement restricts at least one control, and only controls |
| `RemediationControl` | a remediation item is about exactly one control |
| `RemediationSubject` | and exactly one subject |
| `RemediationTargetDate` | with exactly one target date, a dateTime with a time zone |
| `MappingFrom` | a mapping maps from exactly one control |
| `MappingTo` | to exactly one control |
| `MappingPredicateOne` | and states exactly one relation |
| `OneFirstReview` | a mapping has at most one first review |
| `OneSecondReview` | and at most one second review |
| `ReviewReason` | every mapping review gives a reason that is not empty |
| `ReviewDecisionOne` | and has exactly one decision, accept or reject |
| `AcceptedMappingReviewed` | an accepted mapping was accepted by a person who gave a reason |
| `SecondReviewer` | dual review needs an accepting first reviewer and an accepting second person who is not the first reviewer or the author |
| `SimilarityIsRelatedOnly` | a mapping found by likeness alone is `relatedOnly` |
| `ObservationTime` | an observation has one time with a time zone |
| `ObservationNotAfterUse` | it is not made after the end of an assessment that uses it |

An accepted mapping is one with any predicate except `relatedOnly`. Only `equal` and `supersetOf` let
meeting the first control count toward the second. No query or rule here works that out.

## Queries

The queries in `queries/control-assurance/` answer the competency questions over
`examples/tier4/control-review.ttl`; `expected.json` holds the answers. The example is invented. It
uses a few identifiers and titles of NIST SP 800-53 and none of its control text.

- **Applicable controls (1):** the members of the baseline and the controls named by a rule of a chosen
  overlay. Overlays add and tailor; none removes. One row for each source of each control. A baseline
  or overlay with no label is shown by its IRI.
- **Unaddressed (2):** applicable controls with no claim and no remediation item for that system.
- **Person only (3):** every met verdict on a restricted control, with who or what gave it. The rows
  that answer the question say "not a person". A subject with no label is shown by its IRI.
- **History (4):** each verdict with its catalog, time, assessor, assessment and "latest", "earlier" or
  "undated". Verdicts that share the latest time are all latest. Two catalogs with the same control
  identifier each have their own latest. One verdict given by two assessments has one row for each.
- **Second review (5):** every accepted mapping that needs two reviews, with "independent" or what is
  wrong: a review is missing, a reviewer is not a person, the second reviewer is the first or the
  author, or a review rejects or has no decision. A second review that rejects is shown as "second
  review rejects".

Data that conforms to the rules gives questions 3 and 5 no bad rows. So the example shows only the good
answers to those two, and the tests show the others on small invented data.

## Importing the NIST catalog

`ocat convert-controls FILE` turns a JSON index of the NIST SP 800-53 Rev. 5 controls into data for
this module. `data/tier4/sp800-53-r5.ttl` is the result for `vendor/nist/sp800-53-r5-index.json`,
version 5.2.0, and a test keeps the two in step.

```
uv run ocat convert-controls vendor/nist/sp800-53-r5-index.json --validate --out data/tier4/sp800-53-r5.ttl
```

The vendored index keeps only NIST's facts. `--reduce` writes it from NIST's own OSCAL catalog in
JSON, or from a fuller index. `vendor/README.md` names the file used and gives the command.

What is read and what is written:

| In the index | In the data |
|---|---|
| `version`, `source_url` | one `ca:ControlCatalog` with the version in its label and `dcterms:source` |
| `families` and `controls[].family` | a `ca:ControlFamily` with `ca:familyCode` and NIST's name for it |
| a control with no `base` | a `ca:Control` with `ca:controlId` and its title as label |
| a control with a `base` | a `ca:ControlEnhancement` with `ca:enhances` |
| `withdrawn_ids` | `ca:withdrawnControlId` literals on the catalog |

The default IRIs begin `https://bsommers.github.io/ontology-catalog/data/nist/sp800-53-r5/`. `--base`
sets another prefix.

Left out: all control text, parameters, links and the titles of withdrawn controls. When an index is
converted directly, each field that is dropped is counted in a comment at the top of the output.
`--reduce` prints its counts to standard error. The index it writes keeps no record of them.

NIST's catalog says where many withdrawn controls were incorporated or moved. The module has no
property for that, so neither the index nor the data says it.

An index that fails a check gives errors and no output. The checks cover the form of each
identifier, its family, its title, its base control, identifiers that appear twice and keys that
appear twice. Identifiers must be written as NIST writes them, so `AC-02` is refused.

The output is in `data/tier4/`, not `examples/tier4/`. `ocat check` validates every example, and
this file made it take about 52 seconds instead of 14. A test validates it against every shape.
`ocat check` and `ocat reason` do not load it. To use it, load it beside your own data.

## Logic companion

SHACL checks data. It cannot say that two rules clash before there is any data. The files in
`logic/control-assurance/` state some rules of this module in OntoLogic, a small first-order language
that SMT solvers check (public project bsommers/OntoLogic, release v1.8.3). A clash shows as a class
that can have no instances.

| File | What it is |
|---|---|
| `declarations.logic` | Generated from the Turtle and shapes files by `ocat logic`. Do not edit it. |
| `policy.logic` | Written by hand: `VerdictFromAssessment`, `HumanOnly`, `AcceptedMappingReviewed` and `SecondReviewer`. |
| `conflict-verdict-unassessed.logic` | Adds: a verdict on a control that no assessment gave. |
| `near-verdict-unassessed.logic` | The same, but only software executions are ruled out as its source. |
| `conflict-software-met.logic` | Adds: software outputs a "met" verdict on a control that needs a person. |
| `near-software-met.logic` | The same, but the control needs no person. |
| `conflict-mapping-unreviewed.logic` | Adds: a mapping states "equal" and has no review. |
| `near-mapping-unreviewed.logic` | The same, but the mapping states "related only". |
| `conflict-single-reviewer.logic` | Adds: the first reviewer alone accepts a mapping that needs dual review. |
| `near-single-reviewer.logic` | The same, but the mapping needs one review only. |
| `results.txt` | The recorded exit code and answer for each file with Z3 and CVC5. |

`policy.logic` and the four near misses are consistent and every class can have instances. Each
conflict has one class that can have none, and tests one axiom of `policy.logic`:

| Axiom | Conflict | Empty class |
|---|---|---|
| `VerdictFromAssessment` | `conflict-verdict-unassessed.logic` | `ex:UnassessedVerdict` |
| `HumanOnly` | `conflict-software-met.logic` | `ex:ScanReportingMet` |
| `AcceptedMappingReviewed` | `conflict-mapping-unreviewed.logic` | `ex:UnreviewedMapping` |
| `SecondReviewer` | `conflict-single-reviewer.logic` | `ex:SoloAcceptedMapping` |

In the `HumanOnly` conflict the clash is that a software execution outputs the verdict, which the
axiom forbids. It does not matter whether a person also takes part.

Each conflict passed with Z3 and CVC5 once its axiom was taken out of `policy.logic`. Each near miss
differs from its conflict in one axiom. This shows that these four policies cannot hold with the
rules. It does not show that the rules are complete or right, or that some other policy does not
clash with them.

```bash
uv run ocat logic control-assurance --out logic/control-assurance/declarations.logic
uv run ocat logic control-assurance --check
ontologic-exe -i logic/control-assurance/policy.logic --solve -p z3 -T 60
ONTOLOGIC=ontologic-exe uv run pytest tests/test_logic.py
```

The solvers Z3 and CVC5 must be installed. Without `ONTOLOGIC` the solver tests are skipped. A
solver test fails if OntoLogic gives no verdict, or says it did not send an axiom to the solver.

OntoLogic 1.8.3 needs a UTF-8 locale. Under the plain C locale it stops with an encoding error and
exit code 1, whatever the file says. Set `LC_ALL=C.UTF-8` if your shell has no UTF-8 locale.

Read the output of `ontologic-exe`, not only its exit code:

- Exit code 0 does not always mean that every rule was checked. With a misspelt individual in an
  axiom, OntoLogic 1.8.3 printed "axiom(s) were not sent to the solver" and still exited with 0.
- Exit code 1 means a contradiction or an empty class, and it is also what a parse error gives.

OntoLogic 1.8.3 also accepts a misspelt or undeclared class or relation name without a message, and a
clash can then disappear. `ocat logic --check` fails and names each name that is used in a `.logic`
file of the folder and declared neither there nor in a file it imports.

### Limits

What the companion does not cover:

- The other SHACL rules. Most are about counts, identifiers, text and dates in data.
- The reason a reviewer must give. The `AcceptedMappingReviewed` axiom does not ask for it.
- Two overlays that give one parameter values that cannot both hold. OntoLogic 1.8.3 can compare
  numbers, but this module keeps each value as text and states no bounds. A test case would have to
  invent them.

What the generated declarations leave out:

- Functional properties, parent properties, datatype properties and the closed lists of values
  (`owl:oneOf`). `policy.logic` declares the one Boolean property it needs.
- Domains and ranges are declared, but OntoLogic 1.8.3 does not send them to the solver. It needs
  both for each relation, so `obo:BFO_0000001` (entity) is written where the OWL files give no single
  class as the domain or range.
- A second parent of a class is written as an axiom, because `def-concept` takes one.
- Only disjointness that the OWL files state is carried over. The rules needed no more.
- An individual is declared only if its class is closed with `owl:oneOf` or a shapes file of the
  module names it. A companion that needs another one will be told by `--check` that the name is
  undeclared.

OntoLogic 1.8.3 does not treat two names as two things, so the declarations say which individuals are
different. Its standard BFO library has neither the real IRIs nor disjointness, so no file imports it.

## Not covered

Planned next steps:

- Typed bounds on parameter values. A value is kept as written.

Not planned yet:

- Allow or deny decisions of an access gate.
- Control statement text, parameter labels and assessment objectives.
- NIST baselines and parameter slots from the index.
- How much of a control is met when it is partly met.
