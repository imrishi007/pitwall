"""A constrained additive pace model with explicit, assumed fuel correction."""
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

from .data import DataError

@dataclass
class PaceModel:
    drivers: list[str]
    compounds: list[str]
    regressor: Ridge
    slopes: dict[str,float]
    fuel_effect: float
    support: dict
    residual_mae: float

    def predict(self, driver: str, compound: str, tyre_age: float, lap: float,
                slope_scale: float = 1.0):
        if driver not in self.drivers or compound not in self.compounds:
            raise DataError('Insufficient observations for this driver or compound at the decision time.')
        row = np.array([[float(driver==d) for d in self.drivers] +
                        [float(compound==c) for c in self.compounds]])
        scale = slope_scale.get(compound,1.0) if isinstance(slope_scale,dict) else slope_scale
        return float(self.regressor.predict(row)[0] +
                     self.slopes[compound]*tyre_age*scale + self.fuel_effect*lap)

def fit_model(clean: pd.DataFrame, fuel_effect: float = -0.04) -> PaceModel:
    """Within-stint pace-age slopes remove fixed driver/stint offsets.

    Fuel effect is an assumption, not a fuel measurement. Traffic and track
    evolution remain confounders. Negative age effects are retained and flagged.
    """
    if len(clean) < 25:
        raise DataError('At least 25 clean observed laps are needed. Choose a later lap.')
    support = {}
    slopes = {}
    for compound, group in clean.groupby('compound'):
        changes = []
        for _, stint in group.groupby(['driver','stint']):
            stint = stint.sort_values('lap')
            dt = stint['lap_time_s'].diff() - fuel_effect*stint['lap'].diff()
            da = stint['tyre_age'].diff()
            # Nearby consecutive observations only; do not bridge missing/flagged laps.
            accepted = (da==1) & (stint['lap'].diff()==1)
            changes.extend(dt[accepted].tolist())
        if len(group) < 10 or len(changes) < 5:
            continue
        raw_slope = float(np.median(changes))
        slopes[compound] = float(np.clip(raw_slope,-0.15,0.5))
        support[compound] = {'laps':len(group),'adjacent_pairs':len(changes),
            'min_age':float(group['tyre_age'].min()),'max_age':float(group['tyre_age'].max()),
            'pace_age_effect_s_per_lap':slopes[compound],
            'raw_pace_age_effect':raw_slope,'clipped':raw_slope!=slopes[compound]}
    if not slopes:
        raise DataError('No dry compound has enough observed stint data yet.')
    fit = clean[clean['compound'].isin(slopes)].copy()
    drivers = sorted(fit['driver'].unique().tolist())
    compounds = sorted(slopes)
    features = np.array([[float(row.driver==d) for d in drivers] +
                         [float(row.compound==c) for c in compounds]
                         for row in fit.itertuples()])
    target = fit['lap_time_s'].to_numpy() - fuel_effect*fit['lap'].to_numpy() - np.array([
        slopes[c]*age for c,age in zip(fit['compound'],fit['tyre_age'])])
    regressor = Ridge(alpha=0.1).fit(features,target)
    residuals = target - regressor.predict(features)
    return PaceModel(drivers,compounds,regressor,slopes,fuel_effect,support,
                     float(np.mean(np.abs(residuals))))

def baseline_predict(clean, driver, compound, lap, fuel_effect):
    """Flat pace within driver/compound, with the same assumed fuel correction."""
    subset = clean[(clean['driver']==driver) & (clean['compound']==compound)]
    if len(subset)<3:
        return None
    return float((subset['lap_time_s']-fuel_effect*subset['lap']).median()+fuel_effect*lap)

