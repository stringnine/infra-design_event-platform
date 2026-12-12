import http from 'k6/http';
import execution from 'k6/execution';
import { SharedArray } from 'k6/data';
import { Counter, Rate, Trend } from 'k6/metrics';

const cfg = JSON.parse(open(__ENV.LOAD_INPUT));
const sessions = new SharedArray('W2 private sessions', () => {
  const items = JSON.parse(open(__ENV.W2_SESSIONS));
  if (new Set(items.map((item) => item.user_id)).size !== items.length) {
    throw new Error('Booking users must be distinct.');
  }
  return items;
});
const synthetic = cfg.synthetic_local === true && /^http:\/\/127\.0\.0\.1:\d+$/.test(cfg.base_url);
if (!synthetic && (!/^http:\/\/[a-z0-9.-]+\.elb\.amazonaws\.com$/.test(cfg.base_url)
    || cfg.rps !== 200 || cfg.duration_seconds !== 10 || cfg.booking_count !== 500)) {
  throw new Error('Only the verified 200 RPS / 10 second lab booking configuration is supported.');
}
if (sessions.length !== cfg.booking_count || cfg.booking_count !== cfg.rps * cfg.duration_seconds / 4
    || cfg.event_ids.length !== 20) {
  throw new Error('A distinct prepared session is required for every scheduled booking.');
}

const errors = new Rate('unexpected_errors');
const total = new Counter('load_requests');
const confirmed = new Counter('booking_confirmed');
const conflicts = new Counter('booking_conflicts');
const unknown = new Counter('booking_unknown');
const authErrors = new Counter('booking_auth_errors');
const apiNames = ['list', 'detail', 'availability', 'booking'];
const latency = {}, count = {};
for (const api of apiNames) {
  latency[api] = new Trend(`latency_${api}`, true);
  count[api] = new Counter(`requests_${api}`);
}
const divisors = { list: 8, detail: 8, availability: 2, booking: 4 };
const scenarios = {};
for (const api of apiNames) {
  const vus = Math.max(4, Math.ceil(cfg.rps / divisors[api] * 2) + 4);
  scenarios[api] = { executor: 'constant-arrival-rate', exec: api, rate: cfg.rps,
    timeUnit: `${divisors[api]}s`, duration: `${cfg.duration_seconds}s`, gracefulStop: '6s',
    preAllocatedVUs: vus, maxVUs: vus };
}
export const options = {
  scenarios, maxRedirects: 0,
  thresholds: {
    unexpected_errors: ['rate<0.01'], dropped_iterations: ['count==0'],
    load_requests: [`count==${cfg.rps * cfg.duration_seconds}`],
    requests_booking: [`count==${cfg.booking_count}`],
    booking_confirmed: [`count==${cfg.booking_count}`],
  },
  summaryTrendStats: ['min', 'med', 'avg', 'p(95)', 'p(99)', 'max'],
  systemTags: ['status', 'method', 'name', 'scenario', 'expected_response', 'error_code'],
};

function index(api) {
  const n = execution.scenario.iterationInTest;
  // Arrival executors may start one extra boundary iteration. Never send an extra POST.
  return n < cfg.rps * cfg.duration_seconds / divisors[api] ? n : null;
}
function send(api, path, payload = null, session = null) {
  const headers = { Accept: 'application/json' };
  if (session) {
    headers.Cookie = session.cookie;
    headers[session.csrf_header] = session.csrf_token;
    headers['Content-Type'] = 'application/json';
  }
  const response = http.request(session ? 'POST' : 'GET', cfg.base_url + path, payload, {
    timeout: '5s', headers, tags: { name: api, api },
    responseCallback: http.expectedStatuses(session ? 201 : 200),
  });
  let valid = false;
  try {
    const body = response.json();
    valid = response.status === (session ? 201 : 200) && body.success === true && body.data !== null;
    if (api === 'booking') valid = valid && body.data.eventId === cfg.target_event_id && body.data.status === 'CONFIRMED';
    else if (api === 'list') valid = valid && body.data.totalElements === 20 && Array.isArray(body.data.items);
    else if (api === 'detail') valid = valid && cfg.event_ids.includes(body.data.id);
    else valid = valid && body.data.eventId === cfg.target_event_id
      && Number.isInteger(body.data.registeredCount) && body.data.remaining >= 0
      && body.data.remaining + body.data.registeredCount === body.data.capacity;
  } catch (_) { valid = false; }
  total.add(1); count[api].add(1); latency[api].add(response.timings.duration); errors.add(!valid);
  if (api === 'booking') {
    confirmed.add(valid ? 1 : 0);
    conflicts.add(response.status === 409 ? 1 : 0);
    unknown.add(response.status === 0 ? 1 : 0);
    authErrors.add([401, 403].includes(response.status) ? 1 : 0);
  }
}
export function list() {
  const n = index('list');
  if (n !== null) send('list', `/api/events?page=${n % 2}&size=12`);
}
export function detail() {
  const n = index('detail');
  if (n !== null) send('detail', `/api/events/${cfg.event_ids[n % 20]}`);
}
export function availability() {
  if (index('availability') !== null) send('availability', `/api/events/${cfg.target_event_id}/availability`);
}
export function booking() {
  const n = index('booking');
  if (n !== null) send('booking', `/api/events/${cfg.target_event_id}/registrations`,
    JSON.stringify({ schoolName: '가상대학교' }), sessions[n]);
}
export function handleSummary(data) {
  const metric = (name) => data.metrics[name]?.values || {};
  const result = { phase: 'measurement', workload: 'W2', target_rps: cfg.rps,
    nominal_seconds: cfg.duration_seconds, elapsed_seconds: data.state.testRunDurationMs / 1000,
    requests: metric('http_reqs').count || 0, actual_rps: metric('http_reqs').rate || 0,
    unexpected_error_rate: metric('unexpected_errors').rate ?? null,
    dropped_iterations: metric('dropped_iterations').count || 0,
    booking_confirmed: metric('booking_confirmed').count || 0,
    booking_conflicts: metric('booking_conflicts').count || 0,
    booking_unknown: metric('booking_unknown').count || 0,
    booking_auth_errors: metric('booking_auth_errors').count || 0, apis: {}, thresholds_passed: true,
    booking_p95_1s_reference_only: (metric('latency_booking')['p(95)'] ?? Infinity) <= 1000 };
  for (const api of apiNames) result.apis[api] = { requests: metric(`requests_${api}`).count || 0, ...metric(`latency_${api}`) };
  for (const value of Object.values(data.metrics)) {
    for (const threshold of Object.values(value.thresholds || {})) if (!threshold.ok) result.thresholds_passed = false;
  }
  const lines = [`W2: requests=${result.requests}, actual_rps=${result.actual_rps.toFixed(2)}, unexpected_error_rate=${result.unexpected_error_rate}, dropped_iterations=${result.dropped_iterations}`,
    `booking_confirmed=${result.booking_confirmed}, conflicts=${result.booking_conflicts}, unknown=${result.booking_unknown}, auth_errors=${result.booking_auth_errors}`,
    ...apiNames.map((api) => `${api}: requests=${result.apis[api].requests}, p95=${result.apis[api]['p(95)']}ms`),
    `thresholds_passed=${result.thresholds_passed}`];
  return { [`${__ENV.LOAD_OUTPUT}/summary.json`]: JSON.stringify(data, null, 2),
    [`${__ENV.LOAD_OUTPUT}/result.json`]: JSON.stringify(result, null, 2), stdout: lines.join('\n') + '\n' };
}
