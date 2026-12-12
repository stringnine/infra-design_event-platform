import http from 'k6/http';
import execution from 'k6/execution';
import { Counter, Rate, Trend } from 'k6/metrics';

const cfg = JSON.parse(open(__ENV.LOAD_INPUT));
const local = cfg.synthetic_local === true && /^http:\/\/127\.0\.0\.1:\d+$/.test(cfg.base_url);
if ((!local && !/^http:\/\/[a-z0-9.-]+\.elb\.amazonaws\.com$/.test(cfg.base_url))
    || cfg.rps !== 20 || !Number.isInteger(cfg.duration_seconds) || cfg.duration_seconds < 4
    || cfg.duration_seconds > 600 || cfg.event_ids.length !== 20 || new Set(cfg.event_ids).size !== 20) {
  throw new Error('A bounded, operator-verified S1 target and 20 dataset events are required.');
}
const failed = new Rate('read_failures');
const counts = new Counter('load_requests');
const latency = new Trend('read_latency', true);
const baselineLatency = new Trend('baseline_success_latency', true);
const faultWindowLatency = new Trend('fault_window_success_latency', true);
const apiLatency = Object.fromEntries(['list', 'detail', 'availability'].map(name => [name, new Trend(`latency_${name}`, true)]));
const baselineFailures = new Rate('baseline_failures');
const faultWindowFailures = new Rate('fault_window_failures');
function scenario(exec, divisor) {
  return { executor: 'constant-arrival-rate', exec, rate: cfg.rps, timeUnit: `${divisor}s`,
    duration: `${cfg.duration_seconds}s`, gracefulStop: '4s', preAllocatedVUs: 40, maxVUs: 80 };
}
export const options = {
  scenarios: { list: scenario('list', 4), detail: scenario('detail', 4), availability: scenario('availability', 2) },
  // Outage errors are evidence. Only generator completeness is a run threshold.
  thresholds: { dropped_iterations: ['count==0'], load_requests: [`count>=${cfg.rps * cfg.duration_seconds}`] },
  maxRedirects: 0, summaryTrendStats: ['min', 'med', 'avg', 'p(95)', 'p(99)', 'max'],
  systemTags: ['status', 'method', 'name', 'scenario', 'expected_response', 'error_code'],
};
export function setup() {
  console.log('S1_LOAD_READY_UTC=' + new Date().toISOString());
}
function read(api, path, id, page) {
  const baseline = execution.instance.currentTestRunDuration < cfg.baseline_seconds * 1000;
  const response = http.get(cfg.base_url + path, { timeout: '3s', tags: { name: api, api, period: baseline ? 'baseline' : 'fault_window' } });
  let ok = false;
  try {
    const body = response.json();
    ok = response.status === 200 && body.success === true && body.data !== null;
    if (api === 'list') ok = ok && body.data.totalElements === 20 && body.data.page === page
      && Array.isArray(body.data.items) && body.data.items.length === (page === 0 ? 12 : 8);
    else if (api === 'detail') ok = ok && body.data.id === id;
    else ok = ok && body.data.eventId === id && Number.isInteger(body.data.remaining)
      && body.data.remaining >= 0 && body.data.remaining <= body.data.capacity;
  } catch (_) { ok = false; }
  counts.add(1); failed.add(!ok); latency.add(response.timings.duration);
  apiLatency[api].add(response.timings.duration);
  if (ok) (baseline ? baselineLatency : faultWindowLatency).add(response.timings.duration);
  (baseline ? baselineFailures : faultWindowFailures).add(!ok);
}
export function list() {
  const page = execution.scenario.iterationInTest % 2;
  read('list', `/api/events?page=${page}&size=12`, null, page);
}
export function detail() {
  const id = cfg.event_ids[execution.scenario.iterationInTest % 20];
  read('detail', `/api/events/${id}`, id, null);
}
export function availability() {
  const id = cfg.event_ids[execution.scenario.iterationInTest % 20];
  read('availability', `/api/events/${id}/availability`, id, null);
}
export function handleSummary(data) {
  const metric = name => data.metrics[name]?.values || {};
  const report = { workload: 'S1-W1', target_rps: cfg.rps, nominal_seconds: cfg.duration_seconds,
    requests: metric('http_reqs').count || 0, actual_rps: metric('http_reqs').rate || 0,
    elapsed_seconds: data.state.testRunDurationMs / 1000, read_failure_rate: metric('read_failures').rate ?? null,
    baseline_failure_rate: metric('baseline_failures').rate ?? null,
    scheduled_fault_window_failure_rate: metric('fault_window_failures').rate ?? null,
    dropped_iterations: metric('dropped_iterations').count || 0, latency: metric('read_latency'),
    baseline_success_latency: metric('baseline_success_latency'), fault_window_success_latency: metric('fault_window_success_latency'),
    api_latency_including_failures: Object.fromEntries(Object.keys(apiLatency).map(name => [name, metric(`latency_${name}`)])),
    generator_thresholds_passed: Object.values(data.metrics).every(item => Object.values(item.thresholds || {}).every(value => value.ok)),
    note: 'Intentional outage retained; actual fault timing is in fault-command.json and command-states.json.' };
  return { [`${__ENV.LOAD_OUTPUT}/summary.json`]: JSON.stringify(data, null, 2),
    [`${__ENV.LOAD_OUTPUT}/result.json`]: JSON.stringify(report, null, 2),
    stdout: `S1 requests=${report.requests}, failure_rate=${report.read_failure_rate}, drops=${report.dropped_iterations}\n` };
}
