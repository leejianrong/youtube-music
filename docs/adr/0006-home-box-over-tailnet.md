# ADR 0006 — Host on the home box, reach it over the tailnet

Date: 2026-12-28
Status: accepted

## Context

The phone needs to reach ymdl away from home. ADR 0004 assumed loopback only and no
authentication; ADR 0003 said to revisit the gates if something hosted appeared.

## Decision

Run on elitedeskg6. Services listen on loopback; `tailscale serve` publishes ymdl to the tailnet
over HTTPS. Nothing is exposed to the internet. Code still ships by PR; "deploy" is a restart of
a local service.

## Rejected

- **VPS.** Guides report YouTube challenging datacenter IPs, which would need cookies or a proxy.
- **Binding 0.0.0.0 or opening a router port.** ymdl has no authentication.

## Consequences

- The box must be on and online, and home upload speed limits streaming.
- Any device on the tailnet can reach the web table, including its delete actions.
- HTTPS certificates put the machine's tailnet name in public certificate logs.
