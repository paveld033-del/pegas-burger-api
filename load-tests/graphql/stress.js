// Stress: ramp load in stages until thresholds break, to find the ceiling.
//   k6 run -e BASE_URL=http://localhost:8000 -e MAX_VUS=200 load-tests/graphql/stress.js
import { sleep } from "k6";
import { CURRENT_USER, USERS_CONNECTION, gql, noGraphQLErrors, setupUser } from "./lib.js";

const MAX_VUS = Number(__ENV.MAX_VUS || 100);
const SEED_USERS = Number(__ENV.SEED_USERS || 25);

export const options = {
  stages: [
    { duration: "1m", target: Math.ceil(MAX_VUS * 0.25) },
    { duration: "2m", target: Math.ceil(MAX_VUS * 0.5) },
    { duration: "2m", target: MAX_VUS },
    { duration: "2m", target: MAX_VUS },
    { duration: "1m", target: 0 },
  ],
  thresholds: {
    // Looser than baseline — the point is to see WHERE things degrade.
    http_req_failed: ["rate<0.05"],
    http_req_duration: ["p(95)<2000", "p(99)<5000"],
    checks: ["rate>0.95"],
  },
};

export function setup() {
  return Array.from({ length: SEED_USERS }, (_, i) => setupUser(1000 + i));
}

export default function (users) {
  const user = users[(__VU - 1) % users.length];
  if (Math.random() < 0.6) {
    noGraphQLErrors(gql(CURRENT_USER, {}, user.token, "CurrentUser"), "CurrentUser");
  } else {
    noGraphQLErrors(
      gql(USERS_CONNECTION, { first: 20 }, user.token, "UsersConnection"),
      "UsersConnection",
    );
  }
  sleep(Math.random() * 1.5);
}
