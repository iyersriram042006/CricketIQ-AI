"""Independently compare raw Cricsheet player form and consistency with API responses.

Requires an explicit local acceptance VERIFY_DATABASE_URL. The acceptance database
provides phase eligibility metadata, independently checked by reconcile_step3g_identity_phase.py.
"""

import argparse
import collections
import json
import math
import os
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from local_readonly import connect_readonly, verified_readonly_url

ROOT = Path(__file__).resolve().parents[3]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--raw-dir', type=Path, default=ROOT / 'data' / 'raw')
args = parser.parse_args()
readonly_url = verified_readonly_url()
os.environ['DATABASE_URL'] = readonly_url
sys.path.insert(0,str(ROOT/'backend'))
from fastapi.testclient import TestClient
from app.main import app

conn = connect_readonly(readonly_url)
with conn.cursor() as cur:
    cur.execute('SELECT COUNT(*) FROM matches')
    db_match_count = cur.fetchone()[0]
    cur.execute('SELECT match_id,innings_number,phase_eligibility FROM match_innings')
    classes={(m,i):c for m,i,c in cur.fetchall()}
    cur.execute('SELECT player_id FROM match_squads UNION SELECT fielder_id FROM wicket_fielders')
    eligible_player_ids = {row[0] for row in cur.fetchall()}
conn.close()

def r2(x):
    return None if x is None else float(Decimal(str(x)).quantize(Decimal('.01'),rounding=ROUND_HALF_UP))
def ratio(n,d,m=1):
    return None if not d else r2(Decimal(n)*m/Decimal(d))
def pct(values,p):
    if not values:return None
    s=sorted(values); at=(len(s)-1)*p; lo=math.floor(at);hi=math.ceil(at)
    return r2(s[lo]+(s[hi]-s[lo])*(at-lo))
def std(values):
    if not values:return None
    avg=sum(values)/len(values)
    return r2(math.sqrt(sum((x-avg)**2 for x in values)/len(values)))

bat=collections.defaultdict(list); bowl=collections.defaultdict(list); names=collections.defaultdict(set)
raw_file_count = 0
for path in sorted(args.raw_dir.glob('*.json')):
    raw_file_count += 1
    mid=int(path.stem)
    with path.open(encoding='utf-8') as f:data=json.load(f,parse_float=str)
    reg=data['info']['registry']['people'];date=data['info']['dates'][0]
    for name,pid in reg.items():names[name].add(pid)
    for inn_num,inn in enumerate(data['innings'],1):
        if inn_num>2 or inn.get('super_over'):continue
        shortened=classes[(mid,inn_num)]!='full_20'
        players={}; bowlers={}
        for over in inn['overs']:
            for ball in over['deliveries']:
                x=ball.get('extras',{}); batter=reg[ball['batter']]; non=reg[ball['non_striker']]; bowler=reg[ball['bowler']]
                players.setdefault(batter,{'runs':0,'balls':0,'out':0,'dismissal':None})
                players.setdefault(non,{'runs':0,'balls':0,'out':0,'dismissal':None})
                players[batter]['runs']+=ball['runs']['batter'];players[batter]['balls']+=('wides' not in x)
                b=bowlers.setdefault(bowler,{'wickets':0,'legal':0,'runs':0})
                b['legal']+=('wides' not in x and 'noballs' not in x)
                b['runs']+=ball['runs']['batter']+x.get('wides',0)+x.get('noballs',0)
                for wicket in ball.get('wickets',[]):
                    out=reg[wicket['player_out']]
                    players.setdefault(out,{'runs':0,'balls':0,'out':0,'dismissal':None})
                    if wicket['kind'] not in {'retired hurt','retired not out'}:
                        players[out]['out']=1;players[out]['dismissal']=wicket['kind']
                    if wicket['kind'] in {'bowled','caught','caught and bowled','lbw','stumped','hit wicket'}:b['wickets']+=1
        for pid,x in players.items():bat[pid].append({'match_id':mid,'date':date,'shortened':shortened,**x})
        for pid,x in bowlers.items():bowl[pid].append({'match_id':mid,'date':date,'shortened':shortened,**x})
for table in (bat,bowl):
    for rows in table.values():rows.sort(key=lambda r:(r['date'],r['match_id']))

