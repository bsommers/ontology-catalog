# Scholarly

Works that can be cited, the reading lists that hold them, what points to what, and what each
statement rests on.

## Competency questions

Written before the classes. The module is done when data using it can answer each one.

1. Which works are on a topic or a narrower one, and by what method was each assigned?
2. For one work, which notes report on it or point to it, with which relation and on what basis?
3. Which works that are not notes have no identifier in any scheme, and what is their web address?
4. Which works are on more than one reading list, and what status and priority does each list give?
5. Which statements cite no work, or a work that is not declared checked?

Not asked: which paper cites which. No input seen so far has a citation list that was checked
against the paper.

## Terms

Module `ontologies/tier3/scholarly/scholarly.ttl`, prefix `sch:`. It imports `information-asset`.

| Class | Parent | What it is |
|---|---|---|
| `sch:Work` | ICE | Writing or other content that can be cited, whatever carries it. |
| `sch:Note` | `sch:Work`, Descriptive ICE | A work written to summarise or connect other works. |
| `sch:Statement` | Descriptive ICE | One sentence or claim made in a work. |
| `sch:WorkKind` | Descriptive ICE | `paper`, `preprint`, `technicalPaper`, `policyDocument`, `webArticle`, `softwareRepository`, `book`. Open. |
| `sch:ScholarlyIdentifier` | CCO Non-Name Identifier | A string that designates one work within a scheme. |
| `sch:IdentifierScheme` | CCO `ont00000398` | `doi`, `arxiv`, `isbn`, `openreview`, `iacrEprint`. Open. |
| `sch:AuthorCredit` | Descriptive ICE | A work names an author at a position, as written. |
| `sch:ReadingList` | Descriptive ICE | Works put together for reading. |
| `sch:Topic` | Descriptive ICE | A subject under which works are filed. Data also types it `skos:Concept`. |
| `sch:TopicAssignment` | Descriptive ICE | A work was filed under a topic, and by what method. |
| `sch:WorkLink` | Descriptive ICE | One work points to another, with relation and basis. |
| `sch:LinkRelation` | Descriptive ICE | Exactly `cites`, `reportsOn`, `relatedTo`. |
| `sch:LinkBasis` | Descriptive ICE | Exactly `referenceList`, `asserted`, `generated`. |
| `sch:ReadingRecord` | Descriptive ICE | One reader's status and priority for a work on a list. |
| `sch:ReadingStatus` | Descriptive ICE | Exactly `toRead`, `reading`, `read`, `archived`. |

Properties: `listsWork`, `hasIdentifier`, `inScheme`, `hasKind`, `creditFor`, `creditedAgent`,
`linkFrom`, `linkTo`, `hasLinkRelation`, `hasLinkBasis`, `assignedWork`, `assignedTopic`, `recordOf`,
`onList`, `reader`, `hasReadingStatus`, `citesSource`, `creditedName`, `creditPosition`, `andOthers`,
`publicationDate`, `webAddress`, `assignmentMethod` (`keyword` or `curator`), `priority` (`high`,
`medium` or `low`), `declaredChecked`. Reused: `ia:hasPart` (a work has statements),
`ia:identifierText`, `skos:broader` and `skos:related` between topics.

## Using it

- **A work is the content.** It is not its PDF, its web address or a copy. A preprint and its
  published version are two works, linked by `relatedTo`.
- **Files, licence and version.** A work whose files you hold can also be typed `ia:InformationAsset`.
  Then use `ia:hasFile`, `ia:hasLicense` and `ia:hasVersion`.
- **A title is `rdfs:label`.**
- **An identifier is in one written form.** A DOI is in lower case. An ISBN has no hyphens or
  spaces. An arXiv identifier has no version. `IdentifierUnique` compares the exact text.
- **A date is a plain string** written `YYYY`, `YYYY-MM` or `YYYY-MM-DD`. The rule checks this written
  form only, so `2026-02-30` passes. The reasoner does not accept
  `xsd:date`, `xsd:gYear` or `xsd:gYearMonth`, so the property has no range.
- **A citation is a link** with relation `cites` and basis `referenceList`. There is no direct
  "cites" property. Anything only asserted is `relatedTo`.
- **A credit is not a person.** Use `creditedAgent` only when someone has resolved the name.
- **A verified source** is `declaredChecked true`. It is a flag someone set, not a verdict: it has no
  evidence, assessor or date.

## Rules

Shapes are in `shapes/scholarly.shacl.ttl`. Each rule has one broken example in
`examples/fixtures/scholarly/`.

Errors: `WorkLabel`, `WorkKindOne`, `PublicationDateForm`, `IdentifierSchemeOne`, `IdentifierTextOne`,
`IdentifierForm`, `IdentifierUnique`, `CreditWork`, `CreditName`, `CreditPosition`,
`CreditPositionUnique`, `LinkSource`, `LinkTarget`, `LinkRelationOne`, `LinkBasisOne`, `CitationBasis`,
`AssignmentWork`, `AssignmentTopic`, `AssignmentMethod`, `RecordWork`, `RecordList`, `RecordStatus`,
`RecordPriority`.

