# ADR 0007 — One app: ymdl sits between the player and Navidrome

Date: 2026-12-28
Status: superseded by ADR 0009 (never built)

## Context

Jian wants to search and play in one app, without us writing an Android client.

## Decision

Navidrome serves the library. ymdl implements the Subsonic `/rest` path: it forwards requests to
Navidrome, adds YouTube Music results to searches, and handles ids it invented.

## Rejected

- **octo-fiesta.** Does this already, but per its docs saves AAC 128 kbps, bypasses ymdl's library
  and tags, and is tested on iOS only.
- **Two apps** (search in the web table, play in a player). Simpler, but not wanted.
- **Own Android app or web player.** Background playback and offline storage are solved already.
- **Implementing all of Subsonic in ymdl** instead of Navidrome. Far more surface.

## Consequences

- Only players that search the server work. Offline-first ones such as Symfonium do not.
- Subsonic clients differ; we support the one we pick.
- ymdl is now in the path of all playback, so its being down stops streaming.