ids={sorted(names[n])[0] for n in ['V Kohli','YS Chahal','MS Dhoni','MG Neser','MA Agarwal','Subhransu Senapati','JJ Bumrah']}
ids.add(sorted(pid for pid,rows in bat.items() if len(rows)==1 and rows[0]['balls']==0)[0])
ids.add(sorted(pid for pid,rows in bowl.items() if len(rows)==1 and rows[0]['wickets']==0)[0])
ids.add(sorted(pid for pid,rows in bowl.items() if any(r['legal']==0 for r in rows))[0])
client=TestClient(app)
issues=[]; form_checks=0; consistency_checks=0

def expected_bat_cons(rows,pid,recent):
    data=rows[-recent:] if recent else rows
    runs=[r['runs'] for r in data];n=len(data);outs=sum(r['out'] for r in data)
    return {'sample_size':n,'mean_runs_per_innings':ratio(sum(runs),n),'median_runs':pct(runs,.5),'stddev_runs_pop':std(runs),'q1_runs':pct(runs,.25),'q3_runs':pct(runs,.75),'iqr_runs':None if not n else r2((pct(runs,.75)-pct(runs,.25))),'min_runs':min(runs) if n else None,'max_runs':max(runs) if n else None,'ducks':sum(r['runs']==0 and r['out'] for r in data),'thirty_plus':sum(r['runs']>=30 for r in data),'fifty_plus':sum(r['runs']>=50 for r in data),'hundred_plus':sum(r['runs']>=100 for r in data),'not_outs':n-outs,'average':ratio(sum(runs),outs),'strike_rate':ratio(sum(runs),sum(r['balls'] for r in data),100)}
def expected_bowl_cons(rows,pid,recent):
    data=rows[-recent:] if recent else rows
    wickets=[r['wickets'] for r in data];n=len(data)
    eco=[6*r['runs']/r['legal'] for r in data if r['legal']]
    return {'sample_size':n,'mean_wickets_per_innings':ratio(sum(wickets),n),'median_wickets':pct(wickets,.5),'stddev_wickets_pop':std(wickets),'q1_wickets':pct(wickets,.25),'q3_wickets':pct(wickets,.75),'iqr_wickets':None if not n else r2(pct(wickets,.75)-pct(wickets,.25)),'wicketless_innings':sum(x==0 for x in wickets),'one_plus_wickets':sum(x>=1 for x in wickets),'two_plus_wickets':sum(x>=2 for x in wickets),'four_wicket_hauls':sum(x==4 for x in wickets),'five_wicket_hauls':sum(x>=5 for x in wickets),'aggregate_economy':ratio(sum(r['runs'] for r in data),sum(r['legal'] for r in data),6),'median_economy':pct(eco,.5),'stddev_economy_pop':std(eco),'economy_sample_size':len(eco)}
