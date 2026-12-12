import execution from 'k6/execution';
import { list as readList, detail as readDetail, availability as readAvailability, handleSummary as baseSummary } from './w1-read.js';

const cfg = JSON.parse(open(__ENV.W1_INPUT));
const fixture = cfg.synthetic_local === true && /^http:\/\/127\.0\.0\.1:\d+$/.test(cfg.base_url);
const names = ['normal', 'ramp_up', 'peak', 'ramp_down', 'recovery'];
const targets = [20, 200, 200, 20, 20];
const productionSeconds = [120, 120, 600, 120, 120];
if (!Array.isArray(cfg.stages) || cfg.stages.length !== 5 || cfg.start_rps !== 20
    || cfg.stages.some((stage, i) => stage.name !== names[i] || stage.target_rps !== targets[i]
      || !Number.isInteger(stage.seconds) || stage.seconds < 1 || (!fixture && stage.seconds !== productionSeconds[i]))) {
  throw new Error('The reviewed 20 -> 200 -> 20 growth curve is required.');
}
const duration = cfg.stages.reduce((sum, stage) => sum + stage.seconds, 0);
if (duration !== cfg.duration_seconds) throw new Error('Stage duration mismatch.');
let previous = cfg.start_rps;
const expected = cfg.stages.reduce((sum, stage) => {
  const count = (previous + stage.target_rps) * stage.seconds / 2;
  previous = stage.target_rps;
  return sum + count;
}, 0);
if (cfg.expected_requests !== expected) throw new Error('Integrated request count mismatch.');

function scenario(exec, divisor) {
  const perSecond = 200 / divisor;
  return { executor: 'ramping-arrival-rate', exec, startRate: cfg.start_rps, timeUnit: `${divisor}s`,
    stages: cfg.stages.map(stage => ({ target: stage.target_rps, duration: `${stage.seconds}s` })),
    gracefulStop: '5s', preAllocatedVUs: Math.ceil(perSecond) + 10, maxVUs: Math.ceil(perSecond * 3) + 10 };
}
const thresholds = {
  unexpected_errors: ['rate<0.01'], dropped_iterations: ['count==0'],
  // Prospectively allow 0.1% scheduling/count variation for an integrated ramp.
  // This never changes the previous constant-rate test's exact-count verdict.
  load_requests: [`count>=${Math.ceil(cfg.expected_requests * 0.999)}`],
};
for (const name of names) {
  thresholds[`unexpected_errors{phase:${name}}`] = ['rate<0.01'];
  for (const api of ['list', 'detail', 'availability']) {
    thresholds[`latency_${api}{phase:${name}}`] = ['p(95)<=300'];
    thresholds[`requests_${api}{phase:${name}}`] = ['count>=1'];
  }
}
export const options = {
  scenarios: { list: scenario('list', 4), detail: scenario('detail', 4), availability: scenario('availability', 2) },
  thresholds, maxRedirects: 0, summaryTrendStats: ['min', 'med', 'avg', 'p(95)', 'p(99)', 'max'],
  systemTags: ['status', 'method', 'name', 'scenario', 'expected_response', 'error_code'],
};
function phase() {
  const elapsed = Math.max(0, (Date.now() - execution.scenario.startTime) / 1000);
  let end = 0;
  for (const stage of cfg.stages) {
    end += stage.seconds;
    if (elapsed < end) return stage.name;
  }
  return names[names.length - 1];
}
function invoke(action) {
  execution.vu.metrics.tags.phase = phase();
  action();
}
export function list() { invoke(readList); }
export function detail() { invoke(readDetail); }
export function availability() { invoke(readAvailability); }

export function handleSummary(data) {
  const output = baseSummary(data);
  const path = `${__ENV.W1_OUTPUT}/result.json`;
  const report = JSON.parse(output[path]);
  delete report.target_rps;
  report.workload = 'S2-W1-growth';
  report.normal_rps = 20;
  report.peak_rps = 200;
  report.expected_requests_integrated = cfg.expected_requests;
  report.request_coverage = report.requests / cfg.expected_requests;
  report.request_coverage_threshold = 0.999;
  report.phases = {};
  for (const stage of cfg.stages) {
    const metric = (name) => data.metrics[`${name}{phase:${stage.name}}`]?.values || {};
    const apis = {};
    for (const api of ['list', 'detail', 'availability']) {
      apis[api] = { requests: metric(`requests_${api}`).count || 0, ...metric(`latency_${api}`) };
    }
    const count = Object.values(apis).reduce((sum, item) => sum + item.requests, 0);
    report.phases[stage.name] = { nominal_seconds: stage.seconds, target_end_rps: stage.target_rps,
      requests: count, requests_per_nominal_stage_second: count / stage.seconds,
      unexpected_error_rate: metric('unexpected_errors').rate ?? null, apis };
  }
  report.rate_note = 'Phase counters use request-start tags and nominal stage seconds; ramp average is not its end target.';
  output[path] = JSON.stringify(report, null, 2);
  output.stdout = [`Growth 20 -> 200 -> 20: ${duration}s, requests=${report.requests}, coverage=${report.request_coverage}`,
    ...Object.entries(report.phases).map(([name, item]) => `${name}: requests=${item.requests}, stage_rate=${item.requests_per_nominal_stage_second}, errors=${item.unexpected_error_rate}`),
    `dropped_iterations=${report.dropped_iterations}, thresholds_passed=${report.thresholds_passed}`].join('\n') + '\n';
  return output;
}
