from fastapi.testclient import TestClient

from pitwall.api import create_app

def test_race_listing_and_missing_session(cached_race):
    client=TestClient(create_app(cached_race))
    assert client.get('/health').json()['cached_sessions']==1
    assert client.get('/api/sessions').json()[0]['key']=='2024-test-1'
    assert client.get('/api/sessions/2024-missing').status_code==404
    assert client.get('/api/sessions/not-a-session').status_code==422

def test_simulate_and_evaluate_contract(cached_race):
    client=TestClient(create_app(cached_race))
    body={'session':'2024-test-1','after_lap':30,'target_compound':'SOFT'}
    response=client.post('/api/simulate',json=body)
    assert response.status_code==200,response.text
    assert response.json()['evidence']['training_laps']>25
    report=client.get('/api/evaluate/2024-test-1')
    assert report.status_code==200
    assert report.json()['test_laps']>0
    assert client.post('/api/simulate',json={**body,'target_compound':'MEDIUM'}).status_code==422
    assert client.post('/api/simulate',json={**body,'pit_loss_s':-20}).status_code==422
    assert client.post('/api/simulate',json={**body,'extra':'no'}).status_code==422

