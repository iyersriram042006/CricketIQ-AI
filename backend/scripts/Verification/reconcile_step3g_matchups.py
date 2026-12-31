"""Independent raw Cricsheet matchup comparison for selected players and edges."""

import argparse
import collections
import json
import os
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP

from local_readonly import connect_readonly, verified_readonly_url

ROOT = Path(__file__).resolve().parents[3]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--raw-dir', type=Path, default=ROOT / 'data' / 'raw')
args = parser.parse_args()
readonly_url = verified_readonly_url()
conn = connect_readonly(readonly_url)
with conn.cursor() as cur:
    cur.execute('SELECT COUNT(*) FROM matches')
    db_match_count = cur.fetchone()[0]
conn.close()
os.environ['DATABASE_URL'] = readonly_url
import sys
sys.path.insert(0, str(ROOT / 'backend'))
from fastapi.testclient import TestClient
from app.main import app

K = ('total_deliveries','legal_balls','balls_faced','runs','runs_conceded','dismissals','fours','sixes','batting_dot_balls','bowler_dot_balls','strict_dot_balls')
SORTS = {'batting': ['runs','balls_faced','dismissals','strike_rate','average'], 'bowling': ['wickets','legal_balls','runs_conceded','economy','bowling_average','bowling_strike_rate']}
SORT_KEY = {'runs':'runs','balls_faced':'balls_faced','dismissals':'dismissals','strike_rate':'batting_strike_rate','average':'batting_average','wickets':'dismissals','legal_balls':'legal_balls','runs_conceded':'runs_conceded','economy':'bowling_economy','bowling_average':'bowling_average','bowling_strike_rate':'bowling_strike_rate'}
def new():
    return dict.fromkeys(K, 0) | {'matches':set()}
def round2(n,d):
    return None if d == 0 else float((Decimal(n) / Decimal(d)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP))
def calculated(d):
    v = dict(d)
    v['matches'] = len(d['matches'])
    v['batting_strike_rate'] = round2(100*d['runs'], d['balls_faced'])
    v['batting_average'] = round2(d['runs'], d['dismissals'])
    v['bowling_average'] = round2(d['runs_conceded'], d['dismissals'])
    v['bowling_economy'] = round2(6*d['runs_conceded'], d['legal_balls'])
    v['bowling_strike_rate'] = round2(d['legal_balls'], d['dismissals'])
    v['batting_dot_ball_percentage'] = round2(100*d['batting_dot_balls'], d['balls_faced'])
    v['bowler_dot_ball_percentage'] = round2(100*d['bowler_dot_balls'], d['legal_balls'])
    v['strict_dot_ball_percentage'] = round2(100*d['strict_dot_balls'], d['legal_balls'])
    v['boundary_percentage'] = round2(100*(d['fours']+d['sixes']),d['balls_faced'])
    v['boundary_run_percentage'] = round2(100*(4*d['fours']+6*d['sixes']),d['runs'])
    v['sample_size_tier'] = 'very_small' if d['balls_faced'] < 12 else 'small' if d['balls_faced'] < 30 else 'moderate' if d['balls_faced'] < 60 else 'larger'
    return v

pair = collections.defaultdict(new)
season_pair = collections.defaultdict(new)
name_ids = collections.defaultdict(set)
raw_file_count = 0
for path in sorted(args.raw_dir.glob('*.json')):
    raw_file_count += 1
    mid = int(path.stem)
    with path.open(encoding='utf-8') as f: data=json.load(f,parse_float=str)
    registry = data['info']['registry']['people']
    season = data['info']['season']
    for name, pid in registry.items(): name_ids[name].add(pid)
    for num, inn in enumerate(data['innings'],1):
        if inn.get('super_over') or num > 2: continue
        for over in inn['overs']:
            for ball in over['deliveries']:
                bid=registry[ball['batter']]; wid=registry[ball['bowler']]
                extras=ball.get('extras',{})
                for d in (pair[(bid,wid)], season_pair[(season,bid,wid)]):
                    d['matches'].add(mid)
                    d['total_deliveries']+=1
                    d['legal_balls']+=('wides' not in extras and 'noballs' not in extras)
                    d['balls_faced']+=('wides' not in extras)
                    d['runs']+=ball['runs']['batter']
                    d['runs_conceded']+=ball['runs']['batter']+extras.get('wides',0)+extras.get('noballs',0)
                    d['fours']+=(ball['runs']['batter']==4 and not ball['runs'].get('non_boundary',False))
                    d['sixes']+=(ball['runs']['batter']==6 and not ball['runs'].get('non_boundary',False))
                    d['batting_dot_balls']+=('wides' not in extras and ball['runs']['batter']==0)
                    d['bowler_dot_balls']+=('wides' not in extras and 'noballs' not in extras and ball['runs']['batter']==0)
                    d['strict_dot_balls']+=('wides' not in extras and 'noballs' not in extras and ball['runs']['total']==0)
                for wicket in ball.get('wickets',[]):
                    if wicket['kind'] in {'bowled','caught','caught and bowled','lbw','stumped','hit wicket'}:
                        out=registry[wicket['player_out']]
                        for d in (pair[(out,wid)], season_pair[(season,out,wid)]): d['dismissals']+=1

