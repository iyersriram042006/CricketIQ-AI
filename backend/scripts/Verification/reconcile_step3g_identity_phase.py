"""Independently reconcile raw innings, phase positions, and wicket identity.

Run with an explicit authorized local VERIFY_DATABASE_URL.
No production calculation helper is imported. Database and API access are read-only.
"""

import argparse
import collections
import json
import os
import sys
from decimal import Decimal, ROUND_HALF_UP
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
    cur.execute('SELECT match_id, season FROM matches')
    seasons_by_match = {r['match_id']: r['season'] for r in cur.fetchall()}
    cur.execute('''SELECT w.wicket_id, w.match_id, w.innings_number, w.over_number, w.ball_number,
                          w.batter_out, w.bowler, w.kind_of_wicket, w.batting_team,
                          w.delivery_seq, w.wicket_event_seq, d.delivery_id,
                          d.over_number AS d_over, d.ball_number AS d_ball,
                          d.bowler AS d_bowler, d.batting_team AS d_team,
                          d.batter, d.non_striker
                   FROM wickets w LEFT JOIN deliveries d
                     ON d.match_id=w.match_id AND d.innings_number=w.innings_number
                    AND d.delivery_seq=w.delivery_seq
                   ORDER BY w.wicket_id''')
    stored_wickets = [dict(r) for r in cur.fetchall()]
    cur.execute('''SELECT wf.wicket_id, wf.fielder_seq, wf.fielder_id,
                          wf.fielder_name, wf.is_substitute
                   FROM wicket_fielders wf ORDER BY wf.wicket_id, wf.fielder_seq''')
    stored_fielders = [dict(r) for r in cur.fetchall()]

stats = collections.Counter()
issues = collections.defaultdict(list)
raw_wickets = collections.defaultdict(list)
raw_fielders = {}
phase_by_seq = {}
meta_seen = set()
pp_ambiguous = []
phase_totals = collections.Counter()
raw_phase = collections.defaultdict(lambda: {'counts': collections.Counter(), 'matches': set(), 'innings': set()})
raw_cohort = collections.defaultdict(collections.Counter)
applicable_seasons = collections.defaultdict(set)
label_totals = collections.Counter()
for path in sorted(args.raw_dir.glob('*.json')):
    match_id = int(path.stem)
    with path.open(encoding='utf-8') as f:
        data = json.load(f, parse_float=str)
    stats['files'] += 1
    info = data['info']
    season = seasons_by_match[match_id]  # Season label is persisted metadata; all statistics below use raw JSON.
    registry = info['registry']['people']
    squad_ids = {registry[name] for names in info['players'].values() for name in names}
    for player_id in squad_ids:
        applicable_seasons[player_id].add(season)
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
                for event_seq, wicket in enumerate(delivery.get('wickets', []), 1):
                    if wicket['kind'] not in NON_OUT:
                        outs += 1
                    wk = (match_id, inn_num, sequence, event_seq)
                    raw_wickets[wk].append((over['over'], label, wicket['player_out'],
                                           delivery['bowler'], wicket['kind'], inn['team']))
                    registry = info['registry']['people']
                    if wicket['player_out'] not in registry or delivery['bowler'] not in registry:
                        issues['raw_unregistered_player'].append(wk)
                    raw_fielders[wk] = []
                    for fielder_seq, fielder in enumerate(wicket.get('fielders', []), 1):
                        fielder_id = registry.get(fielder['name'])
                        if fielder_id is None:
                            issues['raw_unregistered_fielder'].append((wk, fielder_seq))
                        raw_fielders[wk].append((fielder_seq, fielder_id, fielder['name'],
                                                bool(fielder.get('substitute', False))))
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
        for player_id in squad_ids:
            for scope in (None, season):
                c = raw_cohort[player_id, scope]
                if classification == 'shortened':
                    c['excluded_shortened_innings'] += 1
                elif classification == 'abandoned_no_result':
                    c['excluded_abandoned_innings'] += 1
                if super_over:
                    c['excluded_super_over_innings'] += 1
                if classification == 'full_20' and resolution == 'expanded_trailing_zero':
                    c['pp_expanded_trailing_zero_innings'] += 1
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
                extras = delivery.get('extras', {})
                runs = delivery['runs']
                if wicket is None:
                    for role, name in (('batting', delivery['batter']), ('bowling', delivery['bowler'])):
                        player_id = registry[name]
                        for scope in (None, season):
                            item = raw_phase[role, player_id, scope, phase]
                            item['matches'].add(match_id)
                            item['innings'].add((match_id, inn_num))
                            c = item['counts']
                            if role == 'batting':
                                c['runs'] += runs['batter']
                                c['balls_faced'] += 'wides' not in extras
                                c['fours'] += runs['batter'] == 4 and not runs.get('non_boundary', False)
                                c['sixes'] += runs['batter'] == 6 and not runs.get('non_boundary', False)
                                c['dot_balls'] += 'wides' not in extras and runs['batter'] == 0
                            else:
                                legal = 'wides' not in extras and 'noballs' not in extras
                                c['legal_balls'] += legal
                                c['total_deliveries'] += 1
                                c['runs_conceded'] += runs['batter'] + extras.get('wides', 0) + extras.get('noballs', 0)
                                c['dot_balls'] += legal and runs['batter'] == 0
                                c['strict_dot_balls'] += legal and runs['total'] == 0
                                c['fours_conceded'] += runs['batter'] == 4 and not runs.get('non_boundary', False)
                                c['sixes_conceded'] += runs['batter'] == 6 and not runs.get('non_boundary', False)
                                c['wides_balls'] += 'wides' in extras
                                c['wides_runs'] += extras.get('wides', 0)
                                c['noballs_balls'] += 'noballs' in extras
                                c['noballs_runs'] += extras.get('noballs', 0)
                else:
                    kind = wicket['kind']
                    for role, name, valid in (
                        ('batting', wicket['player_out'], kind not in NON_OUT),
                        ('bowling', delivery['bowler'], kind in BOWLER_OUT),
                    ):
                        if not valid:
                            continue
                        player_id = registry[name]
                        for scope in (None, season):
                            item = raw_phase[role, player_id, scope, phase]
                            if role == 'batting':
                                item['matches'].add(match_id)
                                item['innings'].add((match_id, inn_num))
                            item['counts']['dismissals' if role == 'batting' else 'wickets'] += 1
                if wicket is None:
                    phase_totals[phase + '_total_deliveries'] += 1
                    phase_totals[phase + '_legal_balls'] += 'wides' not in extras and 'noballs' not in extras
                    phase_totals[phase + '_runs_conceded'] += delivery['runs']['batter'] + extras.get('wides', 0) + extras.get('noballs', 0)
                elif wicket['kind'] in BOWLER_OUT:
                    phase_totals[phase + '_wickets'] += 1

