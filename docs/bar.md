# The bar

A new tier 3 module has to meet nine items. A module is held to them when its entry in
`catalog.json` has `"bar": true`. That is so for `agent-capability`, `code-weakness`,
`control-assurance`, `message-routing`, `music-production` and
`scholarly`. Older modules are not held to them.

`ocat check` fails on a finding for a held module. Each finding names the item, the module and the
file. `ocat bar [MODULE]` prints every item for every tier 3 module, or for one. It exits 1 when a
held module has an item that is not met. It also exits 1 when a module or shapes file does not parse,
even one that belongs to another module. Then it prints those findings and no items. A finding
elsewhere in the catalog is otherwise only counted. `ocat bar --deep [MODULE]` also validates every
broken example against all the shapes of the catalog, not only the module's own. That is slow, so `ocat check` and plain `ocat bar` do not do it.

## Fields in catalog.json

| Field | Value | Meaning |
|---|---|---|
| `bar` | true or false | The module is held to the bar. Only a tier 3 module can be. |
| `logic` | true or false | The module has a logic companion in `logic/<module>/`. A folder with no `.logic` file is then a finding. |
| `bar_hosts` | list of host names | More hosts that the module's examples may name, such as `["schema.org"]`. A host matches exactly, not its subdomains. |

A missing field, `null` and `0` mean false. Any other value of `bar` or `logic` that is not a JSON
boolean is an error. Any other field of the wrong type is an error that names the field.

## The items

1. Three to five competency questions are written before any class.
2. Every class has one label and one definition, and reaches `bfo:entity`.
3. It uses only terms from modules it imports. External terms are reused or mapped, not copied.
4. `ocat check` passes, and HermiT finds no unsatisfiable class.
5. At least one SHACL rule, with a clean example that passes and a broken one that fails for that
   rule.
6. Each question has a SPARQL query with an expected answer.
7. Tier 4 examples hold no real host names, credentials or people.

With an OntoLogic companion, also the two items below. A module has one when it says `"logic": true`
or its `logic/<module>/` folder holds at least one `.logic` file. A folder with only other files, such
as a README, is not a companion and is not judged.

8. `policy.logic` declares classes generated from the Turtle, using their real IRIs and disjointness.
9. It passes `--solve` with Z3 and CVC5, and a deliberately conflicting version fails.

Start small: 10 to 20 classes, enough to answer the questions. A module with fewer than 5 or more
than 20 named classes gets a notice. The notice does not fail the check.

## What is checked and what is not

A file that the bar reads and that cannot be read, is not UTF-8 or does not parse is a finding that
names the file. Every query of a held module is parsed as SPARQL and is not run. A module or shapes
file that does not parse stops every other check, and so does one with an `rdf:rest` list that loops
back on itself. A `catalog.json` that does not parse stops the command with an error.

A text file that starts with a byte order mark gets one finding that says to remove it, and no other
finding.

| Item | `ocat check` fails when | `ocat bar --deep` adds | A person or another command must check |
|---|---|---|---|
| 1 | `docs/<module>.md` has no list of 3 to 5 questions in the form below, the numbers are not 1, 2, 3 in order, or a question has fewer than three words | nothing | that the questions were written before the classes (the files cannot show it), and that they are good questions |
| 2 | a class lacks exactly one English label and definition (`documented`), has a second label or definition in another language or none, or does not reach `bfo:entity` (`grounded`) | nothing | that the labels and definitions are good |
| 3 | the `tiers` or `declared` check reports the module, an IRI in the ontology or shapes files is not allowed (see below), the module describes a term outside its namespace, a shapes file uses a term that is declared nowhere, or a class has the label of an imported term | nothing | terms named only in the text of a SPARQL rule or query. A copy under a different label cannot be found from files. A property with the label of an imported term gets a notice only |
| 4 | any check fails | nothing | `ocat reason` for HermiT (needs Java) |
| 5 | there is no rule, a rule has no broken example, a broken example names no rule, is not valid Turtle or holds no triple, the folder of broken examples cannot be read, no example uses the module, or that example does not conform | a broken example that breaks no rule, does not break the rule it names, or also breaks another rule | without `--deep`: that each broken example fails for its rule |
| 6 | a question does not have exactly one `cq<number>-*.rq` file, a query is not a `SELECT` or `ASK` query that parses, a query has no expected answer, an expected answer has no query or the wrong kind, or there are no questions | nothing | that each query gives its answer (`tests/test_<module>.py`) |
| 7 | an example or broken example holds what the patterns below match | nothing | that no name is a real person, and that there is no secret or host name the patterns miss. A person still reads the examples |
| 8 | a companion has no `.logic` file, a `.logic` file is empty or holds only comments, has unbalanced parentheses, an unterminated string or a malformed form, the declarations are stale, a name is undeclared, or `policy.logic` does not import the declarations | nothing | that the policy says what was meant |
| 9 | `results.txt` lacks a result for a `.logic` file with Z3 or CVC5, records the wrong exit code or one that is not 1 to 3 digits, or there is no `conflict-*.logic` file | nothing | running the solvers. `results.txt` is written by hand, so it may be stale |

Item 4 of `ocat bar` counts only the findings about the module: its ontology, shapes, examples,
broken examples, queries, docs and logic files, and the files of the modules it imports. It says how
many other findings the catalog has.

