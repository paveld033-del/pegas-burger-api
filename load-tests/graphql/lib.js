// Shared helpers for k6 GraphQL scenarios.
// GraphQL returns HTTP 200 even when the operation failed — every check
// must inspect the `errors` array, never just the status code.
import http from "k6/http";
import { check } from "k6";

export const BASE_URL = __ENV.BASE_URL || "http://localhost:8000";
export const GRAPHQL_URL = `${BASE_URL}/graphql`;
export const HOST_HEADER = __ENV.HOST_HEADER || null;

export const CURRENT_USER = open("./operations/current-user.graphql");
export const USERS_CONNECTION = open("./operations/users-connection.graphql");
export const USER_DETAILS = open("./operations/user-details.graphql");
export const REGISTER_USER = open("./operations/register-user.graphql");
export const UPDATE_USER = open("./operations/update-user.graphql");
export const LOGIN = open("./operations/login.graphql");

export function gql(query, variables = {}, token = null, operationName = null) {
  const headers = { "Content-Type": "application/json" };
  if (HOST_HEADER) headers.Host = HOST_HEADER;
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const body = { query, variables };
  const params = { headers };
  if (operationName) {
    body.operationName = operationName;
    params.tags = { operation: operationName }; // per-operation thresholds
  }
  return http.post(GRAPHQL_URL, JSON.stringify(body), params);
}

// Persisted-operation variant: send only the sha256 hash (production mode).
export function gqlPersisted(sha256, variables = {}, token = null, operationName = null) {
  const headers = { "Content-Type": "application/json" };
  if (HOST_HEADER) headers.Host = HOST_HEADER;
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const body = {
    variables,
    operationName,
    extensions: { persistedQuery: { sha256Hash: sha256 } },
  };
  return http.post(GRAPHQL_URL, JSON.stringify(body), { headers });
}

export function noGraphQLErrors(res, label) {
  const body = res.json();
  return check(res, {
    [`${label}: HTTP 200`]: (r) => r.status === 200,
    [`${label}: no GraphQL errors`]: () => !body.errors,
    [`${label}: has data`]: () => body.data !== undefined && body.data !== null,
  });
}

// Each VU registers and logs in as its own user, so authorization paths are
// exercised realistically instead of hammering a single shared token.
export function setupUser(index) {
  const email = `loadtest-${Date.now()}-${index}@example.com`;
  const password = "load-test-password-1";
  const reg = gql(REGISTER_USER, {
    input: { email, password, fullName: `Load Tester ${index}` },
  });
  const regBody = reg.json();
  if (regBody.errors || regBody.data.registerUser.errors.length > 0) {
    throw new Error(`registration failed: ${JSON.stringify(regBody)}`);
  }
  const login = gql(LOGIN, { input: { email, password } });
  const loginBody = login.json();
  const payload = loginBody.data && loginBody.data.login;
  if (!payload || payload.errors.length > 0 || !payload.accessToken) {
    throw new Error(`login failed: ${JSON.stringify(loginBody)}`);
  }
  return { email, password, token: payload.accessToken, version: 1 };
}
