// Smoke test: is the deployment functional at all? 1 VU, strict thresholds.
//   k6 run -e BASE_URL=https://api.example.com load-tests/graphql/smoke.js
import http from "k6/http";
import { check, sleep } from "k6";
import {
  BASE_URL, CURRENT_USER, HOST_HEADER, USERS_CONNECTION, gql, noGraphQLErrors, setupUser,
} from "./lib.js";

export const options = {
  vus: 1,
  iterations: 10,
  thresholds: {
    checks: ["rate==1.0"],
    http_req_duration: ["p(95)<1000"],
    http_req_failed: ["rate==0"],
  },
};

export function setup() {
  return setupUser(0);
}

export default function (user) {
  const live = http.get(`${BASE_URL}/health/live`, HOST_HEADER ? { headers: { Host: HOST_HEADER } } : {});
  check(live, { "liveness 200": (r) => r.status === 200 });

  noGraphQLErrors(gql(CURRENT_USER, {}, user.token, "CurrentUser"), "CurrentUser");
  noGraphQLErrors(
    gql(USERS_CONNECTION, { first: 5 }, user.token, "UsersConnection"),
    "UsersConnection",
  );
  sleep(1);
}
