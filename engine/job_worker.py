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


def execute(config, progress_path=None, *, capture_replay=False):
    """Run the unchanged engine; optionally observe state without advancing its RNG."""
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
    replay = None
    samples = None
    if capture_replay:
        states = ('WANDERING','SEEK_FOOD','SEEK_CLINIC','SEEK_CLOTHES','SEEK_FUN','SEEK_PARK','SEEK_MAKER')
        codes = {state:i for i,state in enumerate(states)}
        places = [{'kind':k,'x':b.x,'y':b.y} for k,b in sim.biz.items()
                  if k in ('FOOD','CLINIC','CLOTHES','FUN','PARK','MAKER')]
        interval = max(1, math.ceil(sim.cfg.ticks_per_day / 6))
        replay = {'format':'engine-ticks-v1','grid':sim.cfg.grid,'population':len(sim.ag),
                  'ticks_per_day':sim.cfg.ticks_per_day,'states':[*states,'OTHER'],
                  'places':places,'days':[]}
        original_tick = sim.tick
        tick_count = 0
        def observed_tick():
            nonlocal tick_count
            original_tick()
            tick_count += 1
            if tick_count % interval == 0 or tick_count == sim.cfg.ticks_per_day:
                samples.append([tick_count,[v for a in sim.ag for v in (a.x,a.y,codes.get(a.state,len(states)))]])
        sim.tick = observed_tick
    previous_unmet = [a.unmet_hours for a in sim.ag]
    deprivation_days = [0] * len(sim.ag)
    streak = [0] * len(sim.ag)
    longest_streak = [0] * len(sim.ag)
    for day in range(1, p['days'] + 1):
        samples, tick_count, shortfall = [], 0, []
        sim.run(1)
        for i, agent in enumerate(sim.ag):
            delta = agent.unmet_hours - previous_unmet[i]
            previous_unmet[i] = agent.unmet_hours
            if delta > 1e-9:
                if capture_replay:shortfall.append(i)
                deprivation_days[i] += 1
                streak[i] += 1
                longest_streak[i] = max(longest_streak[i], streak[i])
            else:
                streak[i] = 0
        if replay is not None:
            row = sim.hist[-1]
            ledger = sim.money_hist[-1]
            replay['days'].append({'day':day,'samples':samples,'shortfall_agents':shortfall,
                'new_essential_orders':row.get('essential_orders_created'),
                'fulfilled_essential_orders':row.get('essential_orders_fulfilled'),
                'work_hours':ledger.get('employment_hours'),
                'visual': {k:row.get(k) for k in ('ecology','resources','wealth','gini','production_completed',
                                                 'eco_interventions','resource_interventions')}})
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
    result = {'manifest': m, 'raw': [summary], 'aggregate': [engine.v86.mean_numeric([summary])], 'daily': daily,
                  'derived_human_outcomes': derived}
    if replay is not None:result['replay']=replay
    return clean(result)

if __name__ == '__main__':
    config_path, progress_path, result_path = map(Path, sys.argv[1:4])
    result = execute(json.loads(config_path.read_text()), progress_path, capture_replay=sys.argv[4:]==['--record-replay'])
    write_atomic(result_path, result)
