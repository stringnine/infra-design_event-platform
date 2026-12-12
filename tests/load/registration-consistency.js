import http from 'k6/http';
import execution from 'k6/execution';
import { SharedArray } from 'k6/data';
import { Counter, Rate, Trend } from 'k6/metrics';

const cfg = JSON.parse(open(__ENV.LOAD_INPUT));
const sessions = new SharedArray('Consistency sessions', () => JSON.parse(open(__ENV.W2_SESSIONS)));
const local = cfg.synthetic_local === true && /^http:\/\/127\.0\.0\.1:\d+$/.test(cfg.base_url);
if (!local && (!/^http:\/\/[a-z0-9.-]+\.elb\.amazonaws\.com$/.test(cfg.base_url)
    || (cfg.case_name === 'capacity' ? cfg.request_count !== 500 || cfg.expected_confirmed !== 50
      : cfg.case_name !== 'duplicate' || cfg.request_count !== 20 || cfg.expected_confirmed !== 1))) {
  throw new Error('A bounded verified lab consistency configuration is required.');
}
if (sessions.length < (cfg.case_name === 'capacity' ? cfg.request_count : 1)) throw new Error('Prepared sessions missing.');
const requests = new Counter('load_requests'), confirmed = new Counter('confirmed');
const rejected = new Counter('expected_rejected'), errors = new Rate('unexpected_errors');
const unknown = new Counter('unknown_results'), latency = new Trend('registration_latency', true);
const successLatency = new Trend('confirmed_latency', true), rejectionLatency = new Trend('rejection_latency', true);
const offset = new Trend('request_start_offset_ms', true);
export const options = {
  scenarios: { race: { executor: 'per-vu-iterations', vus: cfg.request_count, iterations: 1,
    maxDuration: `${cfg.duration_seconds}s`, gracefulStop: '16s' } }, maxRedirects: 0,
  thresholds: { load_requests: [`count==${cfg.request_count}`], confirmed: [`count==${cfg.expected_confirmed}`],
    expected_rejected: [`count==${cfg.request_count - cfg.expected_confirmed}`], unexpected_errors: ['rate==0'],
    dropped_iterations: ['count==0'] },
  summaryTrendStats: ['min', 'med', 'avg', 'p(95)', 'p(99)', 'max'],
  systemTags: ['status', 'method', 'name', 'scenario', 'expected_response', 'error_code'],
};
export default function () {
  const n = execution.scenario.iterationInTest;
  const session = sessions[cfg.case_name === 'capacity' ? n : 0];
  offset.add(Date.now() - execution.scenario.startTime);
  const response = http.post(cfg.base_url + `/api/events/${cfg.target_event_id}/registrations`,
    JSON.stringify({ schoolName: '가상대학교' }), { timeout: '15s',
      headers: { Cookie: session.cookie, [session.csrf_header]: session.csrf_token, 'Content-Type': 'application/json' },
      tags: { name: 'registration-race' }, responseCallback: http.expectedStatuses(201, 409) });
  let good = false, expected = false;
  try {
    const body = response.json();
    good = response.status === 201 && body.success === true && body.data.eventId === cfg.target_event_id
      && body.data.status === 'CONFIRMED';
    expected = response.status === 409 && body.success === false && body.code === cfg.expected_code;
  } catch (_) { /* Never log raw bodies or cookies. */ }
  requests.add(1); confirmed.add(good ? 1 : 0); rejected.add(expected ? 1 : 0);
  errors.add(!good && !expected); unknown.add(response.status === 0 ? 1 : 0);
  latency.add(response.timings.duration);
  if (good) successLatency.add(response.timings.duration);
  if (expected) rejectionLatency.add(response.timings.duration);
}
export function handleSummary(data) {
  const metric = (name) => data.metrics[name]?.values || {};
  const result = { phase: cfg.case_name, workload: 'consistency', nominal_seconds: cfg.duration_seconds,
    elapsed_seconds: data.state.testRunDurationMs / 1000, requests: metric('http_reqs').count || 0,
    actual_rps: metric('http_reqs').rate || 0, unexpected_error_rate: metric('unexpected_errors').rate ?? null,
    confirmed: metric('confirmed').count || 0, expected_rejected: metric('expected_rejected').count || 0,
    expected_code: cfg.expected_code, unknown_results: metric('unknown_results').count || 0,
    dropped_iterations: metric('dropped_iterations').count || 0,
    send_start_spread_ms: (metric('request_start_offset_ms').max || 0) - (metric('request_start_offset_ms').min || 0),
    confirmed_latency: metric('confirmed_latency'), rejection_latency: metric('rejection_latency'),
    apis: { registration: { requests: metric('http_reqs').count || 0, ...metric('registration_latency') } },
    thresholds_passed: true };
  for (const value of Object.values(data.metrics)) {
    for (const threshold of Object.values(value.thresholds || {})) if (!threshold.ok) result.thresholds_passed = false;
  }
  const fields = [['Requests', result.requests], ['Confirmed', result.confirmed], ['Expected rejections', result.expected_rejected],
    ['Unexpected error rate', result.unexpected_error_rate], ['Unknown responses', result.unknown_results],
    ['Request start spread (ms)', result.send_start_spread_ms], ['Thresholds passed', result.thresholds_passed]];
  const html = `<!doctype html><meta charset="utf-8"><title>Registration consistency</title>
    <style>body{font:18px sans-serif;max-width:900px;margin:40px auto}td,th{padding:12px;border:1px solid #ddd}table{border-collapse:collapse}</style>
    <h1>${cfg.case_name} consistency</h1><p>Expected rejection: ${cfg.expected_code}</p><table>
    ${fields.map(([label, value]) => `<tr><th>${label}</th><td>${value}</td></tr>`).join('')}</table>
    <p>Correctness test; rejection responses are expected outcomes. Not a sustained RPS benchmark.</p>`;
  return { [`${__ENV.LOAD_OUTPUT}/result.json`]: JSON.stringify(result, null, 2),
    [`${__ENV.LOAD_OUTPUT}/summary.json`]: JSON.stringify(data, null, 2), [`${__ENV.LOAD_OUTPUT}/result.html`]: html,
    stdout: `${cfg.case_name}: confirmed=${result.confirmed}, expected_rejected=${result.expected_rejected}, unexpected_error_rate=${result.unexpected_error_rate}, thresholds_passed=${result.thresholds_passed}\n` };
}
