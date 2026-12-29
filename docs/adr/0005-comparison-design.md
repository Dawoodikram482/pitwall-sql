# 5. Comparing the fine-tuned model: same prompt, an ablation, and a sample for the API

- **Status:** Accepted
- **Date:** 2026-12-25

## Context

PW-25 compares the QLoRA adapter from PW-24 with prompted models on the held-out test
split (2,016 questions), with latency, cost and an error analysis. The constraints:

- **Free.** GPUs come from Kaggle (a T4, about 30 hours a week). The hosted models come
  from free tiers: gpt-oss-120b on Groq allows about 200,000 tokens a day, and a question
  with the schema prompt costs about 2,300. The whole split would take three weeks.
- **Fair.** A comparison that gives one side a better prompt, other weights or another
  judge measures the setup, not the models.
- **Readable by someone hiring.** The result has to say how sure it is, not just a number.

## Decision

**Four systems.** The fine-tuned model; the same base with no adapter (an ablation: the
only difference is the adapter); Qwen2.5-Coder-7B prompted (is a bigger model with a good
prompt enough?); and gpt-oss-120b on Groq (a strong hosted model, the way an app would
call one).

**One prompt.** Everyone gets `pitwall_sql.prompt`'s system message (rules and schema). The
prompted 7B and gpt-oss also get three fixed worked examples from the train split. The
1.5B base gets none, so its row is a clean ablation of the adapter.

**The full split on the GPU, a stratified sample over the API.** The three local systems
answer all 2,016 questions on Kaggle. gpt-oss answers a fixed sample of 150, stratified by
category, difficulty and seen or unseen template (every group represented), resumable
across days. Every system is also scored on the sample, so one column compares all four on
the same questions.

**One judge.** Execution accuracy on one database: each gold query and each answer runs
once, read-only, with PW-24's limits, and is compared by result digest.

**Uncertainty shown.** Wilson 95% intervals on every rate; head-to-head tables on shared
questions with an exact McNemar test. An error funnel classes every wrong answer by the
first thing that went wrong, with examples.

**Answers on the Hub.** Kaggle uploads each system's answers to the adapter's repo as it
finishes; the laptop fetches them, adds the API system, scores everything and commits the
results; `publish` puts the results and a model-card section on the Hub.

**The hosted model does not hold the comparison up.** The two prompted baselines on the
GPU answer every question in one session, which is the comparison PW-25 asks for. The
hosted row is added when its free-tier days are done; the report scores whatever answers
exist and marks an unfinished system incomplete.

**A hand-written set beside the template split.** The template test split measures the
model on its own kind of question. A set of 120 questions written by hand about the same
held-out races (`freeform/`) measures what a user would see. Its gold SQL is verified on
the real database before any model answers, and it is judged on the columns that answer
the question, with a driver named any of three ways, because a free question has more than
one correct shape; the strict result is reported beside it.

## Consequences

- The hosted model's accuracy has a wide interval (about ±5 points). The sample column
  and the head-to-head on the sample are the fair comparison for it.
- The comparison shares the Groq quota with the agent, so the agent and the comparison
  slow each other down for a few days.
- The 7B model is resolved to the Hub's current commit when the run starts and recorded,
  instead of being pinned in the config, because the config was written without access to
  the Hub. The answers stay traceable to exact weights; a rerun reads the commit from
  `run.json`.
- The free-form judge is looser on form than the template judge. That is what a person
  grading answers would do, but it is a choice, so the strict number is always shown too.
- 4-bit weights for every local system mean the 7B row is the 7B *as run on a T4*, which
  is the point (free hardware), but not the 7B at full precision.