for pid in ids:
    for role,table,cons_fn in [('batting',bat,expected_bat_cons),('bowling',bowl,expected_bowl_cons)]:
        for include in (True,False):
            rows=[r for r in table.get(pid, []) if include or not r['shortened']]
            for limit in (2,5,10,12):
                resp=client.get(f'/players/{pid}/{role}/form',params={'limit':limit,'include_shortened':include})
                if resp.status_code!=200:issues.append(('form_status',pid,role,include,resp.status_code));continue
                actual=resp.json();expected=list(reversed(rows[-limit:]))
                if len(actual)!=len(expected):issues.append(('form_len',pid,role,include,limit,len(actual),len(expected)));continue
                for a,e in zip(actual,expected):
                    form_checks+=1
                    for k in ('match_id',):
                        if a[k]!=e[k]:issues.append(('form_order',pid,role,include,limit,a[k],e[k]))
                    n=next(i for i,r in enumerate(rows) if r['match_id']==e['match_id'])+1
                    for window in (5,10):
                        val=a[f'rolling_{window}'];win=rows[n-window:n] if n>=window else None
                        if win is None:
                            if val is not None:issues.append(('incomplete_window',pid,role,include,limit,e['match_id'],window))
                        elif val is None:issues.append(('missing_window',pid,role,include,limit,e['match_id'],window))
                        else:
                            exp={'sample_size':window}
                            if role=='batting':
                                rr=sum(x['runs'] for x in win);bb=sum(x['balls'] for x in win);oo=sum(x['out'] for x in win)
                                exp|={'runs':rr,'mean_runs_per_innings':ratio(rr,window),'average':ratio(rr,oo),'strike_rate':ratio(rr,bb,100)}
                            else:
                                ww=sum(x['wickets'] for x in win);rr=sum(x['runs'] for x in win);bb=sum(x['legal'] for x in win)
                                exp|={'wickets':ww,'mean_wickets_per_innings':ratio(ww,window),'economy':ratio(rr,bb,6),'average':ratio(rr,ww),'strike_rate':ratio(bb,ww)}
                            for k,v in exp.items():
                                if val[k]!=v:issues.append(('rolling',pid,role,include,limit,e['match_id'],window,k,val[k],v))
                    if role=='batting':
                        exp={'runs':e['runs'],'balls_faced':e['balls'],'not_out':not e['out'],'dismissal_type':e['dismissal'],'cumulative_runs':sum(r['runs'] for r in rows[:n]),'strike_rate':ratio(e['runs'],e['balls'],100)}
                    else:
                        exp={'wickets':e['wickets'],'runs_conceded':e['runs'],'legal_balls':e['legal'],'economy':ratio(e['runs'],e['legal'],6),'average':ratio(e['runs'],e['wickets']),'strike_rate':ratio(e['legal'],e['wickets'])}
                    for k,v in exp.items():
                        if a[k]!=v:issues.append(('form_metric',pid,role,include,limit,e['match_id'],k,a[k],v))
            for recent in (None,1,5,10,20):
                params={'include_shortened':include}
                if recent:params['recent_innings']=recent
                resp=client.get(f'/players/{pid}/{role}/consistency',params=params)
                if resp.status_code!=200:issues.append(('cons_status',pid,role,include,recent,resp.status_code));continue
                a=resp.json();exp=cons_fn(rows,pid,recent)
                consistency_checks+=1
                for k,v in exp.items():
                    if a[k]!=v:issues.append(('consistency',pid,role,include,recent,k,a[k],v))
                n=exp['sample_size']
                for metric,count in [('duck_percentage','ducks'),('thirty_plus_percentage','thirty_plus'),('fifty_plus_percentage','fifty_plus'),('hundred_plus_percentage','hundred_plus'),('wicketless_percentage','wicketless_innings'),('one_plus_wickets_percentage','one_plus_wickets'),('two_plus_wickets_percentage','two_plus_wickets')]:
                    if metric in a and a[metric]!=ratio(100*a[count],n):issues.append(('percentage',pid,role,include,recent,metric,a[metric],ratio(100*a[count],n)))
print('SELECTED_IDS',sorted(ids),'FORM_ROWS_COMPARED',form_checks,'CONSISTENCY_RESPONSES',consistency_checks)
print('ISSUES',len(issues),issues[:30])
global_issues=[];global_responses=0
all_registry_ids = sorted(
    {pid for ids_for_name in names.values() for pid in ids_for_name} & eligible_player_ids
)
for role,table,cons_fn in [('batting',bat,expected_bat_cons),('bowling',bowl,expected_bowl_cons)]:
    for pid in all_registry_ids:
        all_rows = table.get(pid, [])
        for include in (True,False):
            rows=[r for r in all_rows if include or not r['shortened']]
            a=client.get(f'/players/{pid}/{role}/consistency',params={'include_shortened':include})
            global_responses+=1
            if a.status_code!=200:
                global_issues.append((pid,role,include,'status',a.status_code))
                continue
            actual=a.json();expected=cons_fn(rows,pid,None)
            for key,value in expected.items():
                if actual[key]!=value:global_issues.append((pid,role,include,key,actual[key],value))
print('GLOBAL_PLAYERS', len(all_registry_ids), 'GLOBAL_CONSISTENCY_RESPONSES',global_responses,'ISSUES',len(global_issues),'SAMPLES',global_issues[:30])
print('GLOBAL_ISSUE_FIELDS',dict(collections.Counter(x[3] for x in global_issues)))
print('GLOBAL_DISTINCT_AFFECTED_PLAYERS',len({x[0] for x in global_issues}))
print('GLOBAL_MAX_ABS_DIFFERENCE',max((abs(x[4]-x[5]) for x in global_issues if len(x) > 5 and isinstance(x[4],(int,float)) and isinstance(x[5],(int,float))),default=0))
if raw_file_count != db_match_count:
    issues.append(('raw_file_count', raw_file_count, db_match_count))
if issues or global_issues:
    raise SystemExit(1)
print('RESULT: PASS')
