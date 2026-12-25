# Code weakness

What detectors report about weaknesses in source code: the scan, the rule, the place in a file, the
path through the code, and how the same defect is recognised across detectors and across scans. It
also covers how well a detector does on samples whose answer is known.

## Competency questions

Written before the classes. The module is done when data using it can answer each one.

1. For one scan, which weaknesses were reported: in which file and at which line, under which rule,
   of which weakness type, and how severe on which scale?
2. Which findings from different detectors report the same defect?
3. For one finding, which steps lead through the code to the place it reports, in order?
4. Which weakness types does a detector say it can find, and on samples whose answer is known, which
   vulnerable ones did it miss and which safe ones did it flag?
5. Compared with an earlier scan of the same code, which findings are new, which are still there and
   which are gone?

Which findings are suppressed, why and until when is already answered by question 4 of
[assessment](assessment.md), and is not asked again here.

## Terms

Module `ontologies/tier3/security/code-weakness.ttl`, prefix `cw:`. It imports
`software-development` and `assessment`.

| Class | Parent | What it is |
|---|---|---|
| `cw:WeaknessScan` | `assess:Assessment`, `sd:SoftwareExecution` | A detector examines code and outputs findings. |
| `cw:Detector` | `sd:Software` | Software that looks for weaknesses. |
| `cw:DetectionRule` | `assess:Criterion` | A rule a detector applies, known by the detector's own identifier. |
| `cw:WeaknessType` | Descriptive ICE | One kind of flaw, such as a CWE entry. Used as an individual. |
| `cw:WeaknessFinding` | `assess:Finding` | States that some code has a weakness. |
| `cw:CodeRegion` | ICE | A run of consecutive lines of one file. |
| `cw:CodeFlow` | Descriptive ICE | A path through code, as ordered steps. |
| `cw:FlowStep` | Descriptive ICE | One place on a flow and its position. |
| `cw:Fingerprint` | CCO Code Identifier | Computed from a finding so the same defect gets the same identifier in another scan. |
| `cw:GroundTruthLabel` | Descriptive ICE | States whether a sample has a weakness of one type, where the answer is known. |
| `cw:DeclaredCapability` | Descriptive ICE | States which weakness types a detector finds, possibly in one language only. |

Properties: `examinesFile` (under CCO has input), `hasBaseline`, `ofWeaknessType` (under is about),
`inFile`, `hasCodeFlow` (under `assess:hasEvidence`), `hasStep` (under `ia:hasPart`), `atRegion`,
`hasFingerprint`, `labels`, `capabilityOf`, `forLanguage`, `ruleId`, `weaknessId`, `startLine`,
`endLine`, `stepIndex`, `fingerprintAlgorithm`, `isVulnerable`.

Two severity scales that detectors use are individuals of `assess:SeverityScale`:
`cw:resultLevelScale` with the levels `noneLevel`, `noteLevel`, `warningLevel`, `errorLevel`, and
`cw:securitySeverityScale`, a score from 0 to 10.

## Using it

Reused rather than redefined:

| Need | Term |
|---|---|
| The rule a finding was reported under | `assess:againstCriterion` |
| A detector's rule set | `assess:CriterionSet` with `ia:hasPart` |
| What a scan reported | CCO `has output` (`cco:ont00001986`) |
| The detector a scan ran | `sd:executesSoftware` |
| Where a finding points | `assess:hasSubject`, to a `cw:CodeRegion`, or to the file when no line is known |
| Severity, proof level, probability | `assess:hasSeverity`, `assess:hasProofLevel`, `assess:probability` |
| Setting a finding aside | `assess:Suppression`, unchanged |
| The language of a file | `sd:writtenIn` |

Points that are easy to get wrong:

- **A rule is not a weakness type.** One detector uses `CWE-89` as its rule identifier and another
  uses an identifier of its own. Give both the rule and the finding a `cw:ofWeaknessType`.
- **Write the identifier as its list writes it.** `CWE-78`, never `CWE-078`, or one weakness type
  becomes two.
- **Say which files a scan examined**, with or without findings. A file with no finding counts as
  clean only if the scan examined it.
- **Keep the severity the detector gave**, on its own scale. A value mapped to the five-level scale is
  a second rating with `assess:derivedFrom`. If the detector gave no severity, write none.
- **A fingerprint is an algorithm and a text.** Two findings match only when both are equal.
- **One place alone is not a code flow.** A flow has at least two steps.
- **A ground truth label is not a finding.** It cannot be suppressed and is never counted as open.

## Rules

`shapes/code-weakness.shacl.ttl` names each rule. `examples/fixtures/code-weakness/` holds one broken
file per rule, and its first line says which rule it breaks.

| Shape | Rule |
|---|---|
| `ScanDetector` | a scan runs at least one detector |
| `RuleIdText` | a detection rule has exactly one identifier |
| `WeaknessId` | a weakness type has exactly one identifier |
| `CweIdForm` | a CWE identifier has no leading zeros |
| `RegionFile` | a code region is in exactly one file |
| `RegionStartLine` | exactly one start line, from 1 |
| `RegionLineOrder` | the end line is not before the start line |
| `FlowSteps` | a code flow has at least two steps |
| `StepIndex` | a step has exactly one index, from 0 |
| `StepRegion` | a step is at exactly one code region |
| `StepIndexUnique` | no two steps of a flow share an index |
| `FingerprintText` | a fingerprint has exactly one text |
| `FingerprintAlgorithm` | a fingerprint names exactly one algorithm |
| `LabelSample` | a label is about exactly one sample |
| `LabelWeaknessType` | a label is about exactly one weakness type |
| `LabelValue` | a label says vulnerable or not, once |
| `CapabilityDetector` | a declared capability is of exactly one detector |
| `CapabilityWeaknessType` | a declared capability names at least one weakness type |
| `SecuritySeverityRange` | a security severity score is from 0 to 10 |

The queries in `queries/code-weakness/` answer the competency questions over
`examples/tier4/weakness-scans.ttl`; `expected.json` holds the answers.

How the queries decide:

- **Same defect (2):** the same file, the same weakness types with at least one, and start lines at
  most 3 apart.
- **Found, missed, flagged though safe (4):** only for weakness types the detector claims, in the
  language it claims them for, on samples one of its scans examined. A finding counts when it is of
  the labelled type and anywhere in the sample; the line is not compared.
- **New, still there, gone (5):** by fingerprint. A finding with no fingerprint is left out.

## Not covered


- The role of a place in a flow: source, sink, sanitizer or required guard.
- Mappings from a weakness type to attack techniques. Two of the source tools disagree on most of
  them, so each mapping needs the name of the source that asserts it.
- Samples that span several files, and matching a finding to a label by line.
- Scan start and end times. `assessment` has no time yet, and several tools record none.
- The gate that passes or fails a build on its findings.
- An importer. Data in SARIF 2.1.0 is the intended input.
