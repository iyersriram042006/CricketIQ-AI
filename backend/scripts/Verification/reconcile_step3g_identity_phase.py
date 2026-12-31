"""Independently reconcile raw innings, phase positions, and wicket identity.

Run with an explicit local VERIFY_DATABASE_URL pointing to cricketiq_phase3_acceptance.
No production calculation helper is imported. Database and API access are read-only.
"""

import argparse
import collections
import json
import os
import sys
from pathlib import Path
from psycopg2.extras import RealDictCursor

from local_readonly import connect_readonly, verified_readonly_url

ROOT = Path(__file__).resolve().parents[3]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--raw-dir', type=Path, default=ROOT / 'data' / 'raw')
args = parser.parse_args()
readonly_url = verified_readonly_url()
NON_OUT = {'retired hurt', 'retired not out'}
BOWLER_OUT = {'bowled', 'caught', 'caught and bowled', 'lbw', 'stumped', 'hit wicket'}

def overs_to_balls(value):
    parts = str(value).split('.')
    return int(parts[0]) * 6 + (int(parts[1]) if len(parts) == 2 else 0)

def pos(token):
    a, b = str(token).split('.')
    return int(a), int(b)

conn = connect_readonly(readonly_url)
with conn.cursor(cursor_factory=RealDictCursor) as cur:
    cur.execute('SELECT COUNT(*) AS total FROM matches')
    db_match_count = cur.fetchone()['total']
    cur.execute('SELECT match_id, innings_number, is_super_over, phase_eligibility, completed_legal_balls, wickets_fallen, is_all_out, has_miscounted_overs, miscounted_over_numbers, target_runs, target_overs_raw, target_legal_balls, pp_from_raw_token, pp_to_raw_token, pp_from_over_num, pp_from_ball_seq, pp_to_over_num, pp_to_ball_seq, pp_to_resolution FROM match_innings')
    db_meta = {(r['match_id'], r['innings_number']): dict(r) for r in cur.fetchall()}
    cur.execute('SELECT count(*) AS total, count(DISTINCT (match_id, innings_number, delivery_seq)) AS unique_positions FROM deliveries')
    delivery_counts = dict(cur.fetchone())
    cur.execute('SELECT player_id FROM match_squads UNION SELECT fielder_id FROM wicket_fielders ORDER BY 1')
    eligible_ids = [r['player_id'] for r in cur.fetchall()]
    cur.execute('''SELECT w.wicket_id, w.match_id, w.innings_number, w.over_number, w.ball_number, w.batter_out, w.bowler, w.kind_of_wicket, d.delivery_seq, d.batter, d.non_striker, d.wides, d.noballs
                   FROM wickets w LEFT JOIN deliveries d ON d.match_id=w.match_id AND d.innings_number=w.innings_number AND d.over_number=w.over_number AND d.ball_number=w.ball_number AND d.bowler=w.bowler AND (d.batter=w.batter_out OR d.non_striker=w.batter_out)
                   ORDER BY w.wicket_id, d.delivery_seq''')
    candidate_rows = [dict(r) for r in cur.fetchall()]

