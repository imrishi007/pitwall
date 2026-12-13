"""Synthetic fixtures for invariant tests; never used as the product demo."""
from hashlib import sha256
import json

import pandas as pd
import pytest

from pitwall.data import validate_laps

@pytest.fixture
def race():
    rows = []
    for driver,offset in [('VER',0.0),('LEC',1.0),('NOR',1.4)]:
        elapsed=0
        for lap in range(1,51):
            compound='SOFT' if lap<=14 else 'HARD'
            age=lap if lap<=14 else lap-14
            pace=92+offset+(0.8 if compound=='HARD' else 0)+(.07 if compound=='HARD' else .10)*age-.04*lap
            elapsed += pace
            rows.append({'driver':driver,'team':'Synthetic fixture','lap':lap,
                'lap_time_s':pace,'end_time_s':elapsed,'tyre_age':age,
                'compound':compound,'stint':1 if lap<=14 else 2,
                'track_status':'2' if lap==26 else '1','accurate':True,
                'pit_in':lap==14,'pit_out':lap==15,'deleted':False})
    laps=validate_laps(pd.DataFrame(rows))
    metadata={'key':'2024-test-1','event':'Synthetic test fixture','total_laps':50,
        'drivers':[{'code':d,'team':'Synthetic fixture','last_lap':50} for d in ('VER','LEC','NOR')],
        'provider':'Synthetic test fixture only','year':2024,'date':'2024-01-01',
        'sha256':'test-fixture','rows':len(laps)}
    return metadata,laps

@pytest.fixture
def cached_race(tmp_path,race):
    metadata,laps=race
    folder=tmp_path/metadata['key'];folder.mkdir()
    raw=laps.to_csv(index=False).encode()
    (folder/'laps.csv').write_bytes(raw)
    (folder/'metadata.json').write_text(json.dumps({**metadata,'sha256':sha256(raw).hexdigest()}))
    return tmp_path