client=TestClient(app)
bench=['V Kohli','YS Chahal','MS Dhoni','JJ Bumrah','RG Sharma','SP Narine','AB de Villiers','Subhransu Senapati']
ids={sorted(name_ids[n])[0] for n in bench}
edge_pairs=sorted(pair,key=lambda p:(pair[p]['legal_balls']>0, pair[p]['balls_faced']>0, -pair[p]['total_deliveries']))[:12]
ids.update(p[0] for p in edge_pairs)
ids.update(p[1] for p in edge_pairs)
issues=[]
checked=0
api_bat={}; api_bowl={}
def get_all(pid,role,params=None):
    rows=[]; skip=0
    while True:
        response=client.get(f'/players/{pid}/{role}/matchups',params=(params or {})|{'skip':skip,'limit':200})
        if response.status_code!=200: issues.append(('status',pid,role,response.status_code)); return []
        page=response.json(); rows.extend(page)
        if int(response.headers['X-Total-Count']) < len(rows): issues.append(('header',pid,role,skip))
        if len(page)<200:
            if int(response.headers['X-Total-Count']) != len(rows): issues.append(('final_header',pid,role,len(rows),response.headers['X-Total-Count']))
            return rows
        skip+=200
for pid in sorted(ids):
    api_bat[pid]={r['opponent_id']:r for r in get_all(pid,'batting')}
    api_bowl[pid]={r['opponent_id']:r for r in get_all(pid,'bowling')}
for (bid,wid), raw in pair.items():
    if bid not in ids and wid not in ids: continue
    expected=calculated(raw)
    for role,row in [('batting',api_bat.get(bid,{}).get(wid)),('bowling',api_bowl.get(wid,{}).get(bid))]:
        if (role == 'batting' and bid not in ids) or (role == 'bowling' and wid not in ids): continue
        if row is None:
            issues.append(('missing_pair',bid,wid,role)); continue
        checked+=1
        for key,val in expected.items():
            if key in row and row[key]!=val:
                issues.append(('metric',bid,wid,role,key,row[key],val))

for pid in (next(iter(name_ids['V Kohli'])), next(iter(name_ids['YS Chahal']))):
    for role in ('batting','bowling'):
        rows=list(api_bat[pid].values()) if role=='batting' else list(api_bowl[pid].values())
        for sort in SORTS[role]:
            for order in ('asc','desc'):
                r=client.get(f'/players/{pid}/{role}/matchups',params={'sort':sort,'order':order,'limit':200})
                got=[x['opponent_id'] for x in r.json()]
                sk=SORT_KEY[sort]
                exp=sorted(rows,key=lambda x:((x[sk] is None), -x[sk] if order=='desc' and x[sk] is not None else x[sk] if x[sk] is not None else 0,x['opponent_id']))[:200]
                if got!=[x['opponent_id'] for x in exp]: issues.append(('sort',pid,role,sort,order))
        threshold=30
        r=client.get(f'/players/{pid}/{role}/matchups',params={'min_balls':threshold,'limit':200})
        count=sum(x['balls_faced' if role=='batting' else 'legal_balls']>=threshold for x in rows)
        if int(r.headers['X-Total-Count'])!=count: issues.append(('min_balls',pid,role,count,r.headers['X-Total-Count']))
        if len(rows)>2:
            a=client.get(f'/players/{pid}/{role}/matchups',params={'limit':2,'skip':0})
            b=client.get(f'/players/{pid}/{role}/matchups',params={'limit':2,'skip':2})
            if [x['opponent_id'] for x in a.json()+b.json()] != [x['opponent_id'] for x in rows[:4]]: issues.append(('pagination',pid,role))
        sample=next(((season,b,w) for season,b,w in season_pair if (b==pid if role=='batting' else w==pid)),None)
        if sample:
            season,b,w=sample
            opp=w if role=='batting' else b
            r=client.get(f'/players/{pid}/{role}/matchups',params={'season':season,'opponent_id':opp})
            expected=calculated(season_pair[sample])
            if int(r.headers['X-Total-Count'])!=1 or len(r.json())!=1: issues.append(('season_opponent_count',pid,role,season,opp))
            else:
                for k in K:
                    if r.json()[0][k]!=expected[k]: issues.append(('season_opponent_metric',pid,role,season,opp,k,r.json()[0][k],expected[k]))
print('RAW_PAIR_COUNT',len(pair),'SEASON_PAIR_COUNT',len(season_pair),'SELECTED_PLAYER_IDS',len(ids),'PAIRS_CHECKED_ROLE_ROWS',checked)
print('EDGE_PAIRS',edge_pairs)
if raw_file_count != db_match_count:
    issues.append(('raw_file_count', raw_file_count, db_match_count))
print('ISSUES',len(issues),issues[:30])
if issues:
    raise SystemExit(1)
print('RESULT: PASS')
