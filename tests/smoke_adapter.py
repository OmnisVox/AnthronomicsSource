import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine'))
from garden_api import run, validated
p=dict(population=10,days=2,seed=1,automation=0.0,invest=False)
a=run(p)
assert a==run(p)
assert len(a['daily'])==2
assert a['manifest']['model_version']=='8.10-base-dividend-community-investment'
for invalid in [dict(p,population=1000),dict(p,seed=True),dict(p,code='arbitrary'),dict(p,days=0)]:
    try: validated(invalid)
    except ValueError: continue
    raise AssertionError('Invalid input accepted')
print('adapter replay and parameter rejection passed')
