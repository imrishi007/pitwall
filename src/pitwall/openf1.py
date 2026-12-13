"""Public historical OpenF1 ingestion with raw caching and explicit quality checks."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import time

import httpx
import numpy as np
import pandas as pd

from .data import ROOT, DataError, session_path, validate_laps

BASE = 'https://api.openf1.org/v1/'

def fetch(endpoint, params, cache_file=None):
    if cache_file and cache_file.exists():
        return json.loads(cache_file.read_text(encoding='utf-8'))
    response = None
    for attempt in range(4):
        try:
            response = httpx.get(BASE+endpoint, params=params, timeout=45)
            if response.status_code==429 or response.status_code>=500:
                time.sleep(2**attempt)
                continue
            response.raise_for_status()
            rows = response.json()
            if not isinstance(rows,list):
                raise DataError('OpenF1 returned an unexpected response.')
            if cache_file:
                cache_file.parent.mkdir(parents=True,exist_ok=True)
                cache_file.write_text(json.dumps(rows),encoding='utf-8')
            time.sleep(0.4)  # stay below the public per-second limit
            return rows
        except httpx.TransportError:
            if attempt==3:
                raise DataError('OpenF1 could not be reached; cached races still work offline.')
            time.sleep(2**attempt)
    raise DataError(f'OpenF1 request failed ({response.status_code if response else "network"}). Try later.')

def unsafe_intervals(controls, final_time):
    active = {}
    intervals = []
    for item in sorted(controls,key=lambda x:x['date']):
        scope = item.get('scope')
        flag = item.get('flag')
        stamp = pd.Timestamp(item['date']).timestamp()
        if scope in ('Track','Sector'):
            key = (scope,item.get('sector'))
            if flag in ('YELLOW','DOUBLE YELLOW','RED'):
                active.setdefault(key,stamp)
            elif flag in ('GREEN','CLEAR'):
                if key in active:
                    intervals.append((active.pop(key),stamp))
                if scope=='Track' and flag=='GREEN' and 'PIT EXIT' not in item.get('message',''):
                    for previous in list(active):
                        intervals.append((active.pop(previous),stamp))
        if item.get('category')=='SafetyCar':
            message = item.get('message','').upper()
            if 'DEPLOYED' in message:
                active.setdefault(('SafetyCar',None),stamp)
            elif any(text in message for text in ('ENDING','IN THIS LAP')):
                # Keep the entire next lap out: the exact green restart is not
                # necessarily supplied by this message. Conservative exclusion.
                start = active.pop(('SafetyCar',None),None)
                if start is not None:
                    intervals.append((start,stamp+180))
    intervals.extend((start,final_time) for start in active.values())
    return intervals

def normalize(session, payload):
    drivers = {int(row['driver_number']):row for row in payload['drivers']}
    stints = payload['stints']
    pit_laps = {(int(row['driver_number']),int(row['lap_number'])) for row in payload['pit']}
    start = pd.Timestamp(session['date_start']).timestamp()
    valid_ends = [pd.Timestamp(row['date_start']).timestamp()+float(row['lap_duration'])
                  for row in payload['laps'] if row.get('date_start') and row.get('lap_duration')]
    if not valid_ends:
        raise DataError('No completed timed laps available for this session.')
    unsafe = unsafe_intervals(payload['race_control'],max(valid_ends))
    rows = []
    dropped = 0
    # Lap-deletion messages identify particular cars/laps; upstream corrections
    # may be retrospective. We conservatively retain the deletion exclusion.
    deleted = set()
    for item in payload['race_control']:
        match = re.search(r'CAR\s+(\d+).*?LAP\s+(\d+).*?DELETED',item.get('message',''),re.I)
        if match:
            deleted.add(tuple(map(int,match.groups())))
    for lap in payload['laps']:
        duration = lap.get('lap_duration')
        number = int(lap['lap_number'])
        car = int(lap['driver_number'])
        if not lap.get('date_start') or duration is None or not np.isfinite(duration):
            dropped += 1
            continue
        driver = drivers.get(car)
        if driver is None:
            raise DataError('A timed lap has no corresponding driver record.')
        begin = pd.Timestamp(lap['date_start']).timestamp()
        end = begin+duration
        matched = [s for s in stints if s['driver_number']==car and
                   s.get('lap_start') is not None and s.get('lap_end') is not None and
                   s['lap_start']<=number<=s['lap_end']]
        if len(matched)>1:
            raise DataError('Overlapping tyre stints in the source; cannot infer a unique tyre state.')
        stint = matched[0] if matched else None
        sectors = [lap.get(f'duration_sector_{i}') for i in (1,2,3)]
        accurate = all(s is not None and np.isfinite(s) for s in sectors)
        accurate = accurate and abs(sum(sectors)-duration)<0.15
        # Sector yellow intervals exclude the whole lap for all cars. This is
        # conservative: position-specific yellow exposure is not reconstructed.
        clear = not any(a<end and b>begin for a,b in unsafe)
        next_stint = stint and any(s['driver_number']==car and s.get('lap_start')==number+1
                                  and s['stint_number']!=stint['stint_number'] for s in stints)
        rows.append({'driver':driver['name_acronym'],'team':driver['team_name'],
            'lap':number,'lap_time_s':duration,'end_time_s':end-start,
            'tyre_age':stint['tyre_age_at_start']+number-stint['lap_start']+1 if stint else np.nan,
            'compound':stint['compound'] if stint else 'UNKNOWN',
            'stint':stint['stint_number'] if stint else np.nan,
            'track_status':'1' if clear else '2','accurate':accurate,
            'pit_in':(car,number) in pit_laps or bool(next_stint),
            'pit_out':bool(lap.get('is_pit_out_lap')) or bool(stint and number==stint['lap_start'] and number>1),
            'deleted':(car,number) in deleted})
    return validate_laps(pd.DataFrame(rows)), dropped

def download_openf1(year: int, event: str, root: Path):
    sessions = fetch('sessions',{'year':year,'session_name':'Race'})
    needle = event.strip().casefold()
    matched = [s for s in sessions if needle in ' '.join(str(s.get(k,'')) for k in
               ('country_name','circuit_short_name','location')).casefold()]
    if len(matched)!=1:
        raise DataError('Use a country or circuit identifying exactly one race in that year.')
    session = matched[0]
    cache = ROOT/'.cache/openf1'/str(session['session_key'])
    payload = {endpoint:fetch(endpoint,{'session_key':session['session_key']},cache/(endpoint+'.json'))
               for endpoint in ('drivers','laps','stints','race_control','pit')}
    laps,dropped = normalize(session,payload)
    slug = re.sub(r'[^a-z0-9]+','-',session['country_name'].lower()).strip('-')
    key = f'{year}-{slug}-{session["session_key"]}'
    folder = session_path(key,root)
    folder.mkdir(parents=True,exist_ok=True)
    csv_bytes = laps.to_csv(index=False,lineterminator='\n').encode('utf-8')
    metadata = {'key':key,'year':year,'event':session['country_name']+' Grand Prix',
        'country':session['country_name'],'location':session['location'],
        'date':session['date_start'][:10],'session':'Race','session_key':session['session_key'],
        'total_laps':int(laps['lap'].max()),'rows':len(laps),
        'drivers':[{'code':driver,'team':str(group.iloc[0]['team']),'last_lap':int(group['lap'].max())}
                   for driver,group in laps.groupby('driver')],
        'sha256':sha256(csv_bytes).hexdigest(),'provider':'OpenF1',
        'source_url':BASE+'sessions?session_key='+str(session['session_key']),
        'fetched_at':datetime.now(timezone.utc).isoformat(),
        'dropped_missing_timestamps':dropped,
        'quality_note':'Sector sums checked within 0.15s. Pit-entry/exit, deleted and interrupted laps excluded. Sector yellows conservatively exclude the whole lap for all cars. SC ending messages add 180s conservative exclusion.',
        'data_note':'Finalized public historical timing; not an as-received feed, telemetry or private team data.',
        'raw_sha256':{name:sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest() for name,rows in payload.items()},
    }
    (folder/'laps.csv.tmp').write_bytes(csv_bytes)
    (folder/'laps.csv.tmp').replace(folder/'laps.csv')
    (folder/'metadata.json.tmp').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
    (folder/'metadata.json.tmp').replace(folder/'metadata.json')
    return metadata
