# Digital production and music production

What factories and forges for digital products share, and the first domain built on it other than
games: making albums.

- `ontologies/tier2/digital-production.ttl`, prefix `dprod:`, imports `software-development`.
- `ontologies/tier3/music/music-production.ttl`, prefix `mprod:`, imports `digital-production`.
- `game-production` now hangs its factory, line, station, tool, run and persona role from `dprod:`.

## Competency questions

Written before the classes.

1. Which persona staffs each station, and what kind of duty is it?
2. Which stations does nobody check?
3. Which stations check which, and does a failed check stop the work?
4. Which instruments did a track ask for that no blind listener named?
5. Where do two listeners disagree about the same sound?
6. Which takes are kept but in no master?

Questions 1 to 3 are in `queries/digital-production/`, 4 to 6 in `queries/music-production/`.

## Terms every factory shares

| Class | Parent | What it is |
|---|---|---|
| `dprod:Factory` | `sd:PipelineDefinition` | The plan for producing one kind of digital product. |
| `dprod:Forge` | `dprod:Factory` | A factory each run of which takes one source and outputs one finished product. |
| `dprod:ProductionLine` | `sd:PipelineDefinition` | The stations that yield one family of artifacts. |
| `dprod:Station`, `dprod:Gate` | Prescriptive ICE | One step; a gate is a check whose failure stops what follows. |
| `dprod:ProductSource` | Prescriptive ICE | Everything decided about one product; other files are generated from it. |
| `dprod:VariationProfile` | Prescriptive ICE | What one variety shares (a genre, an era), so a new variety is data. |
| `dprod:ProductionTool` | `sd:Software` | What a station is bound to. |
| `dprod:Take` | `ia:InformationAsset` | One kept output of a generator for one part of a product. |
| `dprod:ProductionRun`, `dprod:StationExecution` | process | Carrying out the plan, and one step of it. |
| `dprod:PersonaSpecification` | Prescriptive ICE | The written mandate, authority and limits of a persona. |
| `dprod:PersonaRole` | role | What a person or agent has while working under it. |
| `dprod:PersonaArchetype` | Descriptive ICE | A kind of duty that recurs in every factory. |

## The seven archetypes

| Archetype | Duty | Game factory persona | Music forge persona |
|---|---|---|---|
| `owner` | decides what is worth making; gives approvals that commit money or cannot be undone | manager | label owner |
| `director` | decides what the product is and whether the result is good enough | designer | producer |
| `supervisor` | decides what runs next; holds gates and budget; records | foreman | session manager |
| `maker` | produces one part at a station | (the bound agent or tool) | tunesmith, art maker, mastering engineer |
| `inspector` | checks what someone else made, against what was asked for | inspector | blind listener |
| `analyst` | finds what recurs and proposes, without deciding | analyst | none yet |
| `toolmaker` | keeps the tools working; turns repeated effort into tools | machinist | luthier |

The game column is a reading of game-factory-foreman's six personas and is not asserted as axioms.

## Rules

`shapes/digital-production.shacl.ttl`:

- a factory has a line, and a line has a station;
- a persona specification has exactly one archetype;
- a gate says what it checks;
- **no station is staffed by a persona whose own work it checks**;
- warning: a station staffed by a maker that no station checks.

`shapes/music-production.shacl.ttl`:

- an album has a track, a track has a tune, a take is of one tune, a master has a take;
- a listening report is on one sound and says whether the listener was told what was asked for;
- warning: a track asks for an instrument that no blind report on its master names.

## Using it

- **A report is what a listener heard, not what is there.** Two reports can disagree. That is why an
  instrument that was not heard is a warning: a person decides by ear.
- **A specification is not a role.** The first is text that can be loaded as a prompt; the second is
  what its bearer has. The specific music personas are individuals, so another forge can use them
  or name its own.
- **A maker need not be a persona.** Bind a station with `dprod:boundTo` when software alone does it.
- **Only ports, reports and register records are still game terms.** `gprod:Port` and the
  `gprod:RegisterRecord` classes do not depend on games, but no second domain has data for them yet.
  Move them when one does. Until then `flx:hasPort` and `flx:atStation` still lead to `gprod:Station`.

## The shared format

The bridge used to say that a factory in the `flx/1` format *is* a game factory. The format's core
terms are neutral, so `flx:Factory`, `flx:Line`, `flx:Station`, `flx:Run`, `fm:PersonaRole` and the
properties `flx:hasLine`, `flx:hasStation` and `flx:boundTo` now align with `dprod:`. Data that must be
known as a game factory says `gprod:GameFactory` itself.
