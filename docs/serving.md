# Serving: `POST /ask` and the `ask_sql` tool (PW-26)

The fixed MCP tools answer what a strategist usually asks. `ask_sql` answers the rest
("who led the most laps at Monaco this season?") by having a model write one SQL query.
That query runs on a real database because a stranger typed a question, so the design is
layered: the model is never trusted, and every layer below it holds even if the one above
fails.

```text
question ─▶ clean ─▶ model writes SQL ─▶ extract ─▶ guard ─▶ read-only run ─▶ rows
             │        (finetuned, then groq)          │          │
             │                                        │          └ READ ONLY transaction, always rolled back,
             │                                        │            statement timeout, row cap, long cells cut,
             │                                        │            a login that cannot write (checked first)
             │                                        └ one SELECT on the Pit Wall tables, no system functions,
             │                                          nothing that reveals the server, at least one Pit Wall table
             └ under 500 characters, no control characters
```

## The backend chain

Two models, both over the OpenAI-compatible chat API, tried in order (`ASK_BACKENDS`):

| Backend | Model | Prompt | Why it is there |
| --- | --- | --- | --- |
| `finetuned` | the PW-24 fine-tune as a 4-bit GGUF in `llama-server`, on the CPU | the exact prompt it was trained on | private, free, and it is the model this project built |
| `groq` | gpt-oss-120b on Groq | the same prompt with the three worked examples PW-25 used | fast and strong, but it shares the free quota with the strategist |

A backend's try passes to the next one when it cannot be reached (down, timing out, rate
limited; a writer never waits out a 429), gives no SQL, gives SQL the guard refuses, or
gives SQL the database rejects (an unknown column, a timeout). An empty result is an
answer. When the database itself is down the chain stops, because no model can help. The
reply always lists every attempt, with its outcome and tokens, so a wrong answer can be
traced.

## The prompt cache

The system message (instructions and the whole schema) is about 1,150 tokens and the same
for every question; a question is 15 to 40. On a laptop CPU, reading those 1,150 tokens
takes most of the time a 1.5B model needs. `llama-server` keeps the processed prompt of its slot
in memory and, with `cache_prompt`, reuses the longest prefix a new request shares with it.
The system message always comes first, so every question after the first reads only its
own words. One slot (`-np 1`) keeps one cache warm; the service sends one question at a
time. Each attempt reports `cached_tokens` (llama.cpp's `timings.cache_n`), and the CPU
smoke test checks that the second question reuses more than 90% of the prompt.

Measured on the 8 GB Windows laptop it runs on (Docker, four threads): the first question
after a start read all 1,150 prompt tokens and took 14.2 s; asked again, 1,149 came from
the cache and it took 5.4 s. Over the 270 comparison questions, each a new question on a
warm cache, the median was 4.7 s and the 95th percentile 6.6 s.

## The guard

`pitwall_sql.safety.check` is the shared layer: the dataset and the comparison judge use
it too, so a query the comparison counted as safe is safe here. `pitwall_sql.guard` adds
rules that only matter when anyone can ask:

- at least one Pit Wall table must be read (`SELECT version()` and `SELECT 1` are refused);
- functions sqlglot does not know are refused unless they are on a short list of harmless
  PostgreSQL ones; the 11,425 gold queries use none at all;
- `current_user`, `version()`, `current_database()` and the like, and the time and memory
  burners `repeat` and `generate_series`, are refused;
- queries over 4,000 characters are refused.

A test runs every gold query through the guard, so it cannot start refusing correct SQL
unnoticed, and another runs over forty injection attempts: stacked statements behind
comments, writable CTEs, `COPY ... TO PROGRAM`, `SET`, system catalogs, `pg_read_file`,
`dblink`, `pg_sleep`. A model that writes `SELECT ...; DROP TABLE laps` never even
produces the second statement: the extractor stops at the first semicolon.

The guard is not the last word. The query runs in a `READ ONLY` transaction that is
always rolled back, with a statement timeout, and the service refuses to answer at all if
its login may insert, update, delete or truncate a Pit Wall table, so the right login
(`pitwall_reader`) is required, not recommended.

## Packaging the model

`python -m pitwall_sql.gguf build` (`notebooks/kaggle-gguf.ipynb` on a free CPU session):

1. merges the adapter into the fp16 base (`merge_and_unload`);
2. converts it with llama.cpp's `convert_hf_to_gguf.py` (tokenizer and chat template
   inside the file);