stats = collections.Counter()
issues = collections.defaultdict(list)
raw_wickets = collections.defaultdict(list)
phase_by_seq = {}
meta_seen = set()
pp_ambiguous = []
phase_totals = collections.Counter()
label_totals = collections.Counter()
for path in sorted(args.raw_dir.glob('*.json')):
    match_id = int(path.stem)
    with path.open(encoding='utf-8') as f:
        data = json.load(f, parse_float=str)
    stats['files'] += 1
    info = data['info']
    schedule = info['overs']
    no_result = info['outcome'].get('result') == 'no result'
    for inn_num, inn in enumerate(data['innings'], 1):
        key = match_id, inn_num
        meta_seen.add(key)
        stats['innings'] += 1
        super_over = bool(inn.get('super_over', False))
        if super_over:
            stats['super_overs'] += 1
        overs = inn['overs']
        by_over = {o['over']: o['deliveries'] for o in overs}
        last_over = overs[-1]['over']
        miscounted = sorted(int(x) for x in inn.get('miscounted_overs', {}))
        legal_count = 0
        outs = 0
        sequence = 0
        events = []
        for over in overs:
            before = 0
            for ordinal, delivery in enumerate(over['deliveries'], 1):
                sequence += 1
                stats['raw_deliveries'] += 1
                x = delivery.get('extras', {})
                legal = not ('wides' in x or 'noballs' in x)
                legal_count += legal
                label = int(str(delivery['actual_delivery']).split('.')[1]) if 'actual_delivery' in delivery else before + 1
                label_totals[(match_id, inn_num, over['over'], label)] += 1
                for wicket in delivery.get('wickets', []):
                    if wicket['kind'] not in NON_OUT:
                        outs += 1
                    wk = (match_id, inn_num, over['over'], label, wicket['player_out'], delivery['bowler'], wicket['kind'])
                    raw_wickets[wk].append(sequence)
                    events.append((sequence, over['over'], ordinal, wicket, delivery))
                events.append((sequence, over['over'], ordinal, None, delivery))
                if legal:
                    before += 1
        pp_list = inn.get('powerplays', [])
        pp_from = pp_to = None
        pp_end = None
        resolution = None
        if pp_list:
            pp = pp_list[0]
            pp_from = str(pp['from'])
            pp_to = str(pp['to'])
            pp_end = pos(pp_to)
            if pp_end == (5, 1) and len(by_over.get(5, [])) == 10 and sum('wides' not in d.get('extras', {}) and 'noballs' not in d.get('extras', {}) for d in by_over[5]) == 6 and last_over > 5 and schedule == 20:
                pp_end = (5, 10)
                resolution = 'expanded_trailing_zero'
                pp_ambiguous.append((match_id, inn_num, pp_to, pp_end))
            else:
                resolution = 'exact_token'
        target = inn.get('target')
        target_runs = target['runs'] if target else None
        target_token = str(target['overs']) if target else None
        target_balls = overs_to_balls(target_token) if target else None
        last_balls = by_over[last_over]
        last_legal = sum('wides' not in d.get('extras', {}) and 'noballs' not in d.get('extras', {}) for d in last_balls)
        full_end = last_over == schedule - 1 and (last_legal == 6 or last_over in miscounted)
        all_out = outs == 10
        reduced = target_balls is not None and target_balls < schedule * 6
        pp_end_at_innings_end = pp_end == (last_over, len(last_balls))
        early_pp = pp_end is not None and (pp_end[0] < 5 or (pp_end[0] == 5 and pp_end[1] < 6 and not pp_end_at_innings_end))
        early_chase = inn_num == 2 and not no_result and not reduced and pp_end_at_innings_end
        if super_over:
            classification = None
        elif no_result and not (full_end or all_out):
            classification = 'abandoned_no_result'
        elif schedule != 20 or reduced or (inn_num == 1 and not full_end and not all_out) or (early_pp and not early_chase):
            classification = 'shortened'
        else:
            classification = 'full_20'
        stats['class_' + str(classification)] += 1
        actual = db_meta.get(key)
        if actual is None:
            issues['missing_meta'].append(key)
            continue
        comparisons = {
            'is_super_over': super_over, 'phase_eligibility': classification,
            'completed_legal_balls': legal_count, 'wickets_fallen': outs, 'is_all_out': all_out,
            'has_miscounted_overs': bool(miscounted), 'miscounted_over_numbers': miscounted,
            'target_runs': target_runs, 'target_overs_raw': target_token, 'target_legal_balls': target_balls,
            'pp_from_raw_token': pp_from, 'pp_to_raw_token': pp_to,
            'pp_from_over_num': pos(pp_from)[0] if pp_from else None,
            'pp_from_ball_seq': pos(pp_from)[1] if pp_from else None,
            'pp_to_over_num': pp_end[0] if pp_end else None,
            'pp_to_ball_seq': pp_end[1] if pp_end else None,
            'pp_to_resolution': resolution,
        }
        for field, expected in comparisons.items():
            if actual[field] != expected:
                issues['metadata_' + field].append((key, actual[field], expected))
        if classification == 'full_20':
            if pp_end is None:
                issues['full20_missing_powerplay'].append(key)
                continue
            for seq, ov, ordinal, wicket, delivery in events:
                phase = 'powerplay' if (ov, ordinal) <= pp_end else ('death' if ov >= 15 else 'middle')
                phase_by_seq[(match_id, inn_num, seq)] = phase
                if wicket is None:
                    extras = delivery.get('extras', {})
                    phase_totals[phase + '_total_deliveries'] += 1
                    phase_totals[phase + '_legal_balls'] += 'wides' not in extras and 'noballs' not in extras
                    phase_totals[phase + '_runs_conceded'] += delivery['runs']['batter'] + extras.get('wides', 0) + extras.get('noballs', 0)
                elif wicket['kind'] in BOWLER_OUT:
                    phase_totals[phase + '_wickets'] += 1

for key in sorted(set(db_meta) - meta_seen):
    issues['extra_meta'].append(key)
for key, seqs in raw_wickets.items():
    if len(seqs) > 1:
        issues['duplicate_raw_wicket_key'].append((key, seqs))

cand = collections.defaultdict(list)
for row in candidate_rows:
    cand[row['wicket_id']].append(row)
