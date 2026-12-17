# What a model may cost

Every command that sends something to the model of `LOGBOOK_DREAM_ENDPOINT` runs under a **ceiling**: an
amount in US dollars that one run may spend. No run goes past it, and a run with no ceiling does not
start. Beside it you may set a **7-day ceiling**: what all runs together may spend in any 7 days.

The commands that call a model:

| Command | What it sends |
|---|---|
| `dream day DAY` | one day ([the dream](dream.md)) |
| `dream journey`, `dream week`, `dream month`, `dream chapter` | one journey, week, month or chapter |
| `dream person NAME` | what passed between you and one person ([the relationship reader](relationship.md#dream-person)) |
| `dream --catch-up` | every day, call, week, journey, month and chapter that needs it; the 06:00 close runs it |
| `transcript synthesize ID` or `--day DAY` | one call, or each call of a day ([the synthesis](transcript-synthesis.md)) |
| `people ask NAME QUESTION` | one question about one person |
| `promises --judge --engine endpoint` | one commitment and the sentences around it, per candidate ([judging with your cloud model](promises.md#judging-with-your-cloud-model)) |
| `serve`: *Dream the day so far* | today, from the Day page |

`doctor --packet` sends one six-word probe ("Reply with the single word ready."), nothing of the
record; it is not under the ceiling. `promises --judge --engine local` and the labs' `transcribe`,
`describe` and `speakers` run their models on this machine and send nothing anywhere.

## Setting it

The ceiling and the prices live in `policy/spend.json`, a setting you edit like every other policy
file. The first run that needs it writes it like this, with no ceiling and no prices:

```json
{
  "ceiling_usd": null,
  "ceiling_7_days_usd": null,
  "reply_tokens": 2000,
  "prices": {}
}
```

Fill in two things, and a third if you want it:

- **`ceiling_usd`**: what one run may spend, in US dollars, for example `"ceiling_usd": 5`.
- **`ceiling_7_days_usd`** (optional): what all runs together may spend in the last 7 days (7 times 24
  hours back from now), counted from `state/spend.jsonl`. `null` means no 7-day limit. A run that finds
  it reached refuses before it reads anything, and says when it frees up; a call that would pass it is
  held, and the run stops, exactly as at the run's ceiling.
- **`prices`**: what your model costs, in US dollars per million tokens, under the model's name as
  the endpoint knows it (the name in `LOGBOOK_DREAM_MODEL`, or the `model` of the policy entry). Copy
  the numbers from your provider's price page:

```json
{
  "ceiling_usd": 5,
  "ceiling_7_days_usd": 20,
  "reply_tokens": 2000,
  "prices": {
    "my-cloud-model": {"input_usd_per_million": 0.15, "output_usd_per_million": 0.60},
    "qwen2.5-7b-instruct": {"input_usd_per_million": 0, "output_usd_per_million": 0}
  }
}
```

A model on your own machine costs nothing: price it at 0. A model with no price is refused before
anything is read, because a cost that cannot be counted cannot be held under a ceiling.

`reply_tokens` is how long a reply is assumed to be before it has come (2,000 tokens). It is used for
the estimate and for the check before each call; change it when your replies run longer or shorter.

`--ceiling USD` on any of the commands above is the ceiling for that one run instead:

```sh
logbook dream --catch-up --days 30 --ceiling 20
```

## Before a long run: `--dry-run`

`--dry-run` sends nothing. It goes through the run as far as each call, counts it, and prints how many
calls the run would make, the tokens it estimates for them and what they would cost:

```sh
logbook dream --catch-up --days 365 --dry-run
```

```
dry run: 212 calls would be made, about 1,483,000 tokens out and 424,000 back ('reply_tokens' 2,000 a reply), about 0.48 USD; within the 5.00 USD ceiling; nothing was sent
```

It works before you have set a ceiling or a price (it then says so instead of a cost), so you can use
it to decide what to set. Under `dream --catch-up`, a week, journey, month or chapter that waits on
the drafts this same run would make is not counted: those drafts are not made in a dry run. Run the
estimate again after the days are dreamed.

Before this version, `--dry-run` on `dream` and `transcript synthesize` asked the model and wrote
nothing. That is now `--no-write`, and it runs under the ceiling like any other run.

## At the ceiling

Before each call the run estimates what the call will cost (what it sends, counted on the high side,
plus `reply_tokens` for the reply). When that would take the run past its ceiling, nothing is sent and
the run stops. Everything it did before is kept. It prints what it spent, what is left, and the command
that goes on:

```
2026-06-10  dreamed   #5440 · no draft yet · 6 segments
2026-06-11  left      held at the ceiling of 5.00 USD: this call is estimated at 0.02 USD and 0.01 USD is left; nothing was sent
stopped at the ceiling: this call is estimated at 0.02 USD and 0.01 USD is left; nothing was sent
spent: 212 calls, 1,480,112 tokens out, 401,930 back, 4.99 USD of a 5.00 USD ceiling
left: 1 call not sent; what was done is kept
to continue: logbook dream --catch-up --days 365
```

The command exits 3. Running the same command again goes on where it stopped: what was dreamed is
unchanged and is not sent again.

One limit: the reply is counted when it comes. A reply much longer than `reply_tokens` can take the
last call of a run past the ceiling by that difference. The run then says `over by …`, and so does its
count line (`over_usd`).

## Which models your runs use

The model is the `model` of the `dream` entry in `policy/crossing.json` when the entry names one (and of
the `relationship` entry, for `dream person` and `people ask`, and of the `promise_judge` entry, for
`promises --judge`); otherwise `LOGBOOK_DREAM_MODEL`. The
06:00 run reads `LOGBOOK_DREAM_MODEL` from `~/.config/logbook/sync.env`. Three ways to see it:

- `logbook doctor`: the `spend` line names each model and whether it has a price.
- `logbook dream --catch-up --dry-run`: the estimate ends with `model …`.
- `state/spend.jsonl`: every run's line lists the models it called.

## When a run is refused

A run refused for want of a ceiling, a price or room under the 7-day ceiling adds a line to
`state/spend.jsonl` with `refused` and the reason in a few plain words. So you hear of it the same day:

- **Today** shows one line under the date when the morning's `dream --catch-up` was refused or stopped
  at a ceiling in the last 24 hours, with the reason.
- **`logbook doctor`** warns, in plain words, when no ceiling is set, when a model your runs use has no
  price, when the 7-day ceiling is reached, and when the morning's dream was refused in the last 7 days.
  The schedule runs `doctor` four times a day, and a warning is what sends you its message.

## What was spent

Each run that sent something, was stopped or was refused adds one line to `state/spend.jsonl` in the record
folder: the command, the models, the calls, the tokens sent and received, the cost, the ceiling, and
how many calls were held. The tokens are the endpoint's own count (`usage`) when it gives one;
otherwise the run's estimate, marked `"estimated": true`. The line names no day and holds nothing of
the record. It is bookkeeping, like the rest of `state/`: never in the chain, never in a backup.

A refused run's line has no cost and is not counted as a run. `logbook doctor` sums it:

```
spend      last 7 days: 7 runs, 31 calls, 0.12 USD (dream --catch-up 0.11 USD, people ask 0.01 USD) · last 30 days: … · ceiling 5.00 USD a run
```

It warns as said above.
