"""Operator-only PITR marker and backup readiness; no resource creation or node access."""

import argparse
import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('backup_rds_support', ROOT / 'scripts/load/run_rds_failover.py')
rds = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rds)
s1, w1, lab = rds.s1, rds.w1, rds.lab
WORK = ROOT / '.local/recovery'


def backup_state(connection):
    rows = s1.aws(connection, 'rds', 'describe-db-instances',
                   '--db-instance-identifier', connection['asg_name'])['DBInstances']
    lab.require(len(rows) == 1 and rows[0]['Endpoint']['Address'] == connection['db_host'], 'unexpected_backup_source')
    row = rows[0]
    lab.require(row['DBInstanceStatus'] == 'available' and row['BackupRetentionPeriod'] >= 1
                and row['StorageEncrypted'] and row.get('LatestRestorableTime'), 'encrypted_available_pitr_source_required')
    return {'checked_at_utc': s1.stamp(), 'status': row['DBInstanceStatus'], 'retention_days': row['BackupRetentionPeriod'],
            'encrypted': row['StorageEncrypted'], 'latest_restorable_time': row['LatestRestorableTime']}


def user_client(context):
    users = lab.read_json(w1.LOCAL / 'load-data/users.json')
    lab.require(len(users) > 2000, 'backup_synthetic_user_missing')
    item = users[2000]
    lab.require(item['loginId'] == context['dataset']['dataset'] + '_u02001', 'backup_synthetic_user_mismatch')
    client = lab.Client(context['connection']['base_url'])
    user = client.login(item['loginId'], item['password'])
    lab.require(user['role'] == 'USER' and user['loginId'] == item['loginId'], 'backup_user_identity_mismatch')
    return client, user['id']


def reconcile(context, client=None):
    client, user_id = user_client(context) if client is None else client
    status, body = client.request('GET', '/api/registrations/me?eventId=' + context['event_id'] + '&page=0&size=12')
    data = body['data']
    lab.require(status == 200 and body.get('success') and data['totalElements'] == 1 and len(data['items']) == 1,
                'backup_marker_unconfirmed_do_not_repeat_post')
    row = data['items'][0]
    lab.require(row['eventId'] == context['event_id'] and row['schoolName'] == 'PITR-' + context['tag'] + '-before'
                and row['status'] == 'CONFIRMED', 'backup_marker_identity_mismatch')
    marker = {'registration_id': row['id'], 'event_id': row['eventId'], 'user_id': user_id,
              'registered_at_utc': row['registeredAt'], 'confirmed_at_utc': s1.stamp()}
    lab.write_new(WORK / 'marker-before.json', marker)
    return marker


def covers_marker(latest, confirmed):
    parse = lambda value: dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    return parse(latest) >= parse(confirmed) + dt.timedelta(seconds=30)


def status():
    context = lab.read_json(WORK / 'context.json')
    lab.require(lab.current_stack() == context['connection'], 'backup_saved_target_mismatch')
    if not (WORK / 'marker-before.json').exists():
        reconcile(context)
    marker = lab.read_json(WORK / 'marker-before.json')
    source = backup_state(context['connection'])
    ready = covers_marker(source['latest_restorable_time'], marker['confirmed_at_utc'])
    record = {**source, 'marker_confirmed_at_utc': marker['confirmed_at_utc'], 'clock_margin_seconds': 30,
              'backup_covers_marker_by_time': ready,
              'scope': 'Readiness only. Actual restored marker must be checked after restoration.'}
    stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    lab.write_new(WORK / ('backup-status-' + stamp + '.json'), record)
    if ready and not (WORK / 'restore-point.json').exists():
        lab.write_new(WORK / 'restore-point.json', {'selected_at_utc': s1.stamp(), 'restore_time': source['latest_restorable_time'],
                      'source_db_identifier': context['connection']['asg_name'], 'marker_expected': marker['registration_id']})
    print('PASS: backup timestamp covers the marker; ready to prepare a separate restore plan.' if ready else
          'WAIT: backup logs have not reached the marker plus 30 seconds; run status again in a few minutes.', flush=True)
    return 0 if ready else 2


def mark():
    WORK.mkdir(parents=True, exist_ok=True)
    if (WORK / 'marker-intent.json').exists():
        return status()
    connection = lab.current_stack()
    env = {k: v for k, v in os.environ.items() if k != 'TF_DATA_DIR'}
    lab.require(lab.execute(['terraform', '-chdir=infra/terraform/environments/lab', 'output', '-raw', 'profile'], env=env).strip() == 'P4', 'p4_profile_required')
    source = backup_state(connection)
    references = sorted((w1.LOCAL / 'load-tests').glob('P4-CACHE-FAILOVER-*/verification-*.json'))
    lab.require(references and lab.read_json(references[-1])['all_checks_passed'], 'passed_cache_reference_required')
    _, dataset = w1.dataset()
    settings = lab.read_json(w1.LOCAL / 'load-data/settings.json')
    lab.require(settings['connection'] == connection and settings['prefix'] == dataset['dataset'], 'backup_dataset_target_mismatch')
    initial = s1.counters(connection, dataset)
    previous = references[-1].with_name(references[-1].name.replace('verification-', 'event-state-after-'))
    lab.require(initial == lab.read_json(previous), 'post_cache_counter_mismatch')
    event_id = dataset['events'][15]['id']
    lab.require(initial[event_id]['registeredCount'] == 0 and initial[event_id]['remaining'] >= 2, 'untouched_event_slot_16_required')
    context = {'connection': connection, 'dataset': dataset, 'event_id': event_id, 'tag': uuid.uuid4().hex[:10],
               'before_counters': initial, 'source_before': source, 'reference': references[-1].parent.name,
               'app_bundle_sha256': lab.read_json(w1.LOCAL / 'lab-release.json')['bundle_sha256']}
    if (WORK / 'context.json').exists():
        existing = lab.read_json(WORK / 'context.json')
        lab.require(existing['connection'] == connection and existing['event_id'] == event_id, 'existing_backup_context_mismatch')
        context = existing
    else:
        lab.write_new(WORK / 'context.json', context)
    client, user_id = user_client(context)
    lab.write_new(WORK / 'marker-intent.json', {'requested_at_utc': s1.stamp(), 'event_id': event_id, 'user_id': user_id,
                  'operation': 'one_synthetic_pitr_marker', 'automatic_post_retry': False})
    try:
        code, body = client.request('POST', f'/api/events/{event_id}/registrations', {'schoolName': 'PITR-' + context['tag'] + '-before'})
        acknowledged = bool(code == 201 and body.get('success'))
    except Exception:
        acknowledged = False
    lab.write_new(WORK / 'marker-response.json', {'response_at_utc': s1.stamp(), 'acknowledged': acknowledged, 'no_retry': True})
    reconcile(context, (client, user_id))
    print('PASS: one marker registration confirmed in event slot 16. Original data retained; no resources created.', flush=True)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    start = commands.add_parser('mark')
    start.add_argument('--confirm-marker-write', action='store_true', required=True)
    commands.add_parser('status')
    args = parser.parse_args()
    try:
        return mark() if args.command == 'mark' else status()
    except Exception as exc:
        print('STOP: ' + (str(exc) if isinstance(exc, lab.DataError) else type(exc).__name__) + '; private diagnostics suppressed. No automatic POST retry.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
