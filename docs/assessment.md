# Assessment

One shared vocabulary for this: something was examined against a criterion, and a record states the
result and its evidence. It is meant for scanner findings, control assessments, AI tests, draft
validation, media checks and equipment alarms, so no term belongs to any one of them.

## Competency questions

Written before the classes. The module is done when data using it can answer each one.

1. Which subjects did not meet which criterion, and on what evidence?
2. For one subject, which criteria were examined, what was each result, and why was any not assessed?
3. Which assessment produced each result, and what carried it out: which software or which person?
4. At a given time, which findings are still open, and which are suppressed, why and until when?
5. For each set of criteria, how many results are met, not met, inconclusive and not assessed?

Added for version 0.3.0, again before the terms:

6. For one subject, what was the result for each criterion each time it was assessed, and which
   result is the latest?
7. Which criteria do not apply to which subject and why, and which are only partly met and on what
   evidence?

## Terms

Module `ontologies/tier2/assessment.ttl`, prefix `assess:`. It imports `information-asset`.

| Class | Parent | What it is |
|---|---|---|
| `assess:Assessment` | BFO process | Something is examined and results are output. |
| `assess:ActOfAssessment` | `Assessment`, CCO Act of Appraisal | An assessment by a person or organization. |
| `assess:Criterion` | Prescriptive ICE | One condition a subject is examined against. |
| `assess:CriterionSet` | Prescriptive ICE | Criteria applied together. |
| `assess:Suppression` | Prescriptive ICE | Sets a finding aside, with a reason and optional expiry. |
| `assess:Finding` | Descriptive ICE | Something noticed about a subject. |
| `assess:Verdict` | Descriptive ICE | Whether a subject met a criterion. |
| `assess:VerdictValue` | Descriptive ICE | Exactly `met`, `partlyMet`, `notMet`, `inconclusive`, `notApplicable`, `notAssessed`. |
| `assess:SeverityRating` | CCO Measurement ICE | How serious a finding is: one level or one score on one scale. |
| `assess:SeverityScale` | CCO Reference System | The levels or the range of scores a rating uses. |
| `assess:SeverityLevel` | Descriptive ICE | One step of a scale, ordered by `levelRank`. |
| `assess:ProofLevel` | Descriptive ICE | Exactly `confirmed`, `likely`, `possible`. |

Properties: `hasSubject` (under CCO describes), `againstCriterion` (under is about), `hasValue`,
`hasEvidence`, `suppresses` (under is about), `reason`, `expiresAt`, `hasSeverity`, `onScale`,
`hasLevel`, `score`, `levelRank`, `derivedFrom`, `hasProofLevel`, `probability`, `startedAt`,
`endedAt`.

## Severity, and how sure

Added in version 0.2.0. Nothing that was valid before needs to change.

A finding can carry several severity ratings, one for each scale. Keep the value its producer gave,
on the producer's own scale. If you also map it to another scale, add a second rating and link it
with `derivedFrom`, so a reader can tell a stated value from a mapped one. Do not write a rating when
the producer gave none.

The module has one scale of its own, `assess:fiveLevelScale`: `informationalSeverity`, `lowSeverity`,
`mediumSeverity`, `highSeverity`, `criticalSeverity`, ranked 0 to 4. Other scales belong to the
module that needs them. Ranks of two scales cannot be compared.

"Confidence" means three different things in the tools this was built from, so there is no property
of that name:

| Meaning | Term |
|---|---|
| How far the evidence goes | `hasProofLevel`: `confirmed`, `likely` or `possible` |
| A number from the producer | `probability`, from 0 to 1 |
| How a severity was arrived at | `derivedFrom`, which names the rating it was mapped from |

## Using it

Reused rather than redefined:

| Need | Term |
|---|---|
| What an assessment outputs | CCO `has output` (`cco:ont00001986`) |
| The person who assessed | CCO `has agent` (`cco:ont00001833`) |
| The software that assessed | type the assessment as `sd:SoftwareExecution` too, then `sd:executesSoftware` |
| Criteria in a set | `ia:hasPart` |

Anything that is information can be evidence: a log, a report, a photograph's content, a finding.
An open finding is one with no unexpired suppression; nothing is stored on the finding itself.

## When, and two more answers

Added in version 0.3.0. Nothing that was valid before needs to change.

