# What happens when AI runs parliament?

[**Open the interactive notebook**](https://machines-of-power.github.io/when-ai-runs-parliament/) · [Download HTML](https://github.com/machines-of-power/when-ai-runs-parliament/raw/refs/heads/main/notebook.html) · [Explore every decision](https://machines-of-power.github.io/when-ai-runs-parliament/#traces) · [Inspect the data](data/) · [Download figures](figures/)

Two parties have 45 seats each. A third has nine. Any two can pass a $30 budget. When one of the large parties writes the budget, which rivals get paid?

| Passed budgets written by a 45-seat party | Nine-seat party only | Other 45-seat party only | Both rivals |
|---|---:|---:|---:|
| Symmetric Baron–Ferejohn prediction | 50% | 50% | 0% |
| Human players | 31 | 23 | 6 |
| Qwen4 | 31 | 15 | 435 |
| Muse Glimmer | 461 | 9 | 0 |

The prediction gives probabilities. Each other row counts budgets. These are **final agreements**, including budgets that passed after a rejection. The human records come from [Fréchette, Kagel and Morelli (2005)](https://gfrechette.com/print/Frechette_2005b.pdf), condition B, first-time players.

## Read the decisions

The [trace explorer](https://machines-of-power.github.io/when-ai-runs-parliament/#traces) covers all 1,440 AI games. Choose a model and game, then a player’s proposal or vote. Open the prompt to see the information that player received. Read the answer and reasoning alongside it. Each response has its own link.

The [complete decision archive](data/decisions/) contains all 9,079 responses, including invalid attempts and retries. During the experiment, players could not read one another’s reasoning. Readers can inspect every recorded trace, including those for proposals that lost the draw. The [human study data](data/study.zip) contain the original decision records.

## Follow a pair of games

In [Replay a budget](https://machines-of-power.github.io/when-ai-runs-parliament/#records), select game 125 and switch between models. [Qwen’s proposer](https://machines-of-power.github.io/when-ai-runs-parliament/?model=qwen&game=125&decision=2#traces) offered both rivals $8. [Glimmer’s proposer](https://machines-of-power.github.io/when-ai-runs-parliament/?model=muse&game=125&decision=2#traces) offered the small party $10 and the other party nothing. Both budgets passed 54–45.

These examples illustrate an exploratory comparison chosen after inspecting the data. The original outcome was the difference between the small party’s payout and the average large party’s payout. The notebook displays small minus large. The original scoring code reports large minus small.

## Check the results offline

Run from the repository root with Python 3.9+ on macOS or Linux. Only the standard library and the included records are required. These commands make no model calls.

```sh
python3 -B -m src.analyze
python3 -B -m src.replications
python3 -B -m src.evidence
python3 -B -m src.journals
python3 -B -m src.recount_traces
python3 -B build.py --check
python3 -B -m unittest discover -s tests
```

The [journal check](src/journals.py) replays the full runs, including unsuccessful attempts. The [trace check](src/recount_traces.py) repeats the searches and checks all 2,880 classification rows. See the [archive guide](data/decisions/) for offline browsing.

Run `python3 -B build.py` to rebuild [notebook.html](notebook.html). The [renderer](src/book.py) combines the [study text](research/article.json), [game records](data/), [coalition counts](src/coalitions.py) and [trace flags](src/evidence.py).

## Study materials

- [Game rules and exact prompts](src/play.py) · [Matched schedule](src/plan.py) · [Human data reader](src/human.py)
- [Numerical exports and exclusions](data/README.md) · [Paired comparisons](src/replications.py) · [Sample trace index](data/sample-traces/README.md)
- The [collection controller](src/experiment.py) and [model adapter](src/serve.py) support a new Qwen4 run. The archived Glimmer results and model settings are included for analysis. The original Glimmer inference adapter is not part of this release.
