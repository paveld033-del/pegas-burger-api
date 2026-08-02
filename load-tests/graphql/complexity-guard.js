// Demand-control verification under load: expensive queries near the cost
// limit succeed; queries above the limit are rejected fast and cheaply.
//   k6 run -e BASE_URL=http://localhost:8000 load-tests/graphql/complexity-guard.js
import { check, sleep } from "k6";
import { gql, setupUser } from "./lib.js";

export const options = {
  vus: Number(__ENV.VUS || 10),
  duration: __ENV.DURATION || "1m",
  thresholds: {
    checks: ["rate>0.99"],
    // Rejections must be near-instant: no parsing beyond the AST walk.
    "http_req_duration{kind:rejected}": ["p(95)<100"],
  },
};

// ~cost 800 with default settings: inside the 1000 budget.
const NEAR_LIMIT = `
query NearLimit {
  users(first: 79) {
    nodes { id email fullName createdAt sessions { id } }
  }
}`;

// Far above the budget: must be rejected with QUERY_TOO_COMPLEX.
const OVER_LIMIT = `
query OverLimit {
  users(first: 100) {
    nodes { id email fullName role isActive createdAt updatedAt version
            sessions { id createdAt expiresAt isRevoked userAgent } }
  }
}`;

export function setup() {
  return setupUser(3000);
}

export default function (user) {
  const ok = gql(NEAR_LIMIT, {}, user.token, "NearLimit");
  check(ok, {
    "near-limit query executes": (r) => r.status === 200 && !r.json().errors,
  });

  const rejected = gql(OVER_LIMIT, {}, user.token, "OverLimit");
  rejected.request; // tag manually below since gql tags by operation
  check(rejected, {
    "over-limit rejected with 400": (r) => r.status === 400,
    "code is QUERY_TOO_COMPLEX": (r) => {
      const body = r.json();
      return body.errors && body.errors[0].extensions.code === "QUERY_TOO_COMPLEX";
    },
  }, { kind: "rejected" });

  sleep(0.5);
}
