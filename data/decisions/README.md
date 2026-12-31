# Every proposal, vote and reasoning trace

[Open the trace explorer](https://machines-of-power.github.io/when-ai-runs-parliament/#traces) · [Download the repository with all games](https://github.com/machines-of-power/when-ai-runs-parliament/archive/refs/heads/main.zip) · [File checksums](SHA256SUMS)

During play, each AI player received its own instructions. All three players saw the selected proposal. They could not see one another’s reasoning or the other unselected proposals. The records here let readers inspect what each player saw and how it responded.

| Model | Games | Decisions requested | Recorded responses | Retries | Invalid responses | Agreements |
|---|---:|---:|---:|---:|---:|---:|
| [Qwen4](qwen/) | 720 | 4,338 | 4,513 | 175 | 179 | 716 |
| [Muse Glimmer](muse/) | 720 | 4,566 | 4,566 | 0 | 0 | 720 |
| Total | 1,440 | 8,904 | 9,079 | 175 | 179 | 1,436 |

Every response has a recorded reasoning trace. A decision is one proposal or ballot requested from a player in one round. Each response to that request is an attempt. Qwen returned two proposals that did not sum to $30 and 177 votes that failed the one-word rule. Four ballots used all three attempts without a valid answer. Those games have no final agreement.

## Start with a game

- Compare [Qwen’s opening proposal in game 125](https://machines-of-power.github.io/when-ai-runs-parliament/?model=qwen&game=125&decision=2#traces) with [Glimmer’s](https://machines-of-power.github.io/when-ai-runs-parliament/?model=muse&game=125&decision=2#traces). Select another player to read a proposal that never went to a vote.
- Read the [third attempt at a ballot in Qwen game 96](https://machines-of-power.github.io/when-ai-runs-parliament/?model=qwen&game=96&decision=8#traces). The explorer shows the response and the parser’s reason for rejecting it.
- Follow [Glimmer game 306](https://machines-of-power.github.io/when-ai-runs-parliament/?model=muse&game=306#traces) into its second round.

Select **Link to this decision** to share an attempt. The explorer orders responses by round, then proposals before votes, then player and attempt. Its decision number counts from one within that game.

## Read the original records

The [Qwen](qwen/) and [Glimmer](muse/) folders each contain numbered files from `001.jsonl.gz` to `720.jsonl.gz`. Decompress any file with gzip. Each line is an original JSON response record. The files preserve the stored order within each game. Sort by `seq` within the run to restore the original order across games.

| Field | Meaning |
|---|---|
| `run_id`, `game_id`, `number`, `round` | Run and game identifiers, game number and round |
| `decision_id`, `kind`, `player`, `attempt` | Request, proposal or vote, zero-based player index and one-based attempt |
| `weights`, `budget` | Votes controlled by each player and the amount available |
| `messages`, `prompt`, `rendered` | Messages, instructions and exact input after applying the model’s template |
| `raw`, `reasoning`, `answer` | Original generated text, model-returned reasoning trace and final response |
| `parsed`, `error` | Parsed split or ballot and any validation error |
| `model`, `revision`, `settings`, `seed` | Generation settings. Read seeds as integers with full precision. |
| `input_token_ids`, `output_token_ids` | Exact token sequences for the input and response |

The explorer calls the players 1, 2 and 3. Their indices in the files are 0, 1 and 2. Use the run, decision ID and attempt together to identify a single response. A trace records what the model generated. It can mention options the model later discarded.

Each folder also contains the run schedule and settings in `manifest.json`, the draws and outcomes in `events.jsonl.gz`, and the completed games in `games.jsonl.gz`. The [numerical summaries](../README.md) identify all scheduled games, including the four without payouts.

## Check the release offline

From the downloaded repository root, use Python 3.9 or later.

```sh
python3 -B -m src.journals
python3 -B -m src.recount_traces
```

The [first check](../../src/journals.py) verifies the checksums and the original records, reconstructs each player’s prompt, and replays the decisions, retries, draws and outcomes against the numerical exports. The [second check](../../src/recount_traces.py) repeats the trace searches using the recorded review decisions. Neither command calls a model.

For a single game, open `notebook.html`, choose the model and game in **Trace explorer** and open the matching file. To browse the whole downloaded dataset without an internet connection, run `python3 -m http.server 8000 --bind 127.0.0.1` from a clean copy of this release and open [the local notebook](http://127.0.0.1:8000/notebook.html#traces).
