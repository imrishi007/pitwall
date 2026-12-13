"""Local, fingerprinted race snapshots. Network access is explicit in the CLI."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get('PITWALL_DATA_DIR', ROOT / 'data/sessions'))
DRY_COMPOUNDS = ('SOFT', 'MEDIUM', 'HARD')
COLUMNS = ['driver','team','lap','lap_time_s','end_time_s','tyre_age','compound','stint',
           'track_status','accurate','pit_in','pit_out','deleted']

class DataError(ValueError):
    pass

def session_path(key: str, root: Path = DATA) -> Path:
    if not re.fullmatch(r'[0-9]{4}-[a-z0-9-]+', key):
        raise DataError('Invalid session identifier.')
    return root / key

def validate_laps(laps: pd.DataFrame) -> pd.DataFrame:
    missing = set(COLUMNS) - set(laps.columns)
    if missing:
        raise DataError('Missing race fields: ' + ', '.join(sorted(missing)))
    result = laps[COLUMNS].copy()
    for key in ['lap','lap_time_s','end_time_s','tyre_age','stint']:
        result[key] = pd.to_numeric(result[key], errors='coerce')
    for key in ['accurate','pit_in','pit_out','deleted']:
        result[key] = result[key].map(lambda x: str(x).lower() in ('true','1'))
    result['driver'] = result['driver'].astype(str)
    result['compound'] = result['compound'].fillna('UNKNOWN').astype(str)
    result['track_status'] = result['track_status'].fillna('').astype(str).str.replace(r'\.0$', '', regex=True)
    if result.empty or result.duplicated(['driver','lap']).any():
        raise DataError('Race data is empty or contains duplicate driver/lap records.')
    if result['lap'].isna().any() or (result['lap'] < 1).any():
        raise DataError('Invalid lap numbers in race data.')
    if not np.isfinite(result['end_time_s']).all():
        raise DataError('Every recorded lap needs a finite completion timestamp.')
    for _, group in result.groupby('driver'):
        if not group.sort_values('lap')['end_time_s'].is_monotonic_increasing:
            raise DataError('Lap completion timestamps must increase for each driver.')
    return result.sort_values(['end_time_s','driver']).reset_index(drop=True)

def load_session(key: str, root: Path = DATA):
    folder = session_path(key, root)
    if not (folder/'metadata.json').is_file() or not (folder/'laps.csv').is_file():
        raise FileNotFoundError(f'Race {key} is not cached. Download it with the PitWall CLI first.')
    metadata = json.loads((folder/'metadata.json').read_text(encoding='utf-8'))
    raw = (folder/'laps.csv').read_bytes()
    if sha256(raw).hexdigest() != metadata['sha256']:
        raise DataError('Race snapshot fingerprint mismatch; download it again.')
    return metadata, validate_laps(pd.read_csv(folder/'laps.csv', dtype={'track_status':str}))

def list_sessions(root: Path = DATA):
    if not root.exists():
        return []
    sessions = []
    for file in sorted(root.glob('*/metadata.json')):
        try:
            metadata, _ = load_session(file.parent.name, root)
            sessions.append(metadata)
        except (ValueError, KeyError, OSError):
            continue
    return sessions

def download(year: int, event: str, root: Path = DATA):
    from .openf1 import download_openf1
    return download_openf1(year,event,root)

def clean_laps(observed: pd.DataFrame, trim_outliers=True):
    """Filter only the already-observed prefix; no full-race outlier thresholds."""
    mask = ((observed['track_status'] == '1') & observed['accurate'] &
            ~observed['pit_in'] & ~observed['pit_out'] & ~observed['deleted'] &
            (observed['lap'] > 1) & observed['compound'].isin(DRY_COMPOUNDS) &
            observed['lap_time_s'].between(30,240) & (observed['tyre_age'] >= 1))
    clean = observed.loc[mask].copy()
    if len(clean) and trim_outliers:
        group = clean.groupby(['driver','stint'])['lap_time_s']
        median = group.transform('median')
        deviation = (clean['lap_time_s'] - median).abs()
        mad = deviation.groupby([clean['driver'],clean['stint']]).transform('median')
        clean = clean.loc[deviation <= np.maximum(3.0, 4.0*1.4826*mad)].copy()
    return clean

def snapshot(laps: pd.DataFrame, driver: str, after_lap: int):
    selected = laps[(laps['driver']==driver) & (laps['lap']==after_lap)]
    if selected.empty:
        raise DataError('That driver has no completed lap at the selected decision point.')
    current = selected.iloc[0]
    if current['pit_in'] or current['pit_out'] or current['track_status'] != '1':
        raise DataError('Choose a normal green-flag lap away from pit entry/exit.')
    if not current['accurate'] or not np.isfinite(current['lap_time_s']) or current['lap_time_s']<=0:
        raise DataError('This lap failed timing-quality checks. Choose another decision lap.')
    if current['compound'] not in DRY_COMPOUNDS or not np.isfinite(current['tyre_age']):
        raise DataError('This first version supports known dry-compound tyre states only.')
    cutoff = float(current['end_time_s'])
    observed = laps[laps['end_time_s'] <= cutoff].copy()
    return current, observed, clean_laps(observed)