for key in sorted(set(db_meta) - meta_seen):
    issues['extra_meta'].append(key)
for key, events in raw_wickets.items():
    if len(events) != 1:
        issues['duplicate_raw_event_identity'].append((key, events))

by_id = {}
by_identity = {}
for row in stored_wickets:
    wid = row['wicket_id']
    key = (row['match_id'], row['innings_number'], row['delivery_seq'], row['wicket_event_seq'])
    if wid in by_id:
        issues['duplicate_wicket_id'].append(wid)
    if key in by_identity:
        issues['duplicate_stored_event_identity'].append((key, wid))
    by_id[wid] = row
    by_identity[key] = wid
    if row['delivery_id'] is None:
        issues['orphan_exact_delivery'].append((wid, key))
    elif (row['d_over'], row['d_ball'], row['d_bowler'], row['d_team']) != (
        row['over_number'], row['ball_number'], row['bowler'], row['batting_team']
    ):
        issues['conflicting_delivery_description'].append((wid, key))

for key in raw_wickets.keys() - by_identity.keys():
    issues['missing_stored_wicket'].append(key)
for key in by_identity.keys() - raw_wickets.keys():
    issues['extra_stored_wicket'].append(key)
for key in raw_wickets.keys() & by_identity.keys():
    if len(raw_wickets[key]) != 1:
        continue
    row = by_id[by_identity[key]]
    if (row['over_number'], row['ball_number'], row['batter_out'],
        row['bowler'], row['kind_of_wicket'], row['batting_team']) != raw_wickets[key][0]:
        issues['conflicting_wicket_description'].append((key, row['wicket_id']))
    if row['delivery_id'] is not None and row['batter_out'] not in (row['batter'], row['non_striker']):
        # Timed-out and retirement events can name a batter not at the crease.
        if row['kind_of_wicket'] not in {'timed out', 'retired hurt', 'retired out', 'retired not out'}:
            issues['unrelated_batter_out'].append((key, row['wicket_id']))
    stats['wickets_exact_raw_identity'] += 1

fielders_by_wid = collections.defaultdict(list)
for row in stored_fielders:
    fielders_by_wid[row['wicket_id']].append((row['fielder_seq'], row['fielder_id'],
                                            row['fielder_name'], row['is_substitute']))
    if row['wicket_id'] not in by_id:
        issues['orphan_fielder'].append((row['wicket_id'], row['fielder_seq']))
for key in raw_wickets.keys() & by_identity.keys():
    actual = fielders_by_wid.get(by_identity[key], [])
    expected = raw_fielders[key]
    if actual != expected:
        issues['fielder_event_association'].append((key, actual, expected))
    stats['fielders_verified'] += len(expected)

