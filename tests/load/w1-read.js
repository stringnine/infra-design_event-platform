import http from 'k6/http';
import execution from 'k6/execution';
import { Counter, Rate, Trend } from 'k6/metrics';

const cfg = JSON.parse(open(__ENV.W1_INPUT));
const localFixture = cfg.synthetic_local === true && /^http:\/\/127\.0\.0\.1:\d+$/.test(cfg.base_url);
if (!localFixture && !/^http:\/\/[a-z0-9.-]+\.elb\.amazonaws\.com$/.test(cfg.base_url)) {
  throw new Error('An operator-verified lab ALB or isolated local fixture is required.');
}
if (!Number.isInteger(cfg.rps) || cfg.rps < 1 || cfg.rps > 200 || !Number.isInteger(cfg.duration_seconds) || cfg.duration_seconds < 4) {
  throw new Error('Invalid bounded W1 configuration.');
}
if (cfg.event_ids.length !== 20 || new Set(cfg.event_ids).size !== 20) {
  throw new Error('Exactly 20 distinct dataset events are required.');
}

const errors = new Rate('unexpected_errors');
const requests = new Counter('load_requests');
const latency = {
  list: new Trend('latency_list', true),
  detail: new Trend('latency_detail', true),
  availability: new Trend('latency_availability', true),
};
const counts = {
  list: new Counter('requests_list'),
  detail: new Counter('requests_detail'),
  availability: new Counter('requests_availability'),
};
function scenario(exec, divisor) {
  const perSecond = cfg.rps / divisor;
  return {
    executor: 'constant-arrival-rate', exec, rate: cfg.rps, timeUnit: `${divisor}s`,
    duration: `${cfg.duration_seconds}s`, gracefulStop: '5s',
    preAllocatedVUs: Math.max(4, Math.ceil(perSecond * 0.5) + 4),
    maxVUs: Math.max(20, Math.ceil(perSecond * 3) + 4),
  };
}
const thresholds = {
  unexpected_errors: ['rate<0.01'],
  dropped_iterations: ['count==0'],
  load_requests: [`count>=${cfg.rps * cfg.duration_seconds}`],
};
if (cfg.phase === 'measurement') {
  for (const api of Object.keys(latency)) thresholds[`latency_${api}`] = ['p(95)<=300'];
}
export const options = {
  scenarios: { list: scenario('list', 4), detail: scenario('detail', 4), availability: scenario('availability', 2) },
  thresholds, maxRedirects: 0,
  summaryTrendStats: ['min', 'med', 'avg', 'p(95)', 'p(99)', 'max'],
  systemTags: ['status', 'method', 'name', 'scenario', 'expected_response', 'error_code'],
};

function read(api, path, eventId, page) {
  const response = http.get(cfg.base_url + path, { timeout: '3s', tags: { name: api, api } });
  let valid = false;
  try {
    const body = response.json();
    valid = response.status === 200 && body.success === true && body.data !== null;
    if (api === 'list') {
      valid = valid && body.data.totalElements === 20 && body.data.page === page
        && Array.isArray(body.data.items) && body.data.items.length === (page === 0 ? 12 : 8);
    } else if (api === 'detail') {
      valid = valid && body.data.id === eventId;
    } else {
      valid = valid && body.data.eventId === eventId && Number.isInteger(body.data.remaining)
        && body.data.remaining >= 0 && body.data.remaining <= body.data.capacity;
    }
  } catch (_) { valid = false; }
  requests.add(1);
  counts[api].add(1);
  errors.add(!valid);
  latency[api].add(response.timings.duration);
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
  const metric = (name) => data.metrics[name]?.values || {};
  const report = {
    phase: cfg.phase, target_rps: cfg.rps, nominal_seconds: cfg.duration_seconds,
    elapsed_seconds: data.state.testRunDurationMs / 1000,
    requests: metric('http_reqs').count || 0, actual_rps: metric('http_reqs').rate || 0,
    unexpected_error_rate: metric('unexpected_errors').rate ?? null,
    dropped_iterations: metric('dropped_iterations').count || 0,
    apis: {}, thresholds_passed: true,
  };
  for (const api of Object.keys(latency)) {
    report.apis[api] = { requests: metric(`requests_${api}`).count || 0, ...metric(`latency_${api}`) };
  }
  for (const value of Object.values(data.metrics)) {
    for (const threshold of Object.values(value.thresholds || {})) {
      if (!threshold.ok) report.thresholds_passed = false;
    }
  }
  const lines = [
    `W1 ${cfg.phase}: target=${cfg.rps} RPS, nominal=${cfg.duration_seconds}s`,
    `requests=${report.requests}, actual_rps=${report.actual_rps.toFixed(2)}, unexpected_error_rate=${report.unexpected_error_rate}, dropped_iterations=${report.dropped_iterations}`,
    ...Object.entries(report.apis).map(([api, value]) => `${api}: count=${value.requests}, p50=${value.med}ms, p95=${value['p(95)']}ms, p99=${value['p(99)']}ms`),
    `thresholds_passed=${report.thresholds_passed}`,
  ];
  return {
    [`${__ENV.W1_OUTPUT}/summary.json`]: JSON.stringify(data, null, 2),
    [`${__ENV.W1_OUTPUT}/result.json`]: JSON.stringify(report, null, 2),
    stdout: lines.join('\n') + '\n',
  };
}
