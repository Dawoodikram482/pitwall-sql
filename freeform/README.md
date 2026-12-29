# The free-form questions

120 questions about Formula 1 races, with their gold SQL, written for this project by hand
rather than generated from the dataset's templates. They exist for one reason: the
template test split measures a fine-tuned model on the kind of question it was trained on,
and that number is always high. These are the kind of question people actually type.

- `questions.toml`: the questions and their gold SQL (the source; edit this).
- `REVIEW.md`: every question with its reading, SQL and answer on the real database,
  written by `verify` for a person to check.
- `../data/freeform.jsonl`: the verified set the comparison reads, written by `verify`.

## What is in it

| Category | Questions | | Difficulty | Questions |
| --- | --- | --- | --- | --- |
| results | 20 | | easy | 33 |
| grid | 10 | | medium | 53 |
| pace | 20 | | hard | 34 |
| pit stops | 14 | | | |
| tyres | 14 | | | |
| safety cars | 8 | | | |
| flags | 6 | | | |
| weather | 8 | | | |
| season | 20 | | | |

The wording is deliberately unlike the templates': lower-case and casual ("how many times
did hamilton stop at monaco 2025"), circuits and cities instead of race names (Monza,
Suzuka, Vegas: 52 questions), first names ("Max", "lewis"), yes/no questions, comparisons
("Norris vs Piastri, best lap each"), combined conditions ("scored points despite starting
outside the top ten"), rankings, ties, percentages and season-wide questions. None is a
template's phrasing (a test checks it), and many ask things no template asks: half
distance, team-mate battles, consistency, stops under the safety car, the hottest race of
a season.

The races are the four held out of training in every season (Monaco, Italian, Japanese
and Las Vegas Grands Prix, 2023 to 2026), plus whole seasons, so no question is about a
race the model saw in training.

## How the gold answers were written

- **The fewest columns that answer the question.** "Who won?" is answered by the driver;
  "who, and how many laps?" by two columns. Ordering is in the SQL, so the rows are
  deterministic, but the judge does not need them in order.
- **Open words are read once, in writing.** Where a question could mean more than one
  thing, `note` says how it was read: "dropped out" means a DNF, "one stop" means exactly
  two stints, "half distance" is the race's last lap divided by two, rounded down. A
  reviewer who disagrees changes the note and the SQL, not the judge.
- **The conventions of the schema.** Race results come from the Race session; times stay
  in seconds unless the question asks otherwise; "safety car" means the full safety car
  unless the question also says VSC.
- **Frozen before any model answered.** The set was written and checked before any system's
  answers existed, so it is not tuned to make one look good. A change after the runs
  belongs in the CHANGELOG, with the reason.
- **Checked on the full data once, then fixed.** The first `verify` on the full database
  found seven gold queries with no usable answer there (a race where nobody lost more than
  five places, stationary times missing for one race, a first stint missing after a lap-one
  red flag, and so on). Those seven were rewritten to ask something the data can answer,
  still before any model had answered.

## How it is judged

A free question can be answered correctly in more than one shape, so the judge is looser
on form, not on content:

- **Columns, not every column.** An answer is right if its columns, in some order, include
  the gold columns with exactly the gold rows. "VER, 25 points" answers "who won?".
- **A driver by any name.** For a question whose answer names drivers, `verify` also stores
  the gold query naming them by full name and by car number, and any of the three matches.
- **Strict too.** The report also shows the strict result (no extra columns), so nobody has
  to take the looser judge on trust.

The rows themselves must match exactly: the same people, numbers and values.

## Verifying it

Every gold query must run on the real database, read-only, and give a usable answer: not
empty, not all NULL, not longer than the dataset's limit. With `DATABASE_URL` in `.env`
(the read-only login is enough):

```bash
uv run poe freeform verify
```

It writes `data/freeform.jsonl` and `REVIEW.md` and, when every question passes, pins the
set's fingerprint in `configs/compare.toml`, so the comparison refuses an unverified or
edited set. A question that fails is listed with the reason; fix it in `questions.toml` and
run `verify` again. Then read `REVIEW.md`: is each question something a fan would ask, and
is the answer what they would mean?
