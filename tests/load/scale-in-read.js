import { options as baseOptions, list, detail, availability, handleSummary } from './w1-read.js';

const cfg = JSON.parse(open(__ENV.W1_INPUT));
const fixture = cfg.synthetic_local === true && /^http:\/\/127\.0\.0\.1:\d+$/.test(cfg.base_url);
if (cfg.rps !== 20 || (!fixture && cfg.duration_seconds !== 120)) {
  throw new Error('Scale-in observation must use bounded 20 RPS, 120-second chunks.');
}
export const options = {
  ...baseOptions,
  thresholds: {
    unexpected_errors: ['rate<0.01'], dropped_iterations: ['count==0'],
    load_requests: [`count>=${Math.ceil(cfg.rps * cfg.duration_seconds * 0.999)}`],
    latency_list: ['p(95)<=300'], latency_detail: ['p(95)<=300'], latency_availability: ['p(95)<=300'],
  },
};
export { list, detail, availability, handleSummary };
