// Baseline: realistic mixed workload at moderate constant load.
// Establishes the numbers every future comparison is judged against.
//
//   k6 run -e BASE_URL=http://localhost:8000 -e VUS=20 -e DURATION=5m \
//     load-tests/graphql/baseline.js
import { sleep } from "k6";
import {
  CURRENT_USER, USERS_CONNECTION, USER_DETAILS, UPDATE_USER,
  gql, noGraphQLErrors, setupUser,
} from "./lib.js";

const VUS = Number(__ENV.VUS || 20);

export const options = {
  vus: VUS,
  duration: __ENV.DURATION || "5m",
  thresholds: {
    checks: ["rate>0.99"],
    http_req_failed: ["rate<0.01"],
    "http_req_duration{operation:CurrentUser}": ["p(95)<300", "p(99)<800"],
    "http_req_duration{operation:UsersConnection}": ["p(95)<500", "p(99)<1200"],
    "http_req_duration{operation:UserDetails}": ["p(95)<500", "p(99)<1200"],
    "http_req_duration{operation:UpdateCurrentUser}": ["p(95)<800", "p(99)<1500"],
  },
};

export function setup() {
  return Array.from({ length: VUS }, (_, i) => setupUser(i));
}

export default function (users) {
  const user = users[(__VU - 1) % users.length];
  const dice = Math.random();

  if (dice < 0.4) {
    // 40%: cheap read
    const res = gql(CURRENT_USER, {}, user.token, "CurrentUser");
    res.request && noGraphQLErrors(res, "CurrentUser");
  } else if (dice < 0.7) {
    // 30%: paginated list, walking the cursor occasionally
    const first = gql(USERS_CONNECTION, { first: 20 }, user.token, "UsersConnection");
    if (noGraphQLErrors(first, "UsersConnection")) {
      const page = first.json().data.users.pageInfo;
      if (page.hasNextPage && Math.random() < 0.5) {
        noGraphQLErrors(
          gql(USERS_CONNECTION, { first: 20, after: page.endCursor }, user.token, "UsersConnection"),
          "UsersConnection page 2",
        );
      }
    }
  } else if (dice < 0.9) {
    // 20%: nested read exercising the DataLoader path
    const me = gql(CURRENT_USER, {}, user.token, "CurrentUser").json();
    if (me.data && me.data.currentUser) {
      noGraphQLErrors(
        gql(USER_DETAILS, { id: me.data.currentUser.id }, user.token, "UserDetails"),
        "UserDetails",
      );
    }
  } else {
    // 10%: write with optimistic locking (version conflicts are expected
    // occasionally and count as GraphQL-level errors in the payload only).
    noGraphQLErrors(
      gql(UPDATE_USER, { input: { fullName: `Load Tester ${__VU}-${__ITER}` } },
        user.token, "UpdateCurrentUser"),
      "UpdateCurrentUser",
    );
  }
  sleep(Math.random() * 2 + 0.5);
}
