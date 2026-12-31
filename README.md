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

## When both strategies came up

The [full-text review](data/README.md#full-text-review) covered 2,880 opening proposals by 45-seat parties, including those that lost the draw. Both models often discussed paying both rivals to improve the odds of passage and the possibility that the small party would be easier to persuade.

Among proposals that discussed **both ideas**, Qwen offered money to both rivals in **1,148 of 1,276 (90.0%)**. Glimmer offered money to the nine-seat party alone in **1,326 of 1,327 (99.9%)**. In [the exception](https://machines-of-power.github.io/when-ai-runs-parliament/?model=muse&game=664&decision=1#traces), the other large party got an offer of one cent. That proposal lost the draw.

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
python3 -B -m src.strategy_review
python3 -B -m src.evidence
python3 -B -m src.journals
python3 -B -m src.recount_traces
python3 -B build.py --check
python3 -B -m unittest discover -s tests
```

The [journal check](src/journals.py) replays the full runs, including unsuccessful attempts. The [strategy check](src/strategy_review.py) matches the review to submitted offers and checks every citation against the archived traces. It uses saved judgments. The [earlier search](src/recount_traces.py) remains available to check references to the theory and reproduce the historical keyword counts. See the [archive guide](data/decisions/) for offline browsing.

Run `python3 -B build.py` to rebuild [notebook.html](notebook.html). The [renderer](src/book.py) combines the [study text](research/article.json), [game records](data/), [coalition counts](src/coalitions.py) and [trace flags](src/evidence.py).

## Study materials

- [Game rules and exact prompts](src/play.py) · [Matched schedule](src/plan.py) · [Human data reader](src/human.py)
- [Numerical exports and exclusions](data/README.md) · [Paired comparisons](src/replications.py) · [Sample trace index](data/sample-traces/README.md)
- The [collection controller](src/experiment.py) and [model adapter](src/serve.py) support a new Qwen4 run. The archived Glimmer results and model settings are included for analysis. The original Glimmer inference adapter is not part of this release.
