# Decision register: phone access milestone

Started 2026-12-28. Status values: DECIDED (Jian), ASSUMED (default, open to challenge),
DEFERRED (not this milestone).

## Forks

| ID | Question | Recommendation | Answer |
|----|----------|----------------|--------|
| F1 | Where does the service run? | The home box (elitedeskg6), reached over Tailscale | Yes, home box (2026-12-28) |
| F2 | What plays music on the phone? | Navidrome plus an existing Subsonic Android app | Yes (2026-12-28) |
| F3 | Is a "streamed" song kept? | Yes, every song played is saved to the library | Yes, keep everything (2026-12-28) |
| F4 | Is "search in ymdl, wait, play in the player app" acceptable? | Yes | Short wait is fine; one app, built into ymdl, no octo-fiesta trial (2026-12-28). ADR 0007 |

## Facts checked

- `tailscale status` on 2026-12-28 lists elitedeskg6 (Linux, this box) and pixel-9 (Android).
- Guides (vendor and blog posts, not yt-dlp's own docs) report that YouTube often challenges
  datacenter IPs with "Sign in to confirm you're not a bot"; cookies or a residential exit are
  the usual workarounds.
- subtracks (GPL-3.0) lists offline downloads in 3.0.0. Not tried on the phone; Opus playback
  through it is unverified.

- [octo-fiesta](https://github.com/V1ck3s/octo-fiesta) (GPL-3.0) is a Subsonic proxy that adds
  external search and download-on-play to Navidrome. Per its README and wiki: YouTube Music
  provider at AAC 128 kbps, tested on iOS only. Not run here.

## Assumed

| # | Category | Question | Default and reasoning |
|---|----------|----------|-----------------------|
| A1 | Actors | Who uses it? | Jian only. One library, no accounts. |
| A2 | Scope | What is out? | Public access, sharing, multiple users, iOS, recommendations, a custom native app. |
| A3 | Data | Identity of a song? | Unchanged: video id, one `Track` table. |
| A4 | Storage | Where do files live? | Existing `music/` and `data/library.db` on the server. The phone holds copies. |
| A5 | Data | Playlists? | Paste a public or unlisted playlist link. Managing playlists happens in the player. No account sync. |
| A6 | Offline | What is available with no signal? | Whatever the player is told to download; the whole library is practical (about 4 MB a song). |
| A7 | Concurrency | Two downloads at once? | One background worker, sequential, same code path as `ymdl sync`. |
| A8 | Interfaces | New surfaces? | Subsonic `/rest`, queue progress and a phone-sized table. CLI unchanged. |
| A9 | Failure | Server or YouTube unavailable? | Downloaded songs still play. Failed rows show the error and can be retried. |
| A10 | Dependencies | Tags and files? | Never transcode (ADR 0001). Navidrome reads `music/` and does not write to it. |
| A11 | Runtime | How does it start? | User-level systemd services, no sudo. `tailscale serve` in front, apps stay on loopback (keeps ADR 0004). |
| A12 | Success | How do we know it works? | On mobile data: search, add, and play a new song within 60 s; play a downloaded song in flight mode. |
| A13 | Security | What is trusted? | The tailnet. Nothing exposed to the internet. Player password kept out of the repo. |
| A14 | Migration | Schema change? | None expected. |
| A15 | Upkeep | yt-dlp staleness? | A scheduled update and `ymdl doctor` check; it is 177 days old today. |
| A16 | Client | Which player? | Tempus, then Navic. Unverified; V1 decides. |
| A17 | Offline | Can a proxied song be saved in the player? | Yes. Unverified; V2. |

## Coverage

Actors A1 · Scope A2 · Data A3, A5 · Storage A4 · Concurrency A7 · Interfaces A8 ·
Failure A9 · Dependencies A10, A16 · Runtime F1, A11 · Success A12 · Security A13 · Migration A14

## Deferred

- Instant playback before the download finishes.
- Backup of `music/` and the database.
