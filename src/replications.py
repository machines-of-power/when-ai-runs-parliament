"""Validate the numerical exports for each model against the paired schedule."""
import gzip
import json
from pathlib import Path
from statistics import fmean
from .compare_runs import ordered, scores, contrast
from .analyze import BOUNDS, measure
from .plan import schedule

ROOT = Path(__file__).resolve().parent.parent
RUNS = {
    'qwen': ('Qwen4', 'Qwen4 35B-A3B', 'qwen.json.gz', 'qwen/experiment-data/games'),
    'muse': ('Muse', 'Muse Glimmer 1.5 30B', 'muse.json.gz', 'muse/experiment-data/games'),
}

def journal_key(folder):
    return next((key for key, run in RUNS.items()
                 if folder.resolve() == (ROOT / "experiment-data" / run[3]).resolve()), None)


def load(key, root=ROOT):
    model, _, filename, _ = RUNS[key]
    data=json.loads(gzip.decompress((root/'data'/filename).read_bytes()))
    plan=[dict(g, models=[model]*3) for g in schedule()]
    data['records']=list(ordered(data,plan))
    n=sum(not g['missing'] for g in data['records'])
    if (n!=data['counts']['completed'] or len(plan)-n!=data['counts']['stalled']
            or len(plan)!=data['counts']['scheduled']):
        raise ValueError("Unfinished or inconsistent export")
    for g in data['records']:
        scores(g)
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
        def describe(sample):
            return contrast(*zip(*sample),bounds)
        output[key]={'all':describe(pairs),'observed_pairs':describe(observed)}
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
