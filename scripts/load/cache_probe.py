"""Read-only runtime TLS/AUTH and Valkey keyspace diagnostics over SSM."""

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('cache_s1_support', ROOT / 'scripts/load/run_s1.py')
s1 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(s1)
lab = s1.lab

# No credential value is sent through SSM. The existing root-only runtime file
# supplies only the cache configuration; never print it or exception messages.
REMOTE = r'''import hashlib,json,socket,ssl,sys
try:
    wanted={'CACHE_ENABLED','REDIS_HOST','REDIS_PORT','REDIS_SSL_ENABLED','REDIS_PASSWORD'}
    config={}
    with open('/run/event-platform/backend.env') as source:
        for line in source:
            key,sep,value=line.rstrip('\r\n').partition('=')
            if sep and key in wanted: config[key]=value
    assert config['CACHE_ENABLED']=='true' and config['REDIS_SSL_ENABLED']=='true'
    raw=socket.create_connection((config['REDIS_HOST'],int(config['REDIS_PORT'])),timeout=3)
    connection=ssl.create_default_context().wrap_socket(raw,server_hostname=config['REDIS_HOST'])
    reader=connection.makefile('rb')
    def command(*parts):
        data=[str(x).encode() for x in parts]
        connection.sendall(b'*'+str(len(data)).encode()+b'\r\n'+b''.join(b'$'+str(len(x)).encode()+b'\r\n'+x+b'\r\n' for x in data))
        line=reader.readline(4096)
        if line[:1]==b'+': return line[1:-2].decode()
        if line[:1]==b'$':
            size=int(line[1:-2])
            if size==-1:return None
            assert 0<=size<=1048576
            value=reader.read(size);assert reader.read(2)==b'\r\n'
            return value.decode()
        raise RuntimeError('cache_command_failed')
    assert command('AUTH',config['REDIS_PASSWORD'])=='OK'
    assert command('PING')=='PONG'
    info=dict(line.split(':',1) for line in command('INFO','stats').splitlines() if ':' in line and not line.startswith('#'))
    valid=None
    if __CHECK_KEY__:
        value=command('GET','event-platform:v1:events:page:0:12')
        page=json.loads(value) if value else {}
        valid=page.get('totalElements')==20 and len(page.get('items',[]))==12
    result={'ok':True,'cache_enabled':True,'tls_auth_ping':True,
            'host_sha256':hashlib.sha256(config['REDIS_HOST'].encode()).hexdigest(),
            'keyspace_hits':int(info['keyspace_hits']),'keyspace_misses':int(info['keyspace_misses']),
            'cached_page_valid':valid}
    reader.close();connection.close()
    print(json.dumps(result))
except Exception:
    print(json.dumps({'ok':False,'diagnostic':'cache_runtime_check_failed'}));sys.exit(1)
'''


def collect(connection, nodes, *, check_key=False):
    lab.require(1 <= len(nodes) <= 2 and len(set(nodes)) == len(nodes), 'bounded_cache_diagnostic_nodes_required')
    script = "python3 - <<'CACHECHECK'\n" + REMOTE.replace('__CHECK_KEY__', 'True' if check_key else 'False') + '\nCACHECHECK'
    response = s1.aws(connection, 'ssm', 'send-command', '--instance-ids', *nodes,
                      '--document-name', 'AWS-RunShellScript', '--timeout-seconds', '30',
                      '--comment', 'Read-only cache TLS AUTH PING INFO diagnostic',
                      '--parameters', json.dumps({'commands': [script], 'executionTimeout': ['20']}))
    command_id = response['Command']['CommandId']
    pending, records, deadline = set(nodes), {}, time.monotonic() + 45
    while pending and time.monotonic() < deadline:
        for node in list(pending):
            try:
                item = s1.aws(connection, 'ssm', 'get-command-invocation', '--command-id', command_id, '--instance-id', node)
            except lab.DataError:
                continue
            if item['Status'] in ('Pending', 'InProgress', 'Delayed'):
                continue
            lab.require(item['Status'] == 'Success' and item.get('ResponseCode') == 0, 'cache_runtime_diagnostic_failed')
            value = json.loads(item['StandardOutputContent'])
            lab.require(value.get('ok') and value.get('tls_auth_ping') and value.get('cache_enabled'), 'cache_connection_not_verified')
            records[node] = value
            pending.remove(node)
        if pending:
            time.sleep(1)
    lab.require(not pending, 'cache_diagnostic_not_complete')
    return {'checked_at_utc': s1.stamp(), 'records': records,
            'metric_scope': 'Single Valkey server keyspace counters, not application hit/miss/error/bypass counters.'}


def check():
    connection = lab.current_stack()
    profile = lab.execute(['terraform', '-chdir=infra/terraform/environments/lab', 'output', '-raw', 'profile']).strip()
    lab.require(profile == 'P2', 'p2_profile_required')
    baseline = lab.read_json(s1.latest() / 'context.json')
    state = s1.snapshot(connection, baseline['target_group'])
    lab.require(s1.healthy(state, 2), 'two_healthy_apps_required')
    groups = s1.aws(connection, 'elasticache', 'describe-replication-groups',
                     '--replication-group-id', connection['asg_name'])['ReplicationGroups']
    lab.require(len(groups) == 1 and groups[0]['Status'] == 'available', 'valkey_not_available')
    endpoint = groups[0]['NodeGroups'][0]['PrimaryEndpoint']['Address']
    expected_host = hashlib.sha256(endpoint.encode()).hexdigest()
    nodes = sorted(item['id'] for item in state['instances'])
    before = collect(connection, nodes)
    served = set()
    for _ in range(20):
        request = urllib.request.Request(connection['base_url'] + '/api/events?page=0&size=12', headers={'Connection': 'close'})
        with urllib.request.build_opener(lab.NoRedirect()).open(request, timeout=3) as response:
            body = json.load(response)
            lab.require(response.status == 200 and body.get('success') and body['data']['totalElements'] == 20,
                        'public_cache_read_failed')
            served.add(response.headers.get('X-App-Instance'))
    after = collect(connection, nodes, check_key=True)
    counts = s1.counters(connection, baseline['dataset'])
    checks = {'both_apps_served': served == set(nodes),
              'both_runtime_cache_connections': all(row['host_sha256'] == expected_host and row['cached_page_valid']
                                                     for row in after['records'].values()),
              'api_reads_produced_cache_hits': min(row['keyspace_hits'] for row in after['records'].values())
                                               - max(row['keyspace_hits'] for row in before['records'].values()) >= 16,
              'event_counters_preserved': counts == baseline['before_counters']}
    folder = s1.w1.LOCAL
    path = folder / ('p2-cache-check-' + dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '.json')
    lab.write_new(path, {'checked_at_utc': s1.stamp(), 'connection': connection, 'nodes': nodes,
                         'before': before, 'after': after, 'checks': checks, 'all_checks_passed': all(checks.values()),
                         'limitation': 'Readiness primes the list cache. No flush, restart or business-data writes. Node counters are not application hit ratio.'})
    lab.require(all(checks.values()), 'cache_readiness_not_passed_preserve_snapshot')
    print('PASS: both apps TLS/AUTH PING, actual cached page and API-driven hits; 551-event-counter baseline preserved.')
    return 0


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        return check()
    except Exception as exc:
        print('STOP: ' + (str(exc) if isinstance(exc, lab.DataError) else type(exc).__name__) + '; private diagnostics suppressed.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