3. quantizes it to `Q4_K_M` with `llama-quantize` (about 1 GB);
4. uploads it to `pitwall-sql-qwen2.5-coder-1.5b-gguf` (private) with a card and a
   `gguf.json` manifest: base and adapter revisions, prompt version, llama.cpp release and
   the file's SHA-256.

Quantizing changes the weights, so the PW-25 accuracy (measured in 4-bit NF4 on a GPU)
does not carry over by itself. The `finetuned-gguf` comparison system measures the served
file on the machine it runs on, with the prompt cache, through the same report:

| | Template sample (150) | Hand-written free-form (120) |
| --- | --- | --- |
| Fine-tuned 1.5B, NF4 on a T4 (PW-25) | 94.0% | 27.5% |
| **Served: Q4_K_M GGUF in llama.cpp, CPU** | **86.7%** (80.3 to 91.2) | **35.8%** (27.8 to 44.7) |
| Qwen2.5-Coder-7B, three examples | 34.0% | 31.7% |

The served model loses ground on the templates (11 questions only the GPU run got right,
none the other way; p = 0.001) and gains it on free questions (11 against 1; p = 0.006).
Why is not measured; the two runs differ in more than the quantization (the adapter
merged into fp16 weights before quantizing, against an unmerged adapter on NF4 weights,
and a different runtime). Against the 7B it is far ahead on the templates (82 to 3) and
level on free questions (20 to 15, p = 0.5). As served, then, the fine-tune is the
strongest model measured on the questions people actually type, which is why it is
tried first.

## Running it

In `pitwall-ingest`, the compose stack runs `llm` (llama-server), `sql` (this service) and
the MCP server wired to it. Once:

1. Run `notebooks/kaggle-gguf.ipynb` on Kaggle (CPU, Internet on, `HF_TOKEN` with write
   access, `GITHUB_TOKEN`).
2. In `pitwall-sql/.env`: `DATABASE_URL` as the read-only login, `GROQ_API_KEY` (for the
   fallback).
3. In `pitwall-ingest/.env`: `PITWALL_GGUF_REPO=<you>/pitwall-sql-qwen2.5-coder-1.5b-gguf`
   and `PITWALL_HF_TOKEN` (a *read* token).
4. `docker compose up -d --build`. The first start downloads the model (watch
   `docker compose logs -f llm`); until it is up, Groq answers.

Try it:

```bash
curl -s localhost:8090/ask -H 'content-type: application/json' \
  -d '{"question": "Who led the most laps at Monaco in 2025?"}'
```

Measure the served model (accuracy, latency with the cache, on your CPU):

```bash
uv run poe compare predict --system finetuned-gguf                      # the test sample (150)
uv run poe compare --split freeform predict --system finetuned-gguf     # all 120
uv run poe compare report && uv run poe compare --split freeform report
```

Without Docker: `llama-server -hf <you>/pitwall-sql-qwen2.5-coder-1.5b-gguf:Q4_K_M --port
8081 -np 1 -c 4096 --jinja`, then `uv run poe run` in this repo.

## Settings

| Variable | Default | |
| --- | --- | --- |
| `DATABASE_URL` | | the read-only login |
| `ASK_BACKENDS` | `finetuned,groq` | the order; leave one out to switch it off |
| `LLAMA_URL` | `http://127.0.0.1:8081/v1` | compose sets `http://llm:8080/v1` |
| `LLAMA_TIMEOUT_S` | 60 | |
| `GROQ_API_KEY` | | without it the Groq backend is left out |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | |
| `ASK_STATEMENT_TIMEOUT_MS` | 5000 | |
| `ASK_MAX_ROWS` | 100 | more rows come back as `truncated: true` |
| `ASK_API_TOKEN` | | when set, `POST /ask` needs `Authorization: Bearer <token>` |
| `ASK_REQUIRE_READ_ONLY_LOGIN` | true | only the tests turn it off |
