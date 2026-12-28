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

## Later change (2026-12-28)

Jian plays music in Musicolet, which has no internet permission. F2 and F4 are reversed: keep
Musicolet and sync files to it (ADR 0009). F1 and F3 stand. An own Android app is DEFERRED.

Later the same milestone: Syncthing was rejected for asking all-files access. Songs are saved
with a button on the web page (ADR 0010), which replaces A13 (sync pairing) and A16 to A18.

## Assumed

| # | Question | Default |
|---|----------|---------|
| A1 | Who uses it? | Jian only. |
| A2 | What is out? | See PLAN.md scope. |
| A3 | Identity of a song? | Video id, one `Track` table. |
| A4 | Where do files live? | `music/` and `data/` on the box; the phone holds synced copies. |
| A5 | Playlists? | Paste a public or unlisted link; arrange them in Musicolet. |
| A7 | Two downloads at once? | One sequential worker. |
| A8 | Surfaces? | Existing web page and API, made phone-sized. CLI unchanged. |
| A9 | Box or YouTube unavailable? | Synced songs still play; failures show on the page. |
| A10 | Tags and files? | Never transcode (ADR 0001). |
| A11 | How does it start? | User-level systemd, apps on loopback behind `tailscale serve`. |
| A12 | How do we know it works? | New song in Musicolet within 2 minutes on mobile data. |
| A13 | What is trusted? | The tailnet and the paired Syncthing devices. |
| A14 | Schema change? | None expected. |
| A15 | yt-dlp staleness? | Scheduled update. |
| A16 | Background sync on Android? | Works, possibly with battery optimisation off. Unverified; V1. |
| A17 | Does Musicolet see new files? | Yes. Unverified; V1. |
| A18 | Deletions? | Box to phone only. |