print('RAW_COUNTS', dict(stats))
print('DATABASE_MATCH_COUNT', db_match_count)
print('DATABASE_DELIVERY_COUNTS', delivery_counts)
print('REPEATED_LABEL_GROUPS', sum(v > 1 for v in label_totals.values()))
print('REPEATED_LABEL_DELIVERIES', sum(v for v in label_totals.values() if v > 1))
print('POWERPLAY_AMBIGUOUS_INFERENCES', pp_ambiguous)
print('INDEPENDENT_PHASE_TOTALS', dict(sorted(phase_totals.items())))
print('DB_WICKET_ROWS', len(stored_wickets))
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
def round2(numerator, denominator):
    return None if denominator == 0 else float(
        (Decimal(numerator) / Decimal(denominator)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
    )

def expected_rows(role, player_id, scope):
    rows = []
    for phase in ('powerplay', 'middle', 'death'):
        item = raw_phase.get((role, player_id, scope, phase))
        if item is None or (role == 'bowling' and item['counts']['total_deliveries'] == 0):
            continue
        c = item['counts']
        base = {'phase': phase, 'matches': len(item['matches']), 'innings': len(item['innings'])}
        if role == 'batting':
            runs, balls, outs = c['runs'], c['balls_faced'], c['dismissals']
            base.update(runs=runs, balls_faced=balls, dismissals=outs,
                        average=round2(runs, outs), strike_rate=round2(100 * runs, balls),
                        fours=c['fours'], sixes=c['sixes'], dot_balls=c['dot_balls'],
                        dot_ball_percentage=round2(100 * c['dot_balls'], balls),
                        boundary_percentage=round2(100 * (c['fours'] + c['sixes']), balls),
                        boundary_run_percentage=round2(100 * (4 * c['fours'] + 6 * c['sixes']), runs),
                        sample_size=balls)
        else:
            legal, total, conceded, wickets = (c[k] for k in ('legal_balls', 'total_deliveries', 'runs_conceded', 'wickets'))
            base.update(legal_balls=legal, total_deliveries=total, overs=f'{legal // 6}.{legal % 6}',
                        runs_conceded=conceded, wickets=wickets, average=round2(conceded, wickets),
                        economy=round2(6 * conceded, legal), strike_rate=round2(legal, wickets),
                        dot_balls=c['dot_balls'], strict_dot_balls=c['strict_dot_balls'],
                        dot_ball_percentage=round2(100 * c['dot_balls'], legal),
                        strict_dot_ball_percentage=round2(100 * c['strict_dot_balls'], legal),
                        fours_conceded=c['fours_conceded'], sixes_conceded=c['sixes_conceded'],
                        boundary_ball_pct_conceded=round2(100 * (c['fours_conceded'] + c['sixes_conceded']), legal + c['noballs_balls']),
                        wides_balls=c['wides_balls'], wides_runs=c['wides_runs'],
                        noballs_balls=c['noballs_balls'], noballs_runs=c['noballs_runs'])
        rows.append(base)
    return rows

comparison_counts = collections.Counter()
all_seasons = sorted(set(seasons_by_match.values()))
empty_cases = []
for player_id in eligible_ids[:2]:
    absent = next((s for s in all_seasons if s not in applicable_seasons[player_id]), None)
    if absent is not None:
        empty_cases.append((player_id, absent))
for player_id in eligible_ids:
    scopes = [None, *sorted(applicable_seasons[player_id])]
    scopes.extend(s for pid, s in empty_cases if pid == player_id)
    for scope in scopes:
        for role in ('batting', 'bowling'):
            response = client.get(f'/players/{player_id}/{role}/phases', params={'season': scope} if scope else None)
            if response.status_code != 200:
                issues['phase_api_status'].append((player_id, role, scope, response.status_code))
                continue
            body = response.json()
            comparison_counts[f'{role}_{"career" if scope is None else "season"}'] += 1
            if scope is not None and (player_id, scope) in empty_cases:
                comparison_counts['empty_season_per_role'] += 1
            expected = expected_rows(role, player_id, scope)
            if body['phases'] != expected:
                issues['phase_api_rows'].append((player_id, role, scope, body['phases'], expected))
            for field in ('excluded_shortened_innings', 'excluded_abandoned_innings',
                          'excluded_super_over_innings', 'pp_expanded_trailing_zero_innings'):
                if body[field] != raw_cohort[player_id, scope][field]:
                    issues['phase_api_cohort'].append((player_id, role, scope, field, body[field], raw_cohort[player_id, scope][field]))
            if scope is None and role == 'bowling':
                for row in body['phases']:
                    for metric in ('total_deliveries', 'legal_balls', 'runs_conceded', 'wickets'):
                        api_phase_totals[f'{row["phase"]}_{metric}'] += row[metric]
if api_phase_totals != phase_totals:
    issues['phase_api_totals'].append((dict(api_phase_totals), dict(phase_totals)))
print('API_PHASE_TOTALS', dict(sorted(api_phase_totals.items())))
print('API_PLAYERS_CHECKED', len(eligible_ids))
print('PHASE_COMPARISONS', dict(comparison_counts))
print('SEASONS_COVERED', len(all_seasons), all_seasons)
print('APPLICABLE_PLAYER_SEASONS', sum(map(len, applicable_seasons.values())))
non_striker = [
    row['wicket_id'] for row in stored_wickets
    if row['delivery_id'] is not None and row['non_striker'] == row['batter_out']
    and row['batter'] != row['batter_out']
]
print('EXACT_NON_STRIKER_DISMISSALS', len(non_striker), non_striker[:10])
for label, values in sorted(issues.items()):
    print('ISSUE', label, 'count=', len(values), 'examples=', values[:12])
if any(issues.values()):
    raise SystemExit(1)
print('RESULT: PASS')
