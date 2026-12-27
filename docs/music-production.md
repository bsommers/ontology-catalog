# Music production

Making albums in a factory: the design it works from, the genre it follows, the takes and masters it yields, what
listeners report, and the personas involved. Factories, stations and archetypes in general are in
[digital-production.md](digital-production.md).

- `ontologies/tier3/music/music-production.ttl`, prefix `mprod:`, imports `digital-production`.

## Competency questions

Written before the classes. The queries are in `queries/music-production/`.

1. Which instruments did a track ask for that no blind listener named?
2. Where do two listeners disagree about the same sound?
3. Which takes are kept but in no master?

## Rules

`shapes/music-production.shacl.ttl`:

- an album has a track, a track has a tune, a take is of one tune, a master has a take;
- a listening report is on one sound and says whether the listener was told what was asked for;
- warning: a track asks for an instrument that no blind report on its master names.

## Using it

- **A report is what a listener heard, not what is there.** Two reports can disagree. That is why an
  instrument that was not heard is a warning: a person decides by ear.
