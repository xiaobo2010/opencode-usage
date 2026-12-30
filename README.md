# opencode-usage

Usage and cost reports for [OpenCode](https://opencode.ai), straight from its local SQLite database. Read-only, local-only, no dependencies.

If you have used `ccusage`, this is the same idea for OpenCode: point it at `opencode.db` and get daily, monthly, per-model and per-session tables, or JSON for scripting.

## Install

```sh
# once published on PyPI
uvx opencode-usage
# or
pipx install opencode-usage

# straight from Git
uvx --from git+https://github.com/xiaobo2010/opencode-usage opencode-usage
pipx install git+https://github.com/xiaobo2010/opencode-usage

# from a checkout
git clone https://github.com/xiaobo2010/opencode-usage
cd opencode-usage
uv run opencode-usage summary
```

Requires Python 3.10+ and an OpenCode installation with a local database (`opencode.db`). No third-party packages.

## Usage

```
opencode-usage [COMMAND] [OPTIONS]

Commands
  daily      Per-day sessions, tokens and estimated cost (default)
  monthly    Per-month sessions, tokens and estimated cost
  models     Breakdown by provider/model
  session    Per-session usage, sorted by total tokens (--limit N, default 20, 0 = all)
  summary    Overall totals and top models

Options
  --db PATH           Path to opencode.db (default: $OPENCODE_USAGE_DB, $OPENCODE_DB,
                      or ~/.local/share/opencode/opencode.db)
  --since YYYY-MM-DD  Include sessions created on or after this day
  --until YYYY-MM-DD  Include sessions created on or before this day
  --utc               Group days in UTC instead of local time
  --json              Machine-readable output for every command
  --no-color          Disable ANSI colors
  --version           Print version
```

Options can go before or after the command: `opencode-usage --json daily` and `opencode-usage daily --json` both work.

### `opencode-usage daily`

```text
┌────────────┬──────────┬───────┬────────┬────────┬────────┬───────┐
│ Date       │ Sessions │ Input │ Output │  Cache │  Total │  Cost │
├────────────┼──────────┼───────┼────────┼────────┼────────┼───────┤
│ 2026-12-26 │       12 │  5.2M │ 499.5K │  75.3M │  81.1M │ $1.02 │
│ 2026-12-27 │       25 │  6.0M │   1.0M │ 155.5M │ 162.6M │ $1.68 │
│ 2026-12-28 │       39 │ 10.3M │   1.1M │ 179.4M │ 191.0M │ $2.01 │
│ 2026-12-29 │       36 │ 16.2M │   1.0M │ 194.2M │ 211.6M │ $0.92 │
│ 2026-12-30 │        6 │  1.5M │ 128.2K │  22.5M │  24.2M │ $0.00 │
├────────────┼──────────┼───────┼────────┼────────┼────────┼───────┤
│ Total      │      118 │ 39.1M │   3.7M │ 626.8M │ 670.5M │ $5.62 │
└────────────┴──────────┴───────┴────────┴────────┴────────┴───────┘
```

### `opencode-usage monthly`

```text
┌─────────┬──────────┬────────┬────────┬────────┬────────┬─────────┐
│ Month   │ Sessions │  Input │ Output │  Cache │  Total │    Cost │
├─────────┼──────────┼────────┼────────┼────────┼────────┼─────────┤
│ 2026-08 │      117 │ 459.3M │   2.0M │  45.8M │ 507.3M │   $1.65 │
│ 2026-09 │      127 │  98.1M │   8.6M │ 542.5M │ 650.0M │   $9.23 │
│ 2026-10 │      813 │ 183.6M │  20.5M │  4.42B │  4.64B │  $51.37 │
│ 2026-11 │      760 │ 320.5M │  28.0M │  7.31B │  7.68B │ $135.25 │
│ 2026-12 │      682 │ 321.0M │  28.6M │  6.67B │  7.04B │  $89.16 │
├─────────┼──────────┼────────┼────────┼────────┼────────┼─────────┤
│ Total   │    2,499 │  1.38B │  87.6M │ 19.00B │ 20.51B │ $286.67 │
└─────────┴──────────┴────────┴────────┴────────┴────────┴─────────┘
```

### `opencode-usage models`

```text
┌──────────────────────────┬───────────────────────────┬──────────┬────────┬───────┬─────────┬────────┐
│ Model                    │ Provider                  │ Sessions │ Tokens │ Share │    Cost │ $/sess │
├──────────────────────────┼───────────────────────────┼──────────┼────────┼───────┼─────────┼────────┤
│ deepseek-v4.1-flash      │ opencode-go               │    1,399 │ 11.05B │ 53.9% │ $111.02 │  $0.08 │
│ mimo-v2.6-pro            │ ollama-cloud              │       65 │  1.48B │  7.2% │  $29.66 │  $0.46 │
│ deepseek-v4.1-flash:1214 │ ollama-cloud              │      163 │  1.33B │  6.5% │  $17.48 │  $0.11 │
│ glm-5.3:cloud            │ ollama                    │       39 │  1.03B │  5.0% │   $8.07 │  $0.21 │
│ MiniMax-M3.1-Flash       │ minimax-china-coding-plan │       92 │ 935.8M │  4.6% │  $11.28 │  $0.12 │
│ ...                      │ ...                       │      ... │    ... │   ... │     ... │    ... │
└──────────────────────────┴───────────────────────────┴──────────┴────────┴───────┴─────────┴────────┘
```

Rows are sorted by total tokens. Shares are of total tokens and total cost; `$/sess` is estimated cost per session.

### `opencode-usage session`

```text
┌──────────────────┬──────────────────────┬──────────────┬────────┬────────┐
│ Session          │ Title                │ Agent        │ Tokens │   Cost │
├──────────────────┼──────────────────────┼──────────────┼────────┼────────┤
│ ses_dc3bbd4b9ff… │ The Ultimate Game!   │ orchestrator │ 810.8M │ $10.56 │
│ ses_e64a1b9e5ff… │ 家庭服务面板选型部署 │ orchestrator │ 549.4M │ $31.52 │
│ ses_dc09f7657ff… │ 审查前端并修复体验   │ designer     │ 433.1M │  $6.89 │
└──────────────────┴──────────────────────┴──────────────┴────────┴────────┘

Showing 5 of 2,499 sessions. Use --limit 0 for all.
```

Session titles come from your own database; the tool never sends anything over the network.

### `opencode-usage summary`

```text
┌────────────────┬────────────────────────────────────────────────┐
│ Metric         │ Value                                          │
├────────────────┼────────────────────────────────────────────────┤
│ Period         │ 2026-08-11 → 2026-12-30 (141 days, 126 active) │
│ Sessions       │ 2,499                                          │
│ Total tokens   │ 20.51B (20,511,739,822)                        │
│   Input        │ 1.38B (1,382,567,590)                          │
│   Output       │ 87.6M (87,646,209)                             │
│   Reasoning    │ 44.2M (44,170,359)                             │
│   Cache read   │ 19.00B (18,997,342,938)                        │
│   Cache write  │ 12.7K (12,726)                                 │
│ Estimated cost │ $286.67                                        │
└────────────────┴────────────────────────────────────────────────┘

Top models by tokens:
┌──────────────────────────┬───────────────────────────┬──────────┬────────┬───────┬─────────┐
│ Model                    │ Provider                  │ Sessions │ Tokens │ Share │    Cost │
├──────────────────────────┼───────────────────────────┼──────────┼────────┼───────┼─────────┤
│ deepseek-v4.1-flash      │ opencode-go               │    1,399 │ 11.05B │ 53.9% │ $111.02 │
│ mimo-v2.6-pro            │ ollama-cloud              │       65 │  1.48B │  7.2% │  $29.66 │
│ deepseek-v4.1-flash:1214 │ ollama-cloud              │      163 │  1.33B │  6.5% │  $17.48 │
│ glm-5.3:cloud            │ ollama                    │       39 │  1.03B │  5.0% │   $8.07 │
│ MiniMax-M3.1-Flash       │ minimax-china-coding-plan │       92 │ 935.8M │  4.6% │  $11.28 │
└──────────────────────────┴───────────────────────────┴──────────┴────────┴───────┴─────────┘
```

### JSON

Every command accepts `--json`:

```sh
opencode-usage --json --since 2026-12-29 daily
```

```json
{
  "command": "daily",
  "since": "2026-12-29",
  "until": null,
  "timezone": "local",
  "rows": [
    {
      "date": "2026-12-29",
      "sessions": 36,
      "input": 16175279,
      "output": 1034840,
      "reasoning": 222686,
      "cache_read": 194203837,
      "cache_write": 0,
      "total_tokens": 211636642,
      "cost": 0.9164
    }
  ],
  "totals": { "sessions": 36, "total_tokens": 211636642, "cost": 0.9164, "active_days": 1, "first": "…", "last": "…" }
}
```

`--json` never prints colors or extra notes, so it can be piped straight into `jq`.

## How the numbers are computed

- **Source**: `session_v2` table in `opencode.db` (falls back to the older `session` table if that is all the database has). Opened with SQLite `mode=ro`, so it is safe to run while OpenCode is running and it can never modify your data.
- **Tokens**: `total_tokens = input + output + reasoning + cache_read + cache_write`, summed from the per-session columns.
- **Cost**: whatever OpenCode stored in `session_v2.cost` — its own local estimate, not a re-priced calculation. Models without pricing data may show `$0.00`.
- **Models**: parsed from the JSON `model` column (`providerID` / `id`). Variants such as `high` / `low` are merged into one provider/model row.
- **Dates**: sessions are grouped by `time_created`, in local time by default (`--utc` to switch). `--since` and `--until` are inclusive.
- **Day span**: `Period` shows `last date - first date` in days plus the number of days that actually had sessions.

## Development

```sh
PYTHONPATH=src python3 -m unittest discover -s tests
```

The test suite builds a temporary SQLite database with the relevant `session_v2` columns, so it needs no OpenCode installation and does not touch your real data. The source has no runtime dependencies beyond the standard library.

Project layout:

- `src/opencode_usage/core.py` — read-only database access and aggregations
- `src/opencode_usage/render.py` — token/cost formatting and the terminal table renderer
- `src/opencode_usage/cli.py` — argument parsing and command output
- `tests/` — `unittest` suite and fixture builder

## Limitations

- Read-only: only reports what is already stored in the client database. Servers or sessions that were never recorded locally are not counted.
- Only reads session-level token columns; per-message breakdown is not included.
- Money is an estimate from OpenCode's local pricing table and depends on OpenCode having prices for the model/provider you used.

## License

MIT — see [LICENSE](LICENSE).
