# Fine-tuned against prompted: the text-to-SQL comparison (PW-25)

PW-24 fine-tuned a small model, Qwen2.5-Coder-1.5B, to turn Formula 1 questions into SQL.
This page explains how it is compared with models that were only *prompted*, what the
numbers mean, and how to run the comparison again. The results are summed up just below;
the full pages, written by the code, are [results/test/](../results/test/README.md) and
[results/freeform/](../results/freeform/README.md).

## Results (29 December 2026)

The three GPU systems, on Kaggle at commit `627ed02` (results in
[results/test/](../results/test/README.md) and [results/freeform/](../results/freeform/README.md)).
The fine-tune as `ask_sql` serves it (PW-26) is a fourth row: see
[serving.md](serving.md#packaging-the-model). gpt-oss-120b is still to run.

| | Template test split (2,016) | | Hand-written free-form (120) | |
| --- | --- | --- | --- | --- |
| | strict | on the columns | on the columns | strict |
| **Fine-tuned 1.5B** | **94.2%** (93.1 to 95.1) | 94.2% | **27.5%** (20.3 to 36.1) | 16.7% |
| Same 1.5B, no adapter | 1.5% (1.1 to 2.2) | 1.5% | 0.0% (0.0 to 3.1) | 0.0% |
| 7B, three examples | 31.0% (29.0 to 33.1) | 33.3% | 31.7% (24.0 to 40.5) | 20.8% |

What they say:

- **The adapter is what works.** The same 1.5B model without it scores 1.5% and 0%: it
  invents column names (1,306 of its wrong answers are an unknown column). With it: 94.2%
  and 27.5%, both far beyond chance (exact McNemar, p < 0.001).
- **On familiar question types, the fine-tune is far ahead.** 94.2% against 31.0% for a
  model almost five times its size, with 1,295 questions only the fine-tune got right and
  21 only the 7B did. Judging on the columns barely moves the 7B (31.0% to 33.3%), so
  the gap is not the dataset's column habits: it is the SQL.
- **On new kinds of question, the lead is gone.** Within the test split, the three
  templates the fine-tune never saw: 16.7%, against 99.1% on the templates it trained on;
  the 7B scores 15.8%. On the hand-written set, the fine-tune and the 7B are level
  (27.5% against 31.7%, p = 0.49), with each right where the other is wrong on 14 and 19.
- **Where the fine-tune fails on free questions**, the query usually runs but means
  something else: 42 of its 87 misses have the right shape and wrong values, 16 the
  wrong number of rows. It reaches for a pattern it knows (`dnf` for "disqualified",
  race-control flags to find a winner, one driver's points for a team's).
- **Cost.** At list price, $0.17 a thousand questions for the fine-tune and $0.38 for
  the 7B (T4 time). The latencies (11 s and 7 s at p50) are one question at a time in
  4-bit on a T4, not a serving figure: the served model is measured as `finetuned-gguf`.

- **As served** (a 4-bit GGUF in llama.cpp on a laptop CPU): 86.7% on the template sample
  and 35.8% on the free-form set, the best free-form score measured, at 4.7 s a question
  and no cost. Details in [serving.md](serving.md#packaging-the-model).

In one line: fine-tuning a 1.5B model on one database makes it far better than a 7B
model on the kinds of question it was trained on, and as good as the 7B on questions
people actually type, at under half the cost. The next gain is in the training data:
more varied questions (paraphrases, new templates), measured on the same free-form set.

## The question

Is a 1.5B model fine-tuned on this one database worth it, compared with simply giving a
general model the schema and a few examples? "Worth it" has three parts: is it right more
often, is it fast enough, and what does it cost to run.

## Two question sets

- **The test split** (2,016 questions) comes from the dataset's templates, with four races
  and three templates held out of training. It measures the model on the kind of question
  it was trained on, so its accuracy is in-domain and high.
- **The free-form set** (120 questions, [freeform/](../freeform/README.md)) was written by
  hand, not from the templates: casual wording, circuits and first names, comparisons,
  yes/no and season-wide questions, many of a kind no template asks. It is the better
  guide to how a model copes with what people actually type, and it is judged on the
  columns that answer the question (a driver by code, name or number), with the strict
  result shown too.

Both run through the same commands (`--split test` or `--split freeform`) and every system
answers both.

## What answers

| System | What it is | Why it is here |
| --- | --- | --- |
| `finetuned` | Qwen2.5-Coder-1.5B + the QLoRA adapter from PW-24 | The model under test. |
| `base-1.5b` | The same model, no adapter, the same prompt | Shows exactly what fine-tuning bought: same weights, same prompt, only the adapter differs. |
| `base-7b` | Qwen2.5-Coder-7B, prompted with 3 worked examples | Is a model five times bigger, with a good prompt, as good as a small tuned one? |
| `gpt-oss-120b` | OpenAI's 120B open model on Groq, prompted with 3 worked examples | A strong general model of the kind an app would call over an API. |

## Keeping it fair

- **The same questions.** The 2,016 questions of the test split (four races the model never
  saw in training, Italian, Japanese, Las Vegas and Monaco, and three question templates that
  exist only in the test split) and the 120 free-form questions about the same races.
- **The same instructions and schema.** Every system gets the same system message
  (`pitwall_sql.prompt`): the rules and the full schema. The prompted 7B and gpt-oss also
  get three worked examples (a question and its SQL), taken from the train split, so they
  see the exact form of answer wanted; the fine-tuned model learned that form in training.
- **The same number format on the GPU.** The three local systems load as 4-bit weights
  computing in fp16 on the same T4, exactly as the adapter was trained and evaluated.
- **The same judge.** Every answer and every gold query runs on the same database, and
  an answer counts as right when it returns the gold rows, in any order (execution accuracy).
- **Greedy decoding.** Temperature 0 everywhere, so a rerun gives the same answers.
- **Pinned weights.** Every model and adapter is recorded with its exact commit on the
  Hugging Face Hub in `run.json`, next to the answers.

## The sample, and why

The free Groq tier allows about 200,000 tokens a day for gpt-oss-120b, and each question
costs about 2,300 (the schema is long). The whole split would take three weeks, so the
hosted model answers a **stratified sample of 150 questions**: every mix of category,
difficulty and seen or unseen template keeps its share, and every such group has at least
one question. The sample is fixed by a seed, so it is the same on every machine and every
day. Every other system is scored on the sample as well, so the "On the sample" column
compares like with like; the full split gives the tighter numbers for the local systems.

Running out of tokens is expected: the run stops cleanly, says so, and carries on where it
stopped when you run it again the next day.

## Reading the numbers

- **Execution accuracy, with a range.** "93.1% (91.9% to 94.2%)" means 93.1% were right,
  and the true rate is very likely (95%) in that range: a Wilson score interval. On 150
  questions the range is wide (about ±5 points); on 2,016 it is narrow (about ±1.5).
- **Head to head.** For two systems, the questions both answered are split four ways: both
  right, only the first, only the second, both wrong. Only the questions one system got
  right and the other wrong say which is better; the McNemar test (exact) gives the chance
  of a split that lopsided if the two were equally good. Below 0.05: a real difference.
- **Slices.** The same accuracy by category (results, pace, pit stops...), by difficulty
  and for the three templates never seen in training: where a model generalises, and where
  it only learned the patterns it was shown.
- **Latency.** What one user waits for one question. On the GPU, 32 questions run one at a
  time and are timed; the rest run in batches, which is faster per question but not what a
  user feels. For the hosted model, every request is timed (network included; waiting for a
  rate limit is not).
- **Cost per 1,000 questions, at list price.** Everything here ran free (Kaggle, Groq's free
  tier), so the costs are what the same work would cost on paid infrastructure: GPU time at
  Google Cloud's on-demand T4 price for the local systems, tokens at Groq's list price for
  the hosted one. The prices and where they came from are in `configs/compare.toml`.

## Where each fails

Every wrong answer gets one class, by the first thing that went wrong, so the table reads
as a funnel:

1. **No SQL in the reply**, or **refused before running**: not one read-only SELECT on the
   Pit Wall tables (the same safety check `ask_sql` will use).
2. **The database refused it**: unknown column, unknown table, syntax, GROUP BY, types,
   timeout, too many rows.
3. **It ran, but the rows are wrong**: a different number of columns, no rows, a different
   number of rows, or the same shape with different values. For these, a comparison of the
   answer's structure with the gold query (tables, filters, aggregation, grouping, ordering)
   says where they part.

The report shows each system's most common failures with the question, the gold SQL, the
system's SQL and the database's message.

## Running it

The three GPU systems are the comparison PW-25 needs: the fine-tuned model against two
prompted baselines, on every test question. They run in one Kaggle session. The hosted
model is an extra row that fills in over a few days of the free tier; the report scores
whatever answers exist and marks a system that has not finished as incomplete, so it never
holds the rest up.

**0. Verify the free-form set, once** (a minute, on your laptop). `DATABASE_URL` in `.env`,
then `uv run poe freeform verify`: every gold query runs on the database, and the set is
pinned. Read `freeform/REVIEW.md`. Commit `data/freeform.jsonl`, `freeform/REVIEW.md` and
`configs/compare.toml` before the Kaggle run, so the tagged code it clones has the set.

**1. The GPU systems, on Kaggle** (about 2.5 hours, free). Open
[notebooks/kaggle-compare.ipynb](../notebooks/kaggle-compare.ipynb) on Kaggle with the
same secrets as the training notebook (`HF_TOKEN` with write access, `GITHUB_TOKEN`) and
*Save & Run All*. Each system's answers go to your adapter's Hub repo (`eval/test/`) as soon
as it finishes; if the session stops, run it again and it carries on.

**2. The report, on your laptop.** `HF_TOKEN` and `DATABASE_URL` (the read-only login) in
`.env`, and the train extra for the Hub client (`uv sync --extra train`), then:

```bash
uv run poe compare fetch && uv run poe compare report                                   # results/test/
uv run poe compare --split freeform fetch && uv run poe compare --split freeform report # results/freeform/
```

Commit `results/` (the answers, the outcomes, `report.json` and `README.md` of each set).

**3. Publish, and tag release R3.** The results and a comparison section in the model card
go to the Hub:

```bash
uv run poe compare publish && uv run poe compare --split freeform publish   # stays private
uv run poe compare --split freeform publish --public                       # and goes public
```

The card gets a section per set and a *Limits and terms* section: what the two numbers
mean, the data's terms (OpenF1, non-commercial) and that the project is unofficial.

**Later: the hosted model.** `GROQ_API_KEY` in `.env`, then once a day until it says done:

```bash
uv run poe compare predict --system gpt-oss-120b
```

It shares the Groq quota with the agent. When it is done, run `report` and `publish` again
and commit the updated `results/test/`: the new row and its head-to-head appear, and the
card's section is replaced.

## What it does not show

- **One database, one schema.** The fine-tuned model knows this schema; on another it
  would need training again. The prompted models need only a new prompt.
- **Template questions.** The test split comes from templates with real data, phrased several
  ways; its accuracy is in-domain. The free-form set is the counterweight, but at 120
  questions its intervals are wider (about ±7 points near 80%).
- **A sample for the hosted model.** Its accuracy has a wider range; read it with the range.
