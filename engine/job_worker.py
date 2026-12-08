"""Run one exact V8.10 manifest in a child process and write per-day progress."""
import json
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / 'EconSimV8_10_Package'))
import econsim_v8_10_invest as engine


def clean(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean(v) for v in value]
    return value


def write_atomic(path, value):
    temp = str(path) + '.part'
    with open(temp, 'w') as out:
        json.dump(clean(value), out, allow_nan=False)
        out.flush()
        os.fsync(out.fileno())
    os.replace(temp, path)


def execute(config, progress_path=None):
    p = config
    m = engine.manifest_for(regime=p.get('regime','community_dynamic'), pop=p['population'], days=p['days'], seeds=(p['seed'],), automation=p['automation'], invest=p['invest'])
    m['experiment']['burn_days'] = 0
    m['experiment']['tail_days'] = min(30, p['days'])
    m['experiment']['name'] = p.get('name', m['experiment']['name'])
    for key, val in p.get('overrides', {}).items():
        section, field = key.split('.', 1)
        m[section][field] = val
    if p.get('shock'):
        m['scenarios'] = [p['shock']]
    sim = engine.make_sim_from_manifest(m, p['seed'])
    previous_unmet = [a.unmet_hours for a in sim.ag]
    deprivation_days = [0] * len(sim.ag)
    streak = [0] * len(sim.ag)
    longest_streak = [0] * len(sim.ag)
    for day in range(1, p['days'] + 1):
        sim.run(1)
        for i, agent in enumerate(sim.ag):
            delta = agent.unmet_hours - previous_unmet[i]
            previous_unmet[i] = agent.unmet_hours
            if delta > 1e-9:
                deprivation_days[i] += 1
                streak[i] += 1
                longest_streak[i] = max(longest_streak[i], streak[i])
            else:
                streak[i] = 0
        if progress_path is not None:
            write_atomic(progress_path, {'completed_days': day, 'total_days': p['days'], 'fraction': day / p['days']})
    summary = engine.summarize(sim, 0, min(30, p['days']))
    summary['experiment'] = m['experiment']['name']
    summary['seed'] = p['seed']
    summary.pop('by_archetype', None)
    summary.pop('firms', None)
    daily = [{'experiment': m['experiment']['name'], 'seed': p['seed'], **d} for d in sim.money_hist]
    derived = {'measurement':'agent cumulative unmet-hour increments per completed simulation day',
               'share_with_any_deprivation':sum(n>0 for n in deprivation_days)/len(sim.ag),
               'max_deprivation_days':max(deprivation_days),
               'max_consecutive_deprivation_days':max(longest_streak),
               'mean_deprivation_days':sum(deprivation_days)/len(sim.ag)}
    return clean({'manifest': m, 'raw': [summary], 'aggregate': [engine.v86.mean_numeric([summary])], 'daily': daily,
                  'derived_human_outcomes': derived})

if __name__ == '__main__':
    config_path, progress_path, result_path = map(Path, sys.argv[1:4])
    result = execute(json.loads(config_path.read_text()), progress_path)
    write_atomic(result_path, result)
