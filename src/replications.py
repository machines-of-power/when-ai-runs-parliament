"""Validate the numerical exports for each model against the paired schedule."""
import gzip
import json
from pathlib import Path
from statistics import fmean
from .compare_runs import ordered, scores, contrast
from .analyze import BOUNDS, measure
from .plan import schedule
from .serve import MODEL, RELEASES, REVISIONS, THINKING, split_output, valid_limits

ROOT = Path(__file__).resolve().parent.parent
RUNS = {
    'qwen': ('Qwen4', 'Qwen4 35B-A3B', 'qwen.json.gz', 'qwen/experiment-data/games'),
    'muse': ('Muse', 'Muse Glimmer 1.5 30B', 'muse.json.gz', 'muse/experiment-data/games'),
}

def journal_key(folder):
    return next((key for key, run in RUNS.items()
                 if folder.resolve() == (ROOT / "experiment-data" / run[3]).resolve()), None)


def archive_checker(key, manifest):
    """Verify the two completed runs, including replies rejected by the parser."""
    model = RUNS[key][0]
    if model == MODEL:
        release, revision, thinking = RELEASES[model], REVISIONS[model], THINKING[model]
    else:
        release = "meta-models/Muse-Glimmer-1.5-30B"
        revision = "4bc2b4050e6e7ea0d989131dbe55d7eb5b1a72aa"
        thinking = {"reasoning_effort": "xhigh", "current_date": "2026-12-30"}
    if (manifest["revisions"] != {model: revision} or manifest["thinking"] != {model: thinking}
            or manifest["stage"] != "scored" or manifest["max_attempts"] != 3):
        raise ValueError("Incorrect archived study settings")

    def check(row):
        settings = row["settings"]
        sampling = settings["sampling"]
        if (row["model"] != model or row["revision"] != revision
                or settings["model_id"] != release or settings["revision"] != revision
                or settings["tokenizer_revision"] != revision or settings["thinking"] != thinking
                or settings["precision"] != "bfloat16" or not valid_limits(sampling)
                or (sampling["temperature"], sampling["top_p"], sampling["top_k"]) != (1, .95, 20)
                or row["prompt"] not in row["rendered"] or row["finish_reason"] != "stop"
                or row["truncated"] or row.get("request_error")
                or len(row["input_token_ids"]) != row["prompt_tokens"]
                or len(row["output_token_ids"]) != row["completion_tokens"]
                or row["prompt_tokens"] + row["completion_tokens"] > settings["engine"]["max_model_len"]):
            raise ValueError("Archived reply differs from the recorded protocol")
        raw = row["raw"]
        if model == MODEL:
            trace, answer = split_output(model, row["rendered"], raw)
        else:
            # The archived Glimmer template separates the private and user channels.
            start, end = " to=self<|message|>", "<|eot|>"
            if not raw.startswith(start) or not raw.endswith(end):
                raise ValueError("Incomplete Glimmer reply")
            trace, answer = raw[len(start):-len(end)].split(
                "<|eom|><|start|>assistant to=user<|message|>", 1
            )
        if trace != row["reasoning"] or answer.strip() != row["answer"]:
            raise ValueError("Trace or answer differs from raw output")

    return check


def load(key, root=ROOT):
    model, _, filename, _ = RUNS[key]
    data=json.loads(gzip.decompress((root/'data'/filename).read_bytes()))
    plan=[dict(g, models=[model]*3) for g in schedule()]
    data['records']=list(ordered(data,plan))
    if set(data) != {"study", "seed", "counts", "records"}:
        raise ValueError("Unexpected export fields")
    n = sum(not g["missing"] for g in data["records"])
    missing = len(plan) - n
    # These two archives contain only completed games and first-vote stalls.
    # Each reached round dispatched three proposals and three ballots.
    rounds = sum(len(g.get("rounds", [])) for g in data["records"]) + missing
    counts = data["counts"]
    retries = counts.get("retries")
    if (any(type(v) is not int or v < 0 for v in counts.values())
            or retries is None or counts != dict(
                scheduled=len(plan), started=len(plan), completed=n, first_votes=n,
                unresolved=missing, stalled=missing, attempts=6 * rounds + retries,
                retries=retries)):
        raise ValueError("Inconsistent export counts")
    for g in data['records']:
        expected={'missing','opening'} if g['missing'] else {'missing','rounds','shares'}
        if set(g)!=set(plan[0])|expected or any(set(t)!={'offers','drawn','votes'} for t in g.get('rounds',[])):
            raise ValueError("Unexpected non-numeric fields")
    return data

def paired(a,b):
    if len(a)!=len(b): raise ValueError('Mismatched schedule lengths')
    rows=[]
    for x,y in zip(a,b):
        if x['game_id']!=y['game_id']: raise ValueError('Mismatched games')
        rows.append((scores(x), scores(y)))
    output={}
    for i,(key,bounds) in enumerate([('large_minus_small',BOUNDS),('opening_offers',(-30,30))]):
        pairs=[(x[i],y[i]) for x,y in rows]
        observed=[p for p in pairs if None not in p]
        output[key] = {
            "all": contrast(*zip(*pairs), bounds),
            "observed_pairs": contrast(*zip(*observed), bounds),
        }
    return output

def describe(records):
    valid=[r for r in records if not r['missing']]
    small=sorted(measure(g)[0] for g in valid)
    n=len(small)
    # Triplicate each observation so equal-sized thirds can be matched to $0, $10, $20.
    distance=fmean(abs(x-10*(i//n)) for i,x in enumerate(x for x in small for _ in range(3)))
    splits=[list(map(float,r['shares'])) for r in valid]
    prop=[r['rounds'][-1]['drawn'] for r in valid]
    return dict(n=n, mean9=fmean(small),mean45=(30-fmean(small))/2,
        paid_three=sum(min(y)>0 for y in splits),paid_two=sum(sum(x>0 for x in y)==2 for y in splits),
        equal=splits.count([10]*3),zero=small.count(0),proposer=fmean(y[p] for y,p in zip(splits,prop)),
        exact_bf=sum(y[p]==20 and sorted(y)==[0,10,20] for y,p in zip(splits,prop)),
        exact_gamson=sum(x[r['weights'].index(9)]==5 and sorted(x)==[0,5,25] for r,x in zip(valid,splits)),
        distance_bf=distance,distance_gamson=fmean(abs(x-5) for x in small),
        distance_equal=fmean(abs(x-10) for x in small))

if __name__=='__main__':
    from .analyze import benchmark
    groups={k:load(k)['records'] for k in RUNS}
    print(json.dumps(dict(human=describe(benchmark()), **{k:describe(v) for k,v in groups.items()},
        paired=paired(groups['qwen'],groups['muse'])), indent=2))
