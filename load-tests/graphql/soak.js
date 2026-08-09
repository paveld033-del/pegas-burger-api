// Soak: sustained realistic traffic. Run only against a disposable environment.
// k6 run -e BASE_URL=http://localhost:8000 -e VUS=20 -e DURATION=30m \
//   -e LOAD_TEST_TARGET=disposable load-tests/graphql/soak.js
import { sleep } from "k6";
import { CURRENT_USER, USERS_CONNECTION, gql, noGraphQLErrors, setupUser } from "./lib.js";

const VUS = Number(__ENV.VUS || 20);

export const options = {
  vus: VUS,
  duration: __ENV.DURATION || "30m",
  thresholds: {
    checks: ["rate>0.99"],
    http_req_failed: ["rate<0.01"],
    http_req_duration: ["p(95)<750", "p(99)<1500"],
  },
};

export function setup() {
  if (__ENV.LOAD_TEST_TARGET !== "disposable") {
    throw new Error("Set LOAD_TEST_TARGET=disposable; never soak-test production.");
  }
  return Array.from({ length: VUS }, (_, i) => setupUser(20_000 + i));
}

export default function (users) {
  const user = users[(__VU - 1) % users.length];
  if (Math.random() < 0.75) {
    noGraphQLErrors(gql(CURRENT_USER, {}, user.token, "CurrentUser"), "CurrentUser");
  } else {
    noGraphQLErrors(
      gql(USERS_CONNECTION, { first: 20 }, user.token, "UsersConnection"),
      "UsersConnection",
    );
  }
  sleep(Math.random() * 2 + 0.5);
}
