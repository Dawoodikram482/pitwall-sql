# 6. Serving ask_sql: the fine-tune on llama.cpp first, Groq second, layered guards

- **Status:** Accepted
- **Date:** 2026-12-29

## Context

PW-26 turns the text-to-SQL work into a tool: the MCP server's `ask_sql` answers questions
the fixed tools do not cover. Its SQL is written by a model and runs on the real database
because someone typed a question. The constraints:

- **Free and runnable on a laptop** (8 GB of memory, no usable GPU).
- **The fine-tune has to be the model in use**, or PW-23 to PW-25 are a benchmark only.
- **The free Groq quota is shared** with the strategist, so `ask_sql` must not depend on it.
- **Safe with an untrusted question**, including one written to talk the model into a write.

## Decision

**A backend chain over one API.** llama.cpp's `llama-server` and Groq both speak the
OpenAI chat API, so a backend is a URL, a model name and a prompt. The fine-tune (as a
4-bit GGUF in `llama-server`, on the CPU) is tried first, gpt-oss-120b on Groq second.
Each gets one try; a failure to reach, no SQL, a refused query or a database error passes
the question on. The order is a setting (`ASK_BACKENDS`).

**llama.cpp with the prompt cache.** A merged, `Q4_K_M` GGUF is about 1 GB and runs in
about 1.5 GB of memory. The schema prompt (about 1,150 tokens) dominates the work on a
CPU; it is identical for every question and comes first, so with one server slot and
`cache_prompt` each question reads only its own words.

**The generation, the guard and the database access in one service** (pitwall-sql's
`POST /ask`). The MCP server forwards the question and never runs generated SQL itself.
The guard that serves is the one the comparison used, plus serving-only rules.

**Layers, none trusted alone.** Input cleaning; SQL extraction (first statement only);
the shared safety check plus the serving guard; a `READ ONLY` transaction that is always
rolled back, with a statement timeout and a row cap; and a login that cannot write, which
the service checks before it answers.

**Measured as served.** Quantizing changes the weights, so the GGUF is a comparison system
of its own (`finetuned-gguf`), scored by the same report on the CPU that serves it.

## Measured

On the laptop it serves from: 4.7 s median a question with the cache warm (14.2 s cold).
The served GGUF scores 86.7% on the template sample and 35.8% on the free-form set,
against 94.0% and 27.5% for the same fine-tune in NF4 on a GPU and 34.0% and 31.7% for the
prompted 7B (docs/serving.md). The first-place backend is the best measured on free
questions.

## Consequences

- The first answer after a start is slow (the cache is cold); later ones read a few dozen
  tokens. One slot means one question at a time, enough for one strategist and a demo; a
  public demo needs a queue or more slots (PW-27, PW-29).
- When the local model fails a question, Groq gets it: answers stay available, at the cost
  of the shared quota, and every answer says which backend wrote it.
- Two copies of the guard would drift, so there is one, in pitwall-sql; the MCP server
  depends on the service, not on the code.
- The served model's accuracy is its own number; the card and the docs quote both.
- PW-27 can host the same `llama-server` on a CPU Hugging Face Space unchanged.
