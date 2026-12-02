# HOWTO

This document explains how to drive the simulator, how to check it against the reference output and
how to regenerate every number and figure in the report.

Run all commands **from the project root**, because every script resolves its input files
(`resources.csv`, `requests_*.csv`) relative to the current working directory.

## 1. Install

The only requirement is UV, a python package and virtual environment manager.

On Linux or MacOS, execute the following command to install uv.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

On Windows, execute the following command to install uv.

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

## 2. Runs

### simulator.py

simulator.py is where you can run a standard simulation on specific input files.

```
uv run simulator.py --trace <trace.csv> --capacity <size> --policy <policy> [--resources <catalog.csv>] [--hit-latency <ms>]
```

Command line arguments are listed below.

| Option | Alias | Required | Default | Description |
|---|---|---|---|---|
| `--trace` | `-t` | yes | — | Request-trace CSV. |
| `--capacity` | `-c` | yes | — | Cache capacity. Accepts a raw byte count or a unit suffix: `102400`, `100KB`, `100KiB`, `5MB`, `5MiB`, `1GB`, `1GiB`. Case-insensitive; **1 KB = 1 KiB = 1024 bytes**. |
| `--policy` | `-p` | yes | — | `FIFO`, `LRU`, `LFU`, `RANDOM` (the *Monkey* control baseline) or `AGINGLFU` (custom). Case-insensitive. |
| `--resources` | | no | `resources.csv` | Resource catalog. |
| `--hit-latency` | | no | `5` | Cache-hit latency in milliseconds. |

See `uv run simulator.py -h` for more information.

### experiment.py

experiment.py is for run simulation on all required inputs, cache settings and policies.

```bash
uv run experiment.py
```

The output is stored in `experiments.csv`, with record-styled structured simulation performance,
including per-client performance and overall metrics (if client_id is empty).