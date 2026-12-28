# ADR 0009 — Keep Musicolet and sync files to the phone

Date: 2026-12-28
Status: superseded by ADR 0010. Superseded ADR 0007.

## Context

Jian already plays music in Musicolet, which has no internet permission and so cannot be a client
of any server. ADR 0007 assumed a change of player.

## Decision

Songs are added from the ymdl web page. Syncthing sends `music/` from the home box (send only) to
`Music/ymdl` on the phone (receive only, Syncthing-Fork). Musicolet plays the files.

## Rejected

- **Subsonic proxy and a new player (ADR 0007).** One app, but more to build and a different player.
- **Our own Android app.** Wanted possibly later; too large for a first iteration.
- **Downloading each song from the web page on the phone.** A manual step per song.

## Consequences

- Two apps: the web page to add, Musicolet to play. No streaming.
- The whole library is on the phone, at about 4 MB a song.
- Sync timing depends on Android's background limits.
