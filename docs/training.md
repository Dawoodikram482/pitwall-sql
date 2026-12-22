# Running a fine-tune

A run is one config file in `configs/` and one command:

```bash
python -m pitwall_sql.train --config configs/qwen2.5-coder-1.5b-qlora.toml
```

It checks the data against the config, creates (or resumes) the Hugging Face model repo,
trains, writes SQL for the validation split, scores it, and uploads the adapter with its
model card, `manifest.json` and `eval/` results. Locally everything is in
`runs/<run name>/model` (or `--output`).

| Variable | Needed | What for |
| --- | --- | --- |
| `HF_TOKEN` | Yes, unless `--no-push` | A Hugging Face token with write access; the repo is `<your user>/<hub.repo>`, private |
| `DATABASE_URL` | No | A Pit Wall database, read-only login; adds execution accuracy to the validation scores |

## On Kaggle (free T4)

1. Merge the release and let the release workflow tag it (`v0.2.1`).
2. On Kaggle, *Create > New Notebook > File > Import Notebook*, and upload
   `notebooks/kaggle-train.ipynb`.
3. *Settings*: Accelerator **GPU T4 x2**, Internet **on** (phone verification is needed
   once for both).
4. *Add-ons > Secrets*, then tick each for this notebook:
   - `HF_TOKEN`: huggingface.co > Settings > Access Tokens > a **Write** token.
   - `GITHUB_TOKEN`: github.com > Settings > Developer settings > Fine-grained tokens:
     only the `pitwall-sql` repository, *Contents: Read-only*, short expiry.
   - `PITWALL_DATABASE_URL` (optional): the Neon `pitwall_reader` connection string.
5. *Save Version > Save & Run All (Commit)*. It runs in the background, about four and a
   half hours.
   The log is under the version's *Logs*; the adapter and results under *Output*, and on
   huggingface.co.

If the session stops (quota, the 12-hour limit), run the notebook again: it resumes from
the last checkpoint on the Hub. Runs of the same config always go to the same repo; to
train something different, add a new config with its own `run.name` and `hub.repo`.

## On any CUDA machine (a GCP VM later)

```bash
git clone https://github.com/<you>/pitwall-sql && cd pitwall-sql
git checkout v0.2.1
uv sync --locked --extra train       # torch and the training stack at the locked versions
export HF_TOKEN=...                  # never commit it
uv run poe train --config configs/qwen2.5-coder-1.5b-qlora.toml
```

The locked torch needs a recent NVIDIA driver; if the machine's driver is older, use an
image whose torch matches it and install `requirements/kaggle.txt` instead, as Kaggle does.

## Without a GPU

```bash
uv sync --extra train
uv run poe smoke     # a tiny model, the full pipeline, a few seconds
```

## Changing a run

- **Hyperparameters or base model:** copy the config, change `run.name` and `hub.repo`,
  edit. The fingerprint changes, so results stay attributable.
- **Rebuilt dataset:** run `uv run poe pin-data` and commit the configs with the data; a
  run refuses data whose fingerprint differs from its config, so this is always on purpose.
- **Library versions:** `uv lock --upgrade-package <name>`, then
  `uv run poe kaggle-requirements` (CI fails until the file matches the lock).
- **Prompt wording:** edit `pitwall_sql.prompt` and bump `PROMPT_VERSION`; every model
  trained before needs the old prompt.
