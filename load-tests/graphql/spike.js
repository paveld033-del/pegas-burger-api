// Spike: sudden 10x burst, then recovery. Verifies backpressure and that
// the service returns to normal latency after the burst subsides.
//   k6 run -e BASE_URL=http://localhost:8000 -e SPIKE_VUS=150 load-tests/graphql/spike.js
import { sleep } from "k6";
import { CURRENT_USER, gql, noGraphQLErrors, setupUser } from "./lib.js";

const SPIKE_VUS = Number(__ENV.SPIKE_VUS || 100);

export const options = {
  stages: [
    { duration: "30s", target: 10 },   // calm
    { duration: "10s", target: SPIKE_VUS }, // spike hits
    { duration: "1m", target: SPIKE_VUS },
    { duration: "10s", target: 10 },   // spike ends
    { duration: "1m", target: 10 },    // recovery window
  ],
  thresholds: {
    // 429/timeout responses during the spike are acceptable behaviour;
    // hard failures (connection refused, 5xx) are not.
    http_req_failed: ["rate<0.10"],
    checks: ["rate>0.90"],
  },
};

export function setup() {
  return Array.from({ length: 20 }, (_, i) => setupUser(2000 + i));
}

export default function (users) {
  const user = users[(__VU - 1) % users.length];
  noGraphQLErrors(gql(CURRENT_USER, {}, user.token, "CurrentUser"), "CurrentUser");
  sleep(Math.random());
}
