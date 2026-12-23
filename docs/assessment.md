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
| `assess:VerdictValue` | Descriptive ICE | Exactly `met`, `notMet`, `inconclusive`, `notAssessed`. |

Properties: `hasSubject` (under CCO describes), `againstCriterion` (under is about), `hasValue`,
`hasEvidence`, `suppresses` (under prescribes), `reason`, `expiresAt`.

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

## Rules

`shapes/assessment.shacl.ttl` names each rule. `examples/fixtures/` holds one broken file per rule,
and its first line says which rule it breaks.

| Shape | Rule |
|---|---|
| `VerdictSubject` | a verdict has exactly one subject |
| `VerdictCriterion` | a verdict has exactly one criterion |
| `VerdictValue` | a verdict has exactly one of the four values |
| `VerdictEvidence` | met and not met need evidence |
| `NotAssessedReason` | not assessed needs a reason |
| `SuppressionReason` | a suppression needs a reason |
| `SuppressionFinding` | a suppression names a finding |
| `SuppressionExpiry` | at most one expiry, with a time zone |

The queries in `queries/assessment/` answer the competency questions over
`examples/tier4/build-check.ttl` and `code-scan.ttl`; `expected.json` holds the answers.

## Not covered

No severity, confidence or assessment time. A later module or a later version can add them when a
user of the module needs them.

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
