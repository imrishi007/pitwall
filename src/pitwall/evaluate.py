"""Chronological, matched-sample evaluation of short-horizon pace forecasts."""
from collections import Counter

import numpy as np

from .data import DataError, clean_laps
from .model import baseline_predict, fit_model

def evaluate(metadata, laps, fuel_effect=-0.04, cutoff_laps=(15,20,25,30,35,40,45), forecast_laps=3):
    # A shared clock is selected from a reference driver; other cars may have
    # completed fewer laps. Training is cut by completion time, not lap number.
    reference = 'VER' if 'VER' in laps['driver'].values else str(laps.iloc[0]['driver'])
    reference_laps = laps[laps['driver']==reference]
    valid_targets = clean_laps(laps,trim_outliers=False)
    valid_keys = set(zip(valid_targets['driver'],valid_targets['lap']))
    seen = set()
    predictions = []
    folds = []
    skipped = Counter()
    for cutoff_lap in cutoff_laps:
        selected = reference_laps[reference_laps['lap']==cutoff_lap]
        if selected.empty:
            continue
        cutoff = float(selected.iloc[0]['end_time_s'])
        observed = laps[laps['end_time_s']<=cutoff]
        training = clean_laps(observed)
        try:
            model = fit_model(training,fuel_effect)
        except DataError:
            skipped['insufficient_training_fold'] += 1
            continue
        count = 0
        for driver, history in observed.groupby('driver'):
            current = history.sort_values('lap').iloc[-1]
            if current.name not in training.index or driver not in model.drivers or current['compound'] not in model.compounds:
                skipped['unsupported_driver_state'] += 1
                continue
            future = laps[(laps['driver']==driver) & (laps['lap']>current['lap']) &
                          (laps['lap']<=current['lap']+forecast_laps)]
            for row in future.itertuples():
                if (driver,row.lap) in seen:
                    continue
                if row.stint!=current['stint'] or row.compound!=current['compound']:
                    skipped['stint_changed'] += 1
                    continue
                if (driver,row.lap) not in valid_keys:
                    skipped['pit_flag_or_timing_quality'] += 1
                    continue
                baseline = baseline_predict(training,driver,current['compound'],row.lap,fuel_effect)
                if baseline is None:
                    skipped['insufficient_baseline_history'] += 1
                    continue
                # Tyre age advances from the observed state, not future stint data.
                age = float(current['tyre_age']) + row.lap-float(current['lap'])
                predicted = model.predict(driver,current['compound'],age,row.lap)
                assert float(training['end_time_s'].max())<=cutoff<float(row.end_time_s)
                predictions.append({'cutoff_lap':cutoff_lap,'cutoff_time_s':cutoff,
                    'max_training_time_s':float(training['end_time_s'].max()),
                    'driver':driver,'lap':int(row.lap),'target_end_time_s':float(row.end_time_s),
                    'compound':current['compound'],'actual_s':float(row.lap_time_s),
                    'predicted_s':predicted,'baseline_s':baseline,
                    'absolute_error_s':abs(predicted-row.lap_time_s),
                    'baseline_absolute_error_s':abs(baseline-row.lap_time_s)})
                seen.add((driver,row.lap))
                count += 1
        folds.append({'reference_driver':reference,'cutoff_lap':cutoff_lap,'cutoff_time_s':cutoff,
                      'training_laps':len(training),'test_laps':count})
    if not predictions:
        raise DataError('No supported held-out continuation laps were available for evaluation.')
    mae = float(np.mean([p['absolute_error_s'] for p in predictions]))
    baseline_mae = float(np.mean([p['baseline_absolute_error_s'] for p in predictions]))
    report = {'session':metadata['key'],'source_sha256':metadata['sha256'],
        'model':'Within-stint pace-age slopes + ridge driver/compound offsets',
        'baseline':'Driver/compound median pace with the same assumed fuel correction',
        'fuel_effect_s_per_lap':fuel_effect,'forecast_laps':forecast_laps,
        'model_mae_s':round(mae,4),'baseline_mae_s':round(baseline_mae,4),
        'relative_mae_change_pct':round((baseline_mae-mae)/baseline_mae*100,2) if baseline_mae else None,
        'test_laps':len(predictions),'drivers':len({p['driver'] for p in predictions}),
        'folds':folds,'skipped':dict(skipped),
        'protocol':'Expanding chronological prefixes; both models scored on identical, nonduplicated future laps. No shuffled split.',
        'scope':'Conditional next-three-lap pace on supported, uninterrupted, same-stint green-flag laps. Actual future timing supplies labels only. No counterfactual strategy ground truth.',
        'limitations':['One race is not evidence of multi-circuit generalization.',
            'Same-session evaluation is not a held-out season or circuit test.',
            'Finalized quality/deletion fields can contain retrospective corrections.',
            'Valid-target selection excludes pit/flag/stint changes; this is not all-lap race forecasting.',
            'The observed counterfactual race outcome cannot be scored.'],
    }
    return report,predictions

