"""Equal-horizon comparisons of two single-stop, driver-relative scenarios."""
from hashlib import sha256
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .data import DataError, snapshot
from .model import fit_model

class StrategyRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    session: str
    driver: str = Field(default='VER',pattern=r'^[A-Z0-9]{3}$')
    after_lap: int = Field(default=35,ge=5,le=100)
    target_compound: Literal['SOFT','MEDIUM','HARD'] = 'SOFT'
    wait_laps: int = Field(default=3,ge=1,le=10)
    horizon: int = Field(default=12,ge=4,le=20)
    pit_loss_s: float = Field(default=22.0,ge=5,le=60)
    warmup_s: float = Field(default=0.8,ge=0,le=5)
    fuel_effect: float = Field(default=-0.04,ge=-0.12,le=0)

    @model_validator(mode='after')
    def equal_horizon(self):
        if self.horizon < self.wait_laps+3:
            raise ValueError('Horizon must include at least three laps after the delayed stop.')
        return self

def project(model, request, current, wait, slope_scale=1.0, warmup=None):
    """A stop is charged once, at the start of the first lap on new tyres."""
    warmup = request.warmup_s if warmup is None else warmup
    cumulative = 0.0
    path = []
    for step in range(1,request.horizon+1):
        lap = request.after_lap+step
        fresh = step>wait
        compound = request.target_compound if fresh else str(current['compound'])
        age = step-wait if fresh else float(current['tyre_age'])+step
        pace = model.predict(request.driver,compound,age,lap,slope_scale)
        warm = warmup * (1 if age==1 else 0.5 if age==2 else 0) if fresh else 0
        stop = request.pit_loss_s if step==wait+1 else 0.0
        elapsed = pace + warm + stop
        if not np.isfinite(elapsed) or elapsed<=0:
            raise DataError('The fitted model produced an invalid lap projection.')
        cumulative += elapsed
        path.append({'lap':lap,'compound':compound,'tyre_age':age,
            'pace_s':round(pace,4),'pit_loss_s':stop,'warmup_s':warm,
            'elapsed_s':round(elapsed,4),'cumulative_s':round(cumulative,4)})
    return {'total_s':round(cumulative,4),'laps':path}

def compare(metadata, laps, request: StrategyRequest):
    if request.after_lap+request.horizon>metadata['total_laps']:
        raise DataError('The comparison extends beyond this race. Use an earlier lap or shorter horizon.')
    current, observed, clean = snapshot(laps,request.driver,request.after_lap)
    if current['compound']==request.target_compound:
        raise DataError('Choose a different target compound for this compound-switch experiment.')
    model = fit_model(clean,request.fuel_effect)
    if any(c not in model.compounds for c in (request.target_compound,current['compound'])):
        raise DataError('One requested compound was not sufficiently observed by this timestamp. Choose another compound or a later lap.')
    now = project(model,request,current,0)
    delayed = project(model,request,current,request.wait_laps)
    delta = delayed['total_s'] - now['total_s']
    scenarios = []
    for old_scale in (0.5,1.0,1.5):
        for new_scale in (0.5,1.0,1.5):
            scales = {str(current['compound']):old_scale,request.target_compound:new_scale}
            a = project(model,request,current,0,scales)
            b = project(model,request,current,request.wait_laps,scales)
            scenarios.append(b['total_s']-a['total_s'])
    warnings = []
    for compound in (str(current['compound']),request.target_compound):
        support = model.support[compound]
        if support['pace_age_effect_s_per_lap'] < 0:
            warnings.append(f'{compound}: negative observed pace-age effect; warming, traffic or track evolution may dominate wear.')
        if support['clipped']:
            warnings.append(f'{compound}: observed slope exceeded the model bounds and was clipped.')
    if float(current['tyre_age'])+request.wait_laps>model.support[str(current['compound'])]['max_age']:
        warnings.append('The old-tyre projection extends beyond the observed age range.')
    if request.horizon>model.support[request.target_compound]['max_age']:
        warnings.append('Part of the new-tyre projection extends beyond the observed age range.')
    if model.support[request.target_compound]['min_age']>2:
        warnings.append('Fresh-tyre pace is extrapolated; early tyre ages have little observed support.')
    if min(scenarios)<0<max(scenarios):
        warnings.append('The preferred option changes across sensitivity scenarios.')
    fingerprint = sha256(observed.sort_values(['driver','lap']).to_csv(index=False,float_format='%.8f').encode()).hexdigest()
    actual = observed[observed['driver']==request.driver]
    actual_path = [{'lap':int(row.lap),'lap_time_s':float(row.lap_time_s) if np.isfinite(row.lap_time_s) else None,
        'compound':str(row.compound),'clean':bool(row.Index in clean.index)} for row in actual.itertuples()]
    return {
        'request':request.model_dump(),'event':metadata['event'],
        'state':{'compound':str(current['compound']),'tyre_age':float(current['tyre_age']),
                 'cutoff_time_s':float(current['end_time_s'])},
        'pit_now':now,'stay_out':delayed,
        'delta_s':round(delta,4),'preferred':'pit_now' if delta>0.05 else 'stay_out' if delta<-0.05 else 'similar',
        'sensitivity':{'min_delta_s':round(min(scenarios),4),'max_delta_s':round(max(scenarios),4),
            'scenarios':9,'label':'Scenario range, not a confidence interval',
            'old_compound_pace_age_multipliers':[0.5,1.0,1.5],
            'new_compound_pace_age_multipliers':[0.5,1.0,1.5]},
        'evidence':{'observed_laps':len(observed),'training_laps':len(clean[clean['compound'].isin(model.compounds)]),
            'excluded_laps':len(observed)-len(clean[clean['compound'].isin(model.compounds)]),
            'quality_excluded_laps':len(observed)-len(clean),
            'unsupported_compound_laps':len(clean)-len(clean[clean['compound'].isin(model.compounds)]),
            'max_training_time_s':float(clean['end_time_s'].max()),
            'snapshot_sha256':fingerprint,'source_sha256':metadata['sha256'],
            'compounds':model.support, 'training_mae_s':round(model.residual_mae,4),
            'training_mae_note':'In-sample fit diagnostic; use Evaluation for held-out error.'},
        'actual_laps':actual_path,'warnings':warnings,
        'assumptions':[
            'Two single-stop scenarios over the same finite horizon; not a whole-race optimum.',
            'Fresh target tyres are available. No tyre inventory or race-wide compound compliance is modelled.',
            'Green-flag running and freely available track; traffic, overtaking, weather changes and future interruptions are not simulated.',
            'Fuel pace effect, pit loss and new-tyre warm-up are user assumptions; fuel mass is not observed.',
            'Both scenarios pay the same single pit loss and warm-up cost. These cancel in the final equal-horizon gap, while affecting the intermediate path.',
            'Historical finalized quality fields are used; this is not a reconstruction of the original live feed.',
            'The sensitivity range varies old/new compound pace-age slopes independently; it is not calibrated uncertainty or proof of an alternate race outcome.',
        ],
    }
