import numpy as np
import pytest
from pydantic import ValidationError

from pitwall.data import DataError, clean_laps, load_session, snapshot, validate_laps
from pitwall.evaluate import evaluate
from pitwall.strategy import StrategyRequest, compare

def request(**overrides):
    return StrategyRequest(session='2024-test-1',after_lap=30,target_compound='SOFT',**overrides)

def test_future_laps_and_other_cars_future_same_number_do_not_change_decision(race):
    metadata,laps=race
    base=compare(metadata,laps,request())
    cutoff=base['state']['cutoff_time_s']
    future=laps['end_time_s']>cutoff
    assert ((laps['lap']==30)&(laps['driver']=='LEC')&future).any()
    perturbed=laps.copy()
    perturbed.loc[future,'lap_time_s']+=120
    perturbed.loc[future,'tyre_age']+=40
    perturbed.loc[future,'compound']='MEDIUM'
    assert compare(metadata,perturbed,request())==base
    assert base['evidence']['max_training_time_s']<=cutoff

def test_exactly_one_stop_per_option_and_equal_horizon(race):
    result=compare(*race,request())
    for name in ('pit_now','stay_out'):
        path=result[name]['laps']
        assert len(path)==12
        assert sum(lap['pit_loss_s']>0 for lap in path)==1
        assert sum(lap['pit_loss_s'] for lap in path)==22
        assert result[name]['total_s']==pytest.approx(sum(lap['elapsed_s'] for lap in path),abs=.001)
    assert result['pit_now']['laps'][0]['tyre_age']==1
    assert result['stay_out']['laps'][3]['tyre_age']==1
    assert result['stay_out']['laps'][3]['pit_loss_s']==22
    assert result['delta_s']==pytest.approx(result['stay_out']['total_s']-result['pit_now']['total_s'],abs=.0001)

def test_common_pit_cost_cancels_in_final_gap(race):
    a=compare(*race,request(pit_loss_s=15))
    b=compare(*race,request(pit_loss_s=35))
    assert a['delta_s']==pytest.approx(b['delta_s'],abs=.0001)
    assert b['pit_now']['total_s']-a['pit_now']['total_s']==pytest.approx(20)
    assert a['sensitivity']['min_delta_s']<=a['delta_s']<=a['sensitivity']['max_delta_s']

def test_pit_and_flag_laps_excluded_before_training(race):
    _,laps=race
    clean=clean_laps(laps)
    assert not clean['lap'].isin([1,14,15,26]).any()
    with pytest.raises(DataError,match='green-flag'):
        snapshot(laps,'VER',26)
    with pytest.raises(DataError,match='green-flag'):
        snapshot(laps,'VER',14)

def test_unsupported_compounds_do_not_get_invented(race):
    with pytest.raises(DataError,match='not sufficiently observed'):
        compare(*race,StrategyRequest(session='2024-test-1',after_lap=30,target_compound='MEDIUM'))

def test_horizon_and_finite_inputs_are_validated(race):
    with pytest.raises(ValidationError):
        request(wait_laps=10,horizon=12)
    with pytest.raises(ValidationError):
        request(pit_loss_s=np.nan)
    with pytest.raises(ValidationError):
        request(warmup_s=np.inf)
    with pytest.raises(DataError,match='beyond'):
        compare(*race,StrategyRequest(session='2024-test-1',after_lap=45,target_compound='SOFT'))

def test_corrupt_snapshot_is_rejected(cached_race):
    folder=cached_race/'2024-test-1'
    (folder/'laps.csv').write_text('corrupt')
    with pytest.raises(DataError,match='fingerprint'):
        load_session('2024-test-1',cached_race)

def test_duplicate_and_reversed_timestamps_are_rejected(race):
    import pandas as pd
    _,laps=race
    with pytest.raises(DataError,match='duplicate'):
        validate_laps(pd.concat([laps,laps.iloc[:1]]))
    broken=laps.copy()
    broken.loc[(broken['driver']=='VER')&(broken['lap']==10),'end_time_s']=1
    with pytest.raises(DataError,match='timestamps'):
        validate_laps(broken)

def test_evaluation_is_chronological_matched_and_nonduplicated(race):
    report,predictions=evaluate(*race)
    assert len(predictions)>20
    assert len({(p['driver'],p['lap']) for p in predictions})==len(predictions)
    assert all(p['max_training_time_s']<=p['cutoff_time_s']<p['target_end_time_s'] for p in predictions)
    assert report['test_laps']==len(predictions)
    assert report['model_mae_s']==pytest.approx(np.mean([p['absolute_error_s'] for p in predictions]),abs=.0001)
    assert report['baseline_mae_s']==pytest.approx(np.mean([p['baseline_absolute_error_s'] for p in predictions]),abs=.0001)

