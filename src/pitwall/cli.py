"""Download a race, compare strategies, evaluate pace, or serve the interface."""
import argparse
import csv
import json
from pathlib import Path

from .data import DataError, download, load_session
from .evaluate import evaluate
from .strategy import StrategyRequest, compare

def write_json(value, output):
    content = json.dumps(value,indent=2,allow_nan=False)
    if output:
        path = Path(output)
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(content,encoding='utf-8')
    print(content)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command',required=True)
    fetch = sub.add_parser('download',help='Fetch a public historical OpenF1 race')
    fetch.add_argument('--year',type=int,default=2024)
    fetch.add_argument('--event',default='Bahrain')
    sim = sub.add_parser('simulate')
    sim.add_argument('--session',default='2024-bahrain-9472')
    sim.add_argument('--driver',default='VER')
    sim.add_argument('--after-lap',type=int,default=35)
    sim.add_argument('--compound',choices=['SOFT','MEDIUM','HARD'],default='SOFT')
    sim.add_argument('--wait-laps',type=int,default=3)
    sim.add_argument('--horizon',type=int,default=12)
    sim.add_argument('--pit-loss',type=float,default=22)
    sim.add_argument('--warmup',type=float,default=0.8)
    sim.add_argument('--fuel-effect',type=float,default=-0.04)
    sim.add_argument('--output')
    score = sub.add_parser('evaluate')
    score.add_argument('--session',default='2024-bahrain-9472')
    score.add_argument('--fuel-effect',type=float,default=-0.04)
    score.add_argument('--output',default='output/evaluation.json')
    serve = sub.add_parser('serve')
    serve.add_argument('--port',type=int,default=8765)
    args = parser.parse_args()
    try:
        if args.command=='download':
            write_json(download(args.year,args.event),None)
        elif args.command=='serve':
            import uvicorn
            uvicorn.run('pitwall.api:app',host='127.0.0.1',port=args.port)
        else:
            metadata,laps = load_session(args.session)
            if args.command=='simulate':
                request = StrategyRequest(session=args.session,driver=args.driver,after_lap=args.after_lap,
                    target_compound=args.compound,wait_laps=args.wait_laps,horizon=args.horizon,
                    pit_loss_s=args.pit_loss,warmup_s=args.warmup,fuel_effect=args.fuel_effect)
                write_json(compare(metadata,laps,request),args.output)
            else:
                report,predictions = evaluate(metadata,laps,args.fuel_effect)
                write_json(report,args.output)
                path = Path(args.output).with_suffix('.predictions.csv')
                with path.open('w',encoding='utf-8',newline='') as file:
                    writer = csv.DictWriter(file,fieldnames=list(predictions[0]))
                    writer.writeheader()
                    writer.writerows(predictions)
    except (DataError,FileNotFoundError,ValueError) as exc:
        parser.exit(2,f'PitWall: {exc}\n')

if __name__=='__main__':
    main()
