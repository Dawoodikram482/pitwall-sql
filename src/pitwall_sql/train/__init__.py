"""QLoRA fine-tuning of a small open model on the Pit Wall text-to-SQL dataset (PW-24).

Everything a run depends on is in one TOML file under ``configs/``: the base model and
its exact revision, the quantisation, the LoRA adapter, the training settings, the seed
and the fingerprints of the data. ``python -m pitwall_sql.train --config <file>`` runs
the same way on Kaggle, on a GCP VM or, with the smoke config, on a laptop CPU.

Only :mod:`pitwall_sql.train.hf` and the command line import torch and Transformers;
the configuration, data, manifest and model card modules are plain Python, so they are
tested everywhere.
"""
