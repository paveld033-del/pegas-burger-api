# Subscriptions: not implemented, deliberately

No current feature needs server push; polling named queries covers the
product today. This document is the checklist for the ADR that must precede
any implementation.

## Questions the future ADR must answer

- Which concrete events need realtime, and why is polling insufficient
  (latency budget? volume?).
- Expected concurrent connections.
- Missed-events policy: resume, replay, or best-effort.
- Reconnect policy on the client.

## Requirements when (if) implemented

- Protocol: `graphql-transport-ws` (modern); the legacy protocol only if a
  required client demands it. For one-directional server→client streams,
  evaluate SSE first — dramatically simpler operations.
- Auth at connection init (token in the init payload, **never** in the URL);
  re-authorize on events if permissions may change; close the connection on
  token expiry or revocation per a documented policy.
- Multi-replica fan-out needs a shared broker: Redis Pub/Sub is acceptable
  for fire-and-forget; **durable** delivery needs Redis Streams / NATS
  JetStream. In-memory pub/sub is single-replica-only and forbidden in
  production.
- Resource hygiene: heartbeat ping/pong, idle timeout, max connection
  lifetime, max subscriptions per connection, max connections per user/IP,
  bounded event buffers with backpressure, graceful shutdown that drains
  connections.
- Database: a subscription may live for hours — never hold an AsyncSession or
  transaction across events; each event handler opens a short-lived read use
  case.

The transport seam already exists: `GraphQLRouter` accepts subscription
protocols and `app/graphql/schema.py` can take a Subscription type. Nothing
else was pre-built on purpose — empty realtime infrastructure would be pure
carrying cost.