Warnings:

| Rule | Warns when |
|---|---|
| `NoIdentifier` | A work that is not a note has no identifier. |
| `NoCredit` | A work names no author. |
| `WeakCredit` | A name is one word, or others follow it unnamed ("et al."). |
| `DateMatchesArxiv` | The publication month differs from the month in the arXiv identifier. |
| `LaterTarget` | A citation or asserted link between two works that are not notes points to a later work. If one date is a year alone, years are compared. |
| `UncitedStatement` | A statement cites no work. |
| `UncheckedSource` | A cited work is declared not checked. |

## Queries

`queries/scholarly/` holds one query for each question, with the answers on the invented example
`examples/tier4/reading-shelf.ttl` in `expected.json`.

## Converting a reading collection

    ocat convert-reading corpus.json --taxonomy taxonomy.json --base https://example.org/shelf/ \
        --out shelf.ttl --validate

A corpus file is `{"documents": [...]}`. Each document has `doc_id`, `title` and `doc_type`
(`academic_paper`, `technical_paper`, `technical_article` or `note`). It may have `authors`,
`identifiers`, `url`, `published_date`, `relations` (`relation_type`, `target_doc_id`),
`reading_status` and `priority`. A taxonomy file is `{"taxonomy_categories": [...]}`. Each category
has `path`, `label`, `parent_path` and `document_ids`.

Several corpus files can be given. Then give `--taxonomy` once for each, in the same order, or not at
all. Each corpus file becomes one reading list.

What it does:

- Refuses the file when it is not what is described above. It then writes nothing.
- Takes the version off an arXiv identifier and keeps it in a web address.
- Reads a DOI from a web address only when the host is `doi.org` or `dx.doi.org` and the path is
  the DOI. It counts the DOIs read this way. It also counts the addresses of other hosts that hold
  what looks like a DOI.
- Writes a DOI in one form, wherever it was read: trimmed, in lower case and with no trailing slash.
- Writes an ISBN without hyphens or spaces.
- Writes an ISBN only on a work whose kind is book. An ISBN of any other work names the volume. It
  is left out, counted and never used to merge. No `doc_type` above is a book, so today every ISBN
  is left out.
- Makes records of two files one work only when they share an identifier and the titles agree.
  Titles are compared without regard to case, runs of white space or one final full stop. All other
  punctuation counts. It never merges records without an identifier.
- Counts the identifiers that are on more than one of the works it writes, and how many works that
  involves. This covers records of one file and of different files alike.
- Keeps the first title, author list, date and kind of a merged work. It counts where kind, date or
  authors disagree. Titles that differ only in the ways above are not counted.
- Writes `REPORTS_ON` as `reportsOn` and `CITES` as `relatedTo`, both with basis `asserted`.
- Writes each author string as one name, as written. It never splits one at a comma. A string that
  holds "et al", "et al.", "et. al." or "and others" as separate words, in any case, also gets
  `andOthers`. "etal" is not recognised.
- Writes topic assignments with method `keyword`.
- Never writes abstracts, chunk text, notes or tags. It makes no person or organization.
- Counts what it leaves out in comment lines at the top.

`--validate` writes nothing when a rule is broken. Warnings do not count. To keep output that breaks a
rule, run without it and then run `ocat validate`.

It does not make a guide note into a second reading list, and it never writes the basis `generated`.
No field says plainly which notes are guides or were made by a program.

## Trial on real data

Tried on two real corpora of 55 and 336 documents. No real record is in this repository.

| | First | Second | Both together |
|---|---|---|---|
| Works that are not notes | 42 | 320 | 356 |
| Notes | 13 | 16 | 29 |
| Identifiers | 35 | 188 | 217 |
| Author credits | 171 | 360 | 524 |
| Links | 127 | 338 | 465 |
| Topic assignments | 438 | 1560 | 1964 |
| Reading records | 55 | 336 | 391 |
| Conforms | no | yes | no |
| `IdentifierUnique` results | 2 | 0 | 2 |
| `NoIdentifier` | 6 | 132 | 138 |
| `NoCredit` | 6 | 0 | 6 |
| `WeakCredit` | 9 | 226 | 228 |
| `DateMatchesArxiv` | 4 | 0 | 4 |
| `LaterTarget` | 13 | 0 | 13 |

The two `IdentifierUnique` results are one pair in the first corpus: one arXiv identifier on two
different works. Two ISBNs are left out, as their works are not books. No DOI is read from an
address. Four addresses of the second corpus hold what looks like a DOI on another host. Together,
six records merge and six works are on both lists.

## Not covered

- Passages of a work, comparisons of a statement with prior art, and levels of overlap.
- Versions of a work.
- Mappings to CiTO, FaBiO, BIBO, Dublin Core and schema.org. Their term IRIs have not been checked.
  This is a next step.
- Which paper cites which. It needs reference lists read from the papers.
- Guide notes as reading lists.
