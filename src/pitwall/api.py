"""Local API and built React interface. Data acquisition is a separate CLI step."""
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .data import DATA, ROOT, DataError, list_sessions, load_session
from .evaluate import evaluate
from .strategy import StrategyRequest, compare

def create_app(data_dir: Path = DATA):
    app = FastAPI(title='PitWall Strategy Replay',version='0.1.0',
                  description='Historical, assumption-driven strategy experiments. Not live race advice.')

    def get_race(key):
        try:
            return load_session(key,data_dir)
        except FileNotFoundError as exc:
            raise HTTPException(404,str(exc)) from exc
        except (DataError,KeyError,ValueError) as exc:
            raise HTTPException(422,str(exc)) from exc

    @app.get('/health')
    def health():
        return {'status':'ok','version':'0.1.0','cached_sessions':len(list_sessions(data_dir))}

    @app.get('/api/sessions')
    def sessions():
        return list_sessions(data_dir)

    @app.get('/api/sessions/{key}')
    def session(key: str):
        metadata,laps = get_race(key)
        return {**metadata,'available_laps':{driver:[int(x) for x in group['lap'].sort_values()]
                                            for driver,group in laps.groupby('driver')}}

    @app.post('/api/simulate')
    def simulate(request: StrategyRequest):
        metadata,laps = get_race(request.session)
        try:
            return compare(metadata,laps,request)
        except DataError as exc:
            raise HTTPException(422,str(exc)) from exc

    @app.get('/api/evaluate/{key}')
    def evaluation(key: str, fuel_effect: float = Query(-0.04,ge=-0.12,le=0)):
        metadata,laps = get_race(key)
        try:
            report,_ = evaluate(metadata,laps,fuel_effect)
            return report
        except DataError as exc:
            raise HTTPException(422,str(exc)) from exc

    dist = ROOT/'web/dist'
    if (dist/'assets').is_dir():
        app.mount('/assets',StaticFiles(directory=dist/'assets'),name='assets')

    @app.get('/',include_in_schema=False)
    def index():
        if not (dist/'index.html').is_file():
            raise HTTPException(503,'Build the React interface with npm run build in web/, or use /docs.')
        return FileResponse(dist/'index.html')

    return app

app = create_app()