**When.** An assessment can say when it started and when it ended: `assess:startedAt` and
`assess:endedAt`, each a dateTime with a time zone. Both are optional. The time belongs to the
assessment, not to each result: a verdict or finding is as old as the assessment that output it. So
to ask for the latest result, the results must be linked to their assessment (CCO `has output`) and
the assessment must give its end.

**Partly met.** `assess:partlyMet` says the subject was examined and satisfies part of the criterion.
It needs evidence, as met and not met do. Say what is missing in the evidence or in `assess:reason`.

**Not applicable.** `assess:notApplicable` says somebody judged that the criterion does not apply to
the subject. It needs a reason. It is not the same as `notAssessed`, where the criterion may apply
and nobody looked.

Six values are still a closed set. A query that sorts verdicts into "passed" and "failed" has to
decide where the two new values go; none of the queries here does that for you.

## Rules

`shapes/assessment.shacl.ttl` names each rule. `examples/fixtures/` holds at least one broken file per
rule, and its first line says which rule it breaks.

| Shape | Rule |
|---|---|
| `VerdictSubject` | a verdict has exactly one subject |
| `VerdictCriterion` | a verdict has exactly one criterion |
| `VerdictValue` | a verdict has exactly one of the six values |
| `VerdictEvidence` | met, partly met and not met need evidence |
| `NotAssessedReason` | not assessed needs a reason |
| `NotApplicableReason` | not applicable needs a reason |
| `AssessmentStart` | at most one start, with a time zone |
| `AssessmentEnd` | at most one end, with a time zone |
| `AssessmentTimeOrder` | an assessment does not end before it starts |
| `SuppressionReason` | a suppression needs a reason |
| `SuppressionFinding` | a suppression names a finding |
| `SuppressionExpiry` | at most one expiry, with a time zone |
| `RatingScale` | a severity rating is on exactly one scale |
| `RatingValue` | a rating states a level or a score, not both and not neither |
| `RatingLevelOnScale` | the level is a step of the rating's own scale |
| `RatingDerivation` | a rating is derived only from a rating of the same finding on another scale |
| `SeverityPerScale` | a finding has at most one rating on each scale |
| `LevelScale` | a level is a step of exactly one scale |
| `LevelRank` | a level has exactly one rank, a whole number from 0 (`xsd:integer` or the declared `xsd:nonNegativeInteger`) |
| `FindingProofLevel` | at most one proof level, one of the three |
| `ProofNeedsEvidence` | confirmed and likely need evidence |
| `FindingProbability` | at most one probability, from 0 to 1 |

Questions 1 and 5 cover every round of assessment, not only the newest. Question 1 names the
assessment of each row. Question 6 gives the latest result, and marks results that end at the same
instant as tied. Question 7 shows the reason and the evidence in separate columns, with one row for
each piece of evidence.

The queries in `queries/assessment/` answer the competency questions over
`examples/tier4/build-check.ttl`, `code-scan.ttl` and `access-review.ttl` together; `expected.json`
holds the answers. `access-review.ttl` shows two reviews of one service three months apart.

## Not covered

- How much of a criterion is met: `partlyMet` has no number or share.
- A time on a single finding or verdict, apart from its assessment's.
- Who decided that a criterion does not apply, apart from who carried out the assessment.

The verdict values are a closed set, so adding one changes both the class and the `VerdictValue`
rule.

## Existing terms that could be aligned later

Nothing is re-parented yet.

| Term | Possible alignment | Note |
|---|---|---|
| `sd:ActOfCodeReview` | under `assess:ActOfAssessment` | Its accept or reject decision is a verdict. |
| `sd:TestRun` | under `assess:Assessment` | Its report holds verdicts. |
| `sd:Requirement` | under `assess:Criterion` | Already phrased so that it can be checked. |
| `sd:TestCase` | states a criterion | It is also software, so not simply a subclass. |
| `gprod:ReviewRecord` | refers to findings | It summarises records and gives no verdict itself. |
| `gprod:IncidentRecord` | may rest on findings | An incident is not itself a finding. |
| `gprod:detectionMethod` | the kind of assessment that found it | Values such as `fm:detect.unit_test`. |
| `flx:station.review`, `flx:station.gate` | stations whose executions are assessments | Concepts, not classes. |

Each needs the module that owns the term to import `assessment`.
