# ymdl phone access: plan

Status: agreed direction · Milestone: songs reach Musicolet by themselves · 2026-12-28

## Problem

Songs are downloaded on a computer and copied to the phone by hand, and there is no way to get a
new song while away from that computer.

## Solution

Open the ymdl page on the phone, search, tap add. The home box downloads the song, it syncs to the
phone's Music folder, and it shows up in Musicolet.

## Users

Jian only, on a Pixel 9 with Musicolet.

## Scope

**In:** adding from the phone, away from home; automatic download; automatic sync to the phone;
services that survive a reboot.

**Out:** streaming without downloading, one combined app, an Android app of our own (possible
later), Navidrome, public access, other users, iOS, syncing a YouTube account, backups.

## Requirements

| ID | Requirement | Status |
|----|-------------|--------|
| R0 | A song added from the phone appears in Musicolet with no cable or manual copy | Core goal |
| R1 | Works on mobile data, away from home | Must-have |
| R2 | Opus, never re-encoded (ADR 0001) | Must-have |
| R3 | Synced songs play with no signal | Must-have |
| R4 | In Musicolet within 2 minutes of tapping add | Must-have |
| R5 | Runs unattended after a reboot, and says why when it cannot | Must-have |

## Shape

| Part | Mechanism | ADR |
|------|-----------|-----|
| S1 | ymdl on the home box, on loopback, published to the tailnet by `tailscale serve` | 0006 |
| S2 | Background worker downloads pending rows | |
| S3 | Download and tag in staging, move complete files into `music/` | 0008 |
| S4 | Syncthing sends `music/` to `Music/ymdl` on the phone | 0009 |
| S5 | User-level systemd units, scheduled yt-dlp update | 0006 |

```
phone: ymdl page ─tailnet─► ymdl ─► worker ─► staging ─► music/ ─Syncthing─► phone Music/ymdl ─► Musicolet
```

## Affordances

| Affordance | Where | Wires to |
|------------|-------|----------|
| Search, add, paste links, see status and failures | Web page, phone width | existing `/api` |
| Background worker | ymdl service | `Library.sync` |
| Sync folder | Syncthing on box, Syncthing-Fork on phone | `music/` |

## Implementation decisions

- One worker, sequential, the same path as `ymdl sync`. The worker and the CLI must not download
  the same row at once.
- The API still only translates (ADR 0004); the worker's decisions live with `Library`.
- No schema change expected.
- An own Android app later would use the same `/api`. Nothing is built for it now.

## Testing approach

Fakes keep the worker and staging in the fast layer. Phone behaviour is checked by hand per slice.

## Assumed defaults

| ID | Assumed | Cost if wrong |
|----|---------|---------------|
| A16 | Android lets Syncthing-Fork sync in the background, including on mobile data | High: V1 |
| A17 | Musicolet picks up new files without a manual rescan | Medium: V1 |
| A18 | Removing a song on the box removes it from the phone; removing it on the phone keeps it on the box | Low |
| A12 | 2 minutes is acceptable | Low |

## Open risks

- **Android delays or stops background syncing.** V1 measures it. It may need battery
  optimisation turned off for the sync app.
- **Songs already copied by hand appear twice** once the synced folder arrives. Delete the old
  copies once, by hand.
- **YouTube changes break downloads.** V3 keeps yt-dlp current.