for wicket_id, rows in cand.items():
    row = rows[0]
    key = (row['match_id'], row['innings_number'], row['over_number'], row['ball_number'], row['batter_out'], row['bowler'], row['kind_of_wicket'])
    seqs = raw_wickets.get(key, [])
    if not seqs:
        issues['wicket_missing_raw'].append((wicket_id, key))
        continue
    if len(seqs) != 1:
        continue
    expected_seq = seqs[0]
    valid = [r for r in rows if r['delivery_seq'] is not None]
    if not valid:
        issues['wicket_no_join_candidate'].append((wicket_id, key, expected_seq))
        continue
    stats['wickets_exact_raw_key'] += 1
    if len(valid) > 1:
        stats['wickets_multiple_join_candidates'] += 1
    if row['kind_of_wicket'] in {'stumped', 'hit wicket', 'run out'}:
        rank = lambda r: (0, -r['delivery_seq'])
    else:
        rank = lambda r: (0 if r['wides'] == 0 else 1, -r['delivery_seq'])
    chosen = min(valid, key=rank)
    if chosen['delivery_seq'] != expected_seq:
        issues['wrong_delivery_seq'].append((wicket_id, key, expected_seq, chosen['delivery_seq'], [r['delivery_seq'] for r in valid]))
    expected_phase = phase_by_seq.get((row['match_id'], row['innings_number'], expected_seq))
    chosen_phase = phase_by_seq.get((row['match_id'], row['innings_number'], chosen['delivery_seq']))
    if expected_phase is not None and chosen_phase != expected_phase:
        issues['wrong_phase'].append((wicket_id, key, expected_seq, chosen['delivery_seq'], expected_phase, chosen_phase))

print('RAW_COUNTS', dict(stats))
print('DATABASE_MATCH_COUNT', db_match_count)
print('DATABASE_DELIVERY_COUNTS', delivery_counts)
print('REPEATED_LABEL_GROUPS', sum(v > 1 for v in label_totals.values()))
print('REPEATED_LABEL_DELIVERIES', sum(v for v in label_totals.values() if v > 1))
print('POWERPLAY_AMBIGUOUS_INFERENCES', pp_ambiguous)
print('INDEPENDENT_PHASE_TOTALS', dict(sorted(phase_totals.items())))
print('DB_WICKET_ROWS', len(cand))
conn.close()

if stats['files'] != db_match_count:
    issues['raw_file_count'].append((stats['files'], db_match_count))
if stats['raw_deliveries'] != delivery_counts['total'] or delivery_counts['total'] != delivery_counts['unique_positions']:
    issues['delivery_position_count'].append((stats['raw_deliveries'], delivery_counts))

# Reconcile raw phase totals against the response of every eligible bowler.
os.environ['DATABASE_URL'] = readonly_url
sys.path.insert(0, str(ROOT / 'backend'))
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402

api_phase_totals = collections.Counter()
client = TestClient(app)
for player_id in eligible_ids:
    response = client.get(f'/players/{player_id}/bowling/phases')
    if response.status_code != 200:
        issues['phase_api_status'].append((player_id, response.status_code))
        continue
    for row in response.json()['phases']:
        phase = row['phase']
        for metric in ('total_deliveries', 'legal_balls', 'runs_conceded', 'wickets'):
            api_phase_totals[f'{phase}_{metric}'] += row[metric]
if api_phase_totals != phase_totals:
    issues['phase_api_totals'].append((dict(api_phase_totals), dict(phase_totals)))
print('API_PHASE_TOTALS', dict(sorted(api_phase_totals.items())))
print('API_PLAYERS_CHECKED', len(eligible_ids))
multikinds = collections.Counter()
crossphase = []
non_striker = []
for wicket_id, rows in cand.items():
    valid = [r for r in rows if r['delivery_seq'] is not None]
    if not valid:
        continue
    r = rows[0]
    key = (r['match_id'], r['innings_number'], r['over_number'], r['ball_number'], r['batter_out'], r['bowler'], r['kind_of_wicket'])
    expected = raw_wickets.get(key, [])
    if len(expected) != 1:
        continue
    if len(valid) > 1:
        multikinds[r['kind_of_wicket']] += 1
        phases = {phase_by_seq.get((r['match_id'], r['innings_number'], x['delivery_seq'])) for x in valid}
        if len(phases - {None}) > 1:
            crossphase.append((wicket_id, key, expected[0], [(x['delivery_seq'], phase_by_seq.get((r['match_id'], r['innings_number'], x['delivery_seq']))) for x in valid]))
    for x in valid:
        if x['delivery_seq'] == expected[0] and x['non_striker'] == r['batter_out'] and x['batter'] != r['batter_out']:
            non_striker.append((wicket_id, key, expected[0]))
print('MULTIPLE_CANDIDATE_KINDS', dict(multikinds))
print('CROSS_PHASE_CANDIDATES', len(crossphase), crossphase[:10])
print('NON_STRIKER_DISMISSALS', len(non_striker), non_striker[:10])
examples=[]
for wicket_id,rows in cand.items():
    valid=[r for r in rows if r['delivery_seq'] is not None]
    if len(valid)>1 and len(examples)<12:
        r=rows[0]
        key=(r['match_id'],r['innings_number'],r['over_number'],r['ball_number'],r['batter_out'],r['bowler'],r['kind_of_wicket'])
        examples.append((wicket_id,key,raw_wickets.get(key),[(x['delivery_seq'],x['wides'],x['noballs']) for x in valid]))
print('MULTIPLE_CANDIDATE_EXAMPLES',examples)
for label, values in sorted(issues.items()):
    print('ISSUE', label, 'count=', len(values), 'examples=', values[:12])
if any(issues.values()):
    raise SystemExit(1)
print('RESULT: PASS')
