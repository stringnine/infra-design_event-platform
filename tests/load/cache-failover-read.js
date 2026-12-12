import { options as baseOptions, list, detail, availability, handleSummary as baseSummary } from './w1-read.js';
const cfg = JSON.parse(open(__ENV.W1_INPUT));
const fixture = cfg.synthetic_local === true && /^http:\/\/127\.0\.0\.1:\d+$/.test(cfg.base_url);
if (cfg.rps !== 20 || (!fixture && cfg.duration_seconds !== 600)) throw new Error('Reviewed cache fault load required.');
export const options = { ...baseOptions,
  scenarios: Object.fromEntries(Object.entries(baseOptions.scenarios).map(([name, value]) => [name, { ...value, preAllocatedVUs: 40, maxVUs: 80 }])),
  thresholds: { dropped_iterations: ['count==0'], load_requests: [`count>=${Math.ceil(cfg.rps * cfg.duration_seconds * 0.999)}`] },
};
export function setup() { console.log('CACHE_LOAD_READY_UTC=' + new Date().toISOString()); }
export { list, detail, availability };
export function handleSummary(data) {
  const output = baseSummary(data);
  const path = `${__ENV.W1_OUTPUT}/result.json`;
  const report = JSON.parse(output[path]);
  report.threshold_scope = 'Generator only; service, primary promotion and resumed cache hits assessed separately.';
  output[path] = JSON.stringify(report, null, 2);
  return output;
}