`ocat logic MODULE --check` also stops at a broken `.logic` file, names it and exits 1. A file that
holds only comments has no form, so it is broken too.

## Item 1: the form of the question list

```markdown
## Competency questions

1. Which works are on a topic?
2) Which notes are about a work?
3. Which works have no identifier?
```

The heading is at level 2, 3 or 4. Its case does not matter, and it may end with a colon. A question
is a line that starts with a number and then `.` or `)`, indented by at most three spaces. The list
ends with the section. HTML comments and code fences are ignored. A fence closes only on a line of
the same character that is at least as long as its opener. A `<!--` inside a code span is only text.

## Item 3: copies

A class or property of the module is compared with the terms of the modules it imports. Both sides
use `rdfs:label` and `skos:prefLabel`. Case is ignored, and every run of characters that are not
letters or digits counts as one space. Individuals are not compared. An individual such as a kind of
work may properly share a common word.

## Item 3: which IRIs are allowed

Every IRI in the module's ontology and shapes files is judged: subject, predicate, object and
datatype, also inside blank nodes and lists. It must be one of these:

- in the module's own namespace, or in `shapes/<name>#` under the catalog's base for its own shapes
  file `shapes/<name>.shacl.ttl`
- in the namespace of a module it imports, directly or through imports, or that module's ontology IRI
- in RDF, RDFS, OWL, XSD, SKOS, Dublin Core terms or SHACL
- `https://www.apache.org/licenses/LICENSE-2.0`

## Item 5: what a rule is

A rule is a named shape (an IRI) in the module's shapes files that carries a constraint of its own:
a constraint such as `sh:minCount`, `sh:class`, `sh:not` or `sh:sparql`. A shape that is used only
inside another one, by `sh:node`, `sh:not`, `sh:and`, `sh:or`, `sh:xone` or
`sh:qualifiedValueShape`, is not a rule. `sh:property` alone does not make its owner a rule.

Each broken example is in `examples/fixtures/<module>/` and starts with `# breaks: <RuleName>`. A
rule with severity `sh:Warning` leaves its broken example conforming. `--deep` accepts that.

The module's tier 4 examples are the files in `examples/tier4/` that use its namespace.

## Item 6: expected answers

`expected.json` maps the query file name, without `.rq`, to its answer. For a `SELECT` query the
answer is a list of rows, and each row is a list. An empty list means "no rows" and is allowed. For
an `ASK` query the answer is `true` or `false`.

## Item 7: what is matched

This is a pattern check with the rules below. **It can miss a secret**, and it cannot tell whether a
name is real. A person still reads the examples.

### Addresses

Any `scheme://` address is read. It ends at the first character that is not printable ASCII.
Punctuation and `-` at its end are left out.

- a `user:password@` part is always a finding, and so is a backslash in the authority
- a `%` in the host part is a finding, and so is a host that runs on into a letter or digit that is
  not ASCII
- the host must be `example.com`, `example.net`, `example.org` or below one of them; end in
  `.example`, `.test`, `.invalid` or `.localhost`; be `localhost`, a loopback address or a
  documentation address; be the host of the catalog's base, of a standard vocabulary or of a
  namespace of an imported module; or be listed in `bar_hosts`
- a `bar_hosts` entry matches that host exactly, not its subdomains. The reserved example names and
  their subdomains are always allowed
- `doi.org` is not allowed by default, because a real DOI points at real people's work

A host name written without a scheme is not seen.

An email address must be at `example.org` or below it. This includes `mailto:`. Percent-encoding is
undone once before this check, so `jane%40corp.io` is found.

An IPv4 address must be in `192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24` or `127.0.0.0/8`. A
four-part version number such as `1.2.3.4` reads as an address. An IPv6 address must be in
`2001:db8::/32` or be `::1`.

### Credentials

The key words are `password`, `passwd`, `pwd`, `passphrase`, `secret`, `token`, `api key`,
`access key`, `secret key`, `private key` and `credential`. The parts of a name may be joined by a
space, `_`, `-` or camel case, in any letter case. A key word may be plural or part of a longer name,
such as `AWS_SECRET_ACCESS_KEY`.

A value is looked for after a key word, anywhere in a line, also inside JSON. The key word must be
followed by `:` or `=`, or by a space when it is a `--flag`. The same rule applies to a literal on a
property whose local name contains a key word, such as `ex:apiKey`.

The value is reported only if it looks like a secret. It has no white space and at least 6
characters. It holds a letter and also a digit or symbol, or it has 20 characters or more.
Punctuation at its end does not count. A placeholder is not reported: `<...>`, `${...}`, `{{...}}`,
`xxx...`, `***`, `changeme`, `example` or `REDACTED`, in any letter case.

| Line | Outcome |
|---|---|
| `password = hunter2 for the db` | reported |
| `mysql --password=hunter2 -h db` | reported |
| `password: required` | not reported: letters only |
| `tokens: 4096` | not reported: fewer than 6 characters |

A key word and its value on two lines are missed.

Also reported, whatever the rule above says:

- an `Authorization:` header with a value
- an AWS access key id, a GitHub token prefix, a JSON web token, or a private key header
- a run of 32 or more hexadecimal or base64 characters shortly after one of the key words
