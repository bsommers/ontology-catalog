# The bar

A new tier 3 module has to meet nine items. A module is held to them when its entry in
`catalog.json` has `"bar": true`. That is so for `code-weakness`, `control-assurance` and
`scholarly`. Older modules are not held to them.

`ocat check` fails on a finding for a held module. Each finding names the item, the module and the
file. `ocat bar [MODULE]` prints every item for every tier 3 module, or for one. It exits 1 only when
a held module has an item that is not met.

## The items

1. Three to five competency questions are written before any class.
2. Every class has one label and one definition, and reaches `bfo:entity`.
3. It uses only terms from modules it imports. External terms are reused or mapped, not copied.
4. `ocat check` passes, and HermiT finds no unsatisfiable class.
5. At least one SHACL rule, with a clean example that passes and a broken one that fails for that
   rule.
6. Each question has a SPARQL query with an expected answer.
7. Tier 4 examples hold no real host names, credentials or people.

With an OntoLogic companion (a `logic/<module>/` folder), also:

8. `policy.logic` declares classes generated from the Turtle, using their real IRIs and disjointness.
9. It passes `--solve` with Z3 and CVC5, and a deliberately conflicting version fails.

Start small: 10 to 20 classes, enough to answer the questions. A module with fewer than 5 or more
than 20 named classes gets a notice. The notice does not fail the check.

## What is checked and what is not

| Item | `ocat check` fails when | A person or another command must check |
|---|---|---|
| 1 | `docs/<module>.md` has no "Competency questions" section, or it does not have 3 to 5 numbered questions | that the questions were written before the classes (the files cannot show it) |
| 2 | a class lacks exactly one English label and definition (`documented`), has a second label or definition in another language or none, or does not reach `bfo:entity` (`grounded`) | that the labels and definitions are good |
| 3 | the module imports a term it may not (`tiers`, `declared`), describes a term outside its namespace, builds on an unknown vocabulary, or its shapes use a term that is not imported or not declared | terms named only inside the text of a SPARQL rule or query |
| 4 | any check fails | `ocat reason` for HermiT (needs Java) |
| 5 | there is no named rule, a rule has no broken example, a broken example names no rule, no example uses the module, or that example does not conform | that each broken example fails for its rule (`tests/test_<module>.py`) |
| 6 | a question does not have exactly one `cq<number>-*.rq` file, a query has no expected answer, or an expected answer has no query | that each query gives its answer (`tests/test_<module>.py`) |
| 7 | the module's examples or broken examples hold a web address outside the allowed list, an email address outside `example.org`, an IPv4 address outside the documentation and loopback ranges, or what looks like a credential | that no name is a real person, and host names written without `http://` or `https://` |
| 8 | the generated declarations are stale, a `.logic` file uses an undeclared name, or `policy.logic` does not import the declarations | that the policy says what was meant |
| 9 | `results.txt` lacks a result for a `.logic` file with Z3 or CVC5, records the wrong exit code, or there is no `conflict-*.logic` file | running the solvers, and that `results.txt` is from the current files |

The allowed web addresses are those of `example.org` and its subdomains, `example.com`,
`example.net`, loopback and documentation IP addresses, the catalog's own base address, the
namespaces in `catalog.json`, `www.w3.org`, `purl.obolibrary.org`, `purl.org/dc` and the Common Core
Ontologies.

The module's tier 4 examples are the files in `examples/tier4/` that use its namespace.
