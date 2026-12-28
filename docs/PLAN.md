# ymdl phone access: plan

Status: draft · Milestone: one app on the phone · 2026-12-28

## Problem

Songs are downloaded on a computer and copied to the phone by hand. Away from the computer there
is no way to get a new song, or to play one that was never copied.

## Solution

Open a music player on the phone and search. Songs already owned play at once. Songs not owned
appear in the same results; tap one, wait a few seconds, and it plays. Every song played is kept,
and the player can save it for offline listening.

## Users

Jian only, on a Pixel 9. One library, no accounts beyond the player's own login.

## Scope

**In:** one Android player app for search and playback; download on tap; offline saving in that
app; access away from home; services that survive a reboot; automatic download of pasted links.

**Out:** public internet access, other users, iOS, a custom Android app, playing before the
download finishes, recommendations, syncing a YouTube account, backups.

## Requirements

| ID | Requirement | Status |
|----|-------------|--------|
| R0 | Search and play any YouTube Music song from one phone app | Core goal |
| R1 | Works on mobile data, away from home | Must-have |
| R2 | Every played song is kept, as Opus, never re-encoded (ADR 0001) | Must-have |
| R3 | Saved songs play with no signal | Must-have |
| R4 | New song playing within 60 s of starting to search | Must-have |
| R5 | Runs unattended after a reboot, and says why when it cannot | Must-have |
| R6 | Pasted links and playlists download without running `make sync` | Nice-to-have |

## Shape

| Part | Mechanism | ADR |
|------|-----------|-----|
| S1 | Home box reached over the tailnet; `tailscale serve` in front of ymdl on loopback | 0006 |
| S2 | ymdl answers `/rest/*`: forwards to Navidrome, adds external results to search, serves external ids | 0007 |
| S3 | Fetch on demand: download and tag outside `music/`, move in complete, then serve | 0008 |
| S4 | Navidrome indexes `music/` and owns playlists, stars and the login | 0007 |
| S5 | User-level systemd units, scheduled yt-dlp update | 0006 |
| S6 | One background worker for pending rows | |

```
player ─HTTPS/tailnet─► ymdl /rest ─loopback─► Navidrome ─► music/
                           └─ unknown id ─► yt-dlp ─► staging ─► music/
```

## Affordances

| Affordance | Where | Wires to |
|------------|-------|----------|
| Search, tap, play, save offline | Player app | ymdl `/rest` |
| Edit tags, paste links, see failures | Web table | existing `/api` |
| Music server port | `ports.py` Protocol | Navidrome adapter, with a fake |
| External id `yt-<video_id>` | `library.py` | `Track` row |
| Background worker | ymdl service | `Library.sync` |

## Implementation decisions

- Proxy logic lives behind `Library` or a sibling module; routes only translate (ADR 0004).
- An external id keeps working after download, because players cache ids.
- Requests carrying external ids are authorised by checking the same credentials against
  Navidrome first. ymdl stores no password.
- Empty-query searches pass straight through, since players use them to sync the library.
- Search never fails because YouTube does: on error, return Navidrome's results alone.
- An on-demand fetch retries less and waits less than a batch sync.
- One fetch per video id at a time; a second request joins the first.
- No schema change expected.

## Testing approach

Fakes for the music server, downloader and search keep the proxy in the fast layer. Real
Navidrome and YouTube tests are opt-in. Behaviour on the phone is checked by hand per slice.

## Assumed defaults

| ID | Assumed | Cost if wrong |
|----|---------|---------------|
| A16 | Tempus or Navic shows server search results and waits for a slow stream | High: V1 decides |
| A17 | The player can save a proxied song offline | High: V2 |
| A12 | 60 s is an acceptable limit | Low |

## Open risks

- **The player gives up before the download finishes.** Android players often time out after a
  few seconds; I have not checked these two. V1 measures it. Fallback: stream while downloading.
- **The player does not show injected results.** V1. Fallback: the other app, then the web table.
- **Matching a fetched song to Navidrome's own id** (for stars and playlists) has no designed
  mechanism yet. V2.
- **A player preloads queued results** and downloads songs never played. V1 records it.
- **YouTube changes break downloads.** V3 keeps yt-dlp current; saved songs still play.
