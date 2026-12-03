"""Local audit on named historical flight profiles; not a retrospective accuracy test."""
from datetime import date,timedelta
from pathlib import Path
import argparse,json
from catering_future_forecast import predict_future,lookup_historical_flight

def main():
    parser=argparse.ArgumentParser();parser.add_argument('flights',nargs='*',default=['6E6153','6E6959','6E2046','6E5133','6E6085','6E952','6E1412','6E2146','6E2277']);parser.add_argument('--output',default='catering_v33_scenario_audit.json');args=parser.parse_args()
    results=[]
    for f in args.flights:
        try:
            r=lookup_historical_flight(f);ac=r.get('historical_aircraft_suggestion')
            if not ac:raise ValueError('No dominant historical aircraft; choose manually in the planner.')
            d=predict_future(dict(flight_number=f,flight_date=(date.today()+timedelta(days=1)).isoformat(),aircraft=ac,percentile=.9,compare_strategies=True));p=d['unified_inventory_plan']
            entry=dict(flight=f,route=d['origin']+'-'+d['destination'],aircraft=ac,**p); results.append(entry)
            print(f"[OK] {f} | {entry['route']} | {p['passengers']} passengers | {p['buyers']} buyers | food {p['expected_food']}/{p['food_target']} | drinks {p['expected_drinks']}/{p['drink_target']}",flush=True)
        except Exception as e:
            results.append(dict(flight=f,error=str(e)));print(f'[SKIP] {f}: {e}',flush=True)
    out=Path(args.output);out.write_text(json.dumps(dict(synthetic=True,scope='Selected historical flight profiles; conditional purchase scenario, not actual sales or a held-out backtest. Three V3.3 strategies compared on identical simulated baskets. Whole pack costs and physical limits are assumptions. Prior business impact reports are unchanged.',flights=results),indent=2),encoding='utf-8')
    print('[SAVED]',out.resolve())
    if not any('error' not in r for r in results):raise SystemExit('No usable flights; inspect report errors.')
if __name__=='__main__':main()
