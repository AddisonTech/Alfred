# Memory format

Plain Markdown, so any model and any person can read it.

```
memory/index.md          what is in each file, one line each
memory/*.md              permanent memory, approved by the person
daily/2026-03-02/*.md    one log per assistant per day, added to and never rewritten
pending/*.md             one proposed memory per file, waiting on a yes or no
pending/declined.md      what was turned down, one line each
```

## A memory record

```
### 2026-03-02-claude-01 Greenhouse panels are polycarbonate
- type: decision
- status: confirmed
- created: 2026-03-02
- verified: 2026-03-02
- source: Sam, in chat on 2026-03-02
```

The ID is the date, the assistant that wrote it and a number. It never changes and is never used twice.

| Field | Meaning |
| --- | --- |
| type | `fact`, `preference`, `decision`, `plan`, `goal`, `lesson` or `inference` |
| status | `proposed`, `confirmed`, `disputed`, `superseded` or `expired` |
| created | the day the record was written |
| verified | the last day the person confirmed it. Needed once it is confirmed |
| source | whose words, or which document or commit |
| review | the day to check it again. Needed for an inference, 90 days out at most |
| supersedes | the ID of the record this one replaces |
| date | the day the record is about, if it has one. The app counts down to it |

A `fact` is true now or has a settled date. A `plan` is meant to happen and could move. A `goal` is
where they want to end up. Never state a plan or a goal as if it has happened.

Put any detail in a sentence or two under the fields.

## A daily log

```
# 2026-03-02, claude

## Done
## Decided
## Still open
## Next
```

Leave out a heading that has nothing under it. Keep decisions close to the person's own words.

## Checking it

`python scripts/check_memory.py PATH_TO_MEMORY_REPO`
