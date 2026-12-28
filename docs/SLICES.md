# ymdl phone access: slices

## V1: One app plays a song you don't own

**Delivers:** R0, R1 (partial: services started by hand)

0. Update yt-dlp and run the network tests.
1. Install the Navidrome binary user-level, pointed at `music/`.
2. Add `/rest/*` pass-through, then inject external songs into `search3`, then `stream` for `yt-` ids.
3. Jian, once: `sudo tailscale set --operator=$USER`, enable HTTPS certificates in the tailnet
   admin, install the player on the Pixel. Then `tailscale serve` in front of ymdl.
4. Try Tempus, then Navic. Record time to first sound, timeout behaviour and preloading in PLAN.md.

**Demo:** on mobile data, search a song not in the library, tap it, hear it.
**Rests on:** A16. If neither app works, stop and re-plan.

### Test plan
#### End-to-end
- On mobile data, an unowned song plays within 60 s of starting to search.
- An owned song still searches and plays.
#### Integration
- Pass-through returns Navidrome's response for ping and an empty-query search.
#### Unit
- External results are appended in both JSON and XML responses.
- A search backend error returns Navidrome's results alone.
- A request with bad credentials never triggers a download.

## V2: External songs behave like owned ones

**Delivers:** R2, R3

1. Staged download and move (ADR 0008); ask Navidrome to rescan.
2. `getSong`, `getCoverArt`, `download`, star and add-to-playlist for `yt-` ids. The last two
   need the matching Navidrome id after a rescan; settle how to find it first.
3. Hide external results already owned; join concurrent fetches; return a readable error.

**Demo:** play a new song, save it offline, enable flight mode, play it.
**Rests on:** A17. If wrong, offline needs the song re-added from the library view.

### Test plan
#### End-to-end
- The saved song plays in flight mode.
- Searching again shows it once, with cover art.
- The file is Opus and matches the source stream (ADR 0001).
#### Integration
- A rescan makes the fetched file appear in Navidrome.
#### Unit
- No file appears in `music/` until tagged and complete.
- Two requests for one id download once.
- An old `yt-` id still resolves after download.

## V3: It stays up

**Delivers:** R5, R1

1. Systemd user units for ymdl and Navidrome (linger is already on). Run them from a separate
   checkout with `music/` and `data/` outside it, so branch switches here cannot break the service.
2. Scheduled yt-dlp update that keeps the old version if tests fail.
3. `ymdl doctor` checks Navidrome, the serve config and disk. Update README and CLAUDE.md.

**Demo:** reboot the box, then play a new song from the phone without touching it.
**Rests on:** the box not auto-suspending (current GNOME setting on AC: never).

### Test plan
#### End-to-end
- After a reboot, V1's demo works with no manual step.
#### Integration
- A failed update leaves the running version working.
#### Unit
- Doctor reports each missing dependency with a fix.

## V4: Links download themselves

**Delivers:** R6

1. One background worker over pending rows, sharing the on-demand lock.
2. Show progress in the table and make it fit a phone screen.

**Demo:** paste a playlist link from the phone; songs appear in the player.

### Test plan
#### End-to-end
- A pasted playlist downloads with no terminal command.
#### Unit
- The worker and an on-demand fetch never download the same id twice.
- A row left `downloading` by a restart is picked up again.
