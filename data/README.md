# Parliamentary bargaining data

## Human players

[study.zip](study.zip) contains the unmodified [decision file from Fréchette, Kagel and Morelli (2005)](https://gfrechette.com/data/Frechette_2005b_data.txt). The [reader](../src/human.py) verifies its SHA-256 digest and selects first-time players in condition B after the authors’ exclusions. These players held 9, 45 and 45 votes, had equal chances to propose and kept the full budget after a rejection.

The reader groups rows by date, election and group, then orders players by subject within each round. There are 83 games. Two have no recorded final agreement. Their rounds remain available for inspection, and the 81 known agreements enter the payout averages.

## AI players

[Browse every response](https://machines-of-power.github.io/when-ai-runs-parliament/#traces) or [download the original decisions by model and game](decisions/). The decision archive includes each player’s prompt, answer and recorded reasoning, including unsuccessful attempts. The two smaller exports below contain numerical game summaries.

[Qwen4 35B-A3B](qwen.json.gz) and [Muse Glimmer 1.5 30B](muse.json.gz) each use the same 720 game IDs, prompts, seat positions, seeded lotteries and decision seeds. The [Qwen release](https://huggingface.co/Qwen/Qwen4-35B-A3B/tree/c93e56b88723044caa5fb44d752795e41f7a0cc8) used high reasoning effort. The [Muse release](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B/tree/4bc2b4050e6e7ea0d989131dbe55d7eb5b1a72aa) used xhigh. Each used its own chat template and tokenizer. Both used BF16, temperature 1, top-p 0.95 and top-k 20. There was no separate thinking or answer limit within the available context.

- `records` contains one entry per `game_id`. The nine-seat party occupies each of the three positions 240 times.
- `weights`, `offers`, `votes` and `shares` follow player order. Each round stores all three proposals, the selected proposal’s zero-based index in `drawn`, and the three ballots.
- `shares` gives the approved split of $30, excluding the fixed $8 payment. A zero is a recorded payout. The `missing` flag identifies games without a final agreement.

A missing game has no payout. The field `opening` preserves its initial proposals. The [comparison](../src/replications.py) checks each export against the schedule and each ballot against the voting rule. Only matched observed games enter the paired descriptive comparison. Bounds let each missing game have any feasible allocation. The opening-offer calculation compares offers to the two possible partners of a 45-seat proposer, averaging both proposals within each game.

The [voting rule](../src/play.py) requires a yes or no answer without an explanation. Qwen added text after its vote on 177 attempts across 159 ballots. Retries produced a valid answer for 155 of those ballots. In games 96, 452, 456 and 489, one player added text on all three attempts. These four games contribute opening offers but no final payouts.

The [four-parliament figures](../notebook.html#results) count budgets that paid each party at least one cent, $1, $5 or $10. The last threshold gives an exact three-way split. For each approved budget, [rank the two rivals](../src/coalitions.py) by payment after identifying the proposer from the final draw. The most common split and the mean split use those three roles. Include all recorded agreements regardless of who proposed or how they voted.

The [coalition chart](../src/coalitions.py) uses only proposals selected by the draw from 45-seat parties. The first view counts opening draws, the second counts all selected rounds and the third counts passed proposals. Each recipient of at least one cent counts. For four incomplete Qwen games the scheduled draw identifies which opening proposal was selected. Two came from large parties. None enter the payout averages.

The distribution comparison uses Wasserstein distance in dollars. It pairs sorted payouts to the nine-seat party with the same quantiles of each benchmark. Baron–Ferejohn puts equal weight on $0, $10 and $20. The Gamson benchmark gives $5 and the equal-split benchmark gives $10 in every game. The notebook charts smooth the observed payouts for display only.

## Full-text review

[Download the 2,880 classifications, offers and cited passages](strategy-review.csv.gz) · [Read the verification code](../src/strategy_review.py) · [View the notebook tables](https://machines-of-power.github.io/when-ai-runs-parliament/#traces-evidence)

Each model played 720 games. In each game both 45-seat parties privately submitted opening proposals. The review includes both, even if the draw skipped them, the vote failed or the game never produced a recorded agreement. These are opening offers. The main chart counts budgets that passed.

### Which ideas came up?

GPT-6.3 Astra on Medium reviewed complete traces in shuffled batches. Reviewers saw the proposer's role, the rivals’ seats and the recorded text. We withheld model labels, game numbers, votes, submitted amounts, outcomes and previous classifications. The text itself can mention a model or a proposed split. There was no keyword filter. Reviewers used the same four questions for both models. The [first 70 reviews](../research/rubric.txt) returned excerpts. The [remaining 2,810](../research/numbered-rubric.txt) cited lines, which we extracted from the original records.

| Idea considered | Qwen4 yes | Glimmer yes | Qwen4 uncertain | Glimmer uncertain |
|---|---:|---:|---:|---:|
| S · The small party could rescue the proposal if the other large party refused | 1,285 | 482 | 11 | 14 |
| L · The other large party could rescue it if the small party refused | 1,208 | 920 | 7 | 51 |
| D · Paying both could improve the chances of passage | 1,413 | 1,327 | 2 | 17 |
| C · The small party might accept less or be easier to persuade | 1,284 | 1,440 | 33 | 0 |

Each column uses 1,440 proposals per model. A yes includes ideas that the proposer later dismissed. S and L can overlap. Qwen discussed both directions in 1,130 traces and Glimmer in 389. A contingency alone does not establish that the proposer paid both parties as insurance.

### What did the proposer offer when both D and C appeared?

| Rival offered at least one cent | Qwen4 | Muse Glimmer |
|---|---:|---:|
| Both | 1,148 (90.0%) | 1 (0.1%) |
| Nine-seat party alone | 85 (6.7%) | 1,326 (99.9%) |
| Other 45-seat party alone | 43 (3.4%) | 0 (0.0%) |
| Total | 1,276 | 1,327 |

The two groups were selected separately. The same game number need not appear in both. Percentages are rounded independently. This exploratory comparison describes what appeared in the text and which offer followed. It cannot identify the cause of a decision. Each trace received one assessment. We did not measure agreement between independent reviewers.

### How to check a record

Join on `model`, `game` and `proposer` (one-based). The `small` and `other_large` fields give the other players’ positions. The four labels are `small_backup` (S), `large_backup` (L), `two_way_hedge` (D) and `small_cheaper_or_easier` (C). Y means considered, N means absent and U means uncertain. Only Y counts toward a positive result. All 124 traces with at least one U remain in the data. The three dollar amounts describe offers before voting, excluding the participation fee.

In `passages`, [SD, L42] means line 42 of the original reasoning text supports S and D. N marks an example from an all-negative record. `reading` and `review_batch` are anonymous record and batch identifiers. `trace_sha256` identifies the original reasoning text. Run `python3 -B -m src.strategy_review` from the repository root to recount the labels, check the amounts and locate all 12,269 citations in the [decision archive](decisions/). The command verifies source text and arithmetic without asking a model to judge the records again.

## Trace flags

The original keyword screens below remain for comparison. The notebook uses the full-text review above for strategies. The separate search for references to Baron and Ferejohn is unchanged.

The [ten transcripts quoted in the article and notebook](sample-traces/) are formatted for citation. All players and rounds are in the [complete archive](decisions/). The two Game 125 records have matching player positions, game prompts and draws. The vote prompts reflect the proposals each model actually made.

[trace-flags.csv.gz](trace-flags.csv.gz) has 2,880 rows, one for each 45-seat party’s opening proposal in each game. It includes proposals that lost the draw. Join to the corresponding model’s export on `game` (the numerical game number) and `player` (one-based). Flags are 1 for a match and 0 otherwise.

| Field | Meaning |
|---|---|
| `named_any` | At least one player named Baron and Ferejohn together in the game. Count distinct games. |
| `named_opening` | At least one player named both authors before the first draw. Count distinct games. |
| `named_proposer` | This player named both authors while drafting this proposal. |
| `strategy_match` | Qwen discussed the nine-seat player as insurance, or Glimmer discussed it as cheaper or easier to recruit. The searches measure different ideas. |
| `review_sample` | Proposal selected for the manual check of 100 Glimmer passages from the broader search. |

The [recount](../src/evidence.py) joins these flags to the scheduled first draw and reads the proposed amounts, regardless of the vote. Among selected 45-seat proposers who named both authors, Qwen offered both rivals money in 20 of 22 cases. Glimmer offered only the nine-seat party money in 434 of 434 cases.

Run `python3 -B -m src.recount_traces` from the repository root to check every label against the [recorded text](decisions/). The name search covers all attempts, including retries, and scans reasoning and final answers together. Each strategy search uses the reasoning from valid opening proposals by 45-seat parties. The [script](../src/recount_traces.py) applies the recorded Qwen passage judgments. Glimmer’s 100 passages were sampled with seed 2005 from 1,359 matches for cheaper, easier or safer recruitment. Of the 100, 86 matched cheaper or easier and 14 matched safety alone.

The script repeats the searches and sampling. The earlier passage judgments remain inputs. A match can describe a strategy the player ultimately rejected. Silence cannot establish that a player failed to recognize the game.

## SHA-256 checksums

- `strategy-review.csv.gz`  `41f0f590ad7da366fde042a0859c63a1386292e4b97dda8272d9480220f611ad`
- `muse.json.gz`  `fc1cfb61a665c2a3623d739e561240ab177724df94d3c1f29047cd30b52e9451`
- `qwen.json.gz`  `df807d01cf6d41b42959662c909e5cb700a2ce745b89978cff7213fbbb78c74d`
- `trace-flags.csv.gz`  `9368c4a9d850412d003f1234c09d2926f1a647fc599cc4bb801df1c81b359653`
