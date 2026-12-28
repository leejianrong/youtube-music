# ymdl phone access: slices

## V1: A song on the box reaches Musicolet by itself

**Delivers:** R1, R2, R3

1. Update yt-dlp and run the network tests.
2. Download and tag in staging, then move into `music/` (ADR 0008), so partial files never sync.
3. Install Syncthing user-level on the box. Jian installs Syncthing-Fork, shares `Music/ymdl`
   (receive only) and allows mobile data and background running.

**Demo:** run `make add` and `make sync` on the box with the phone on mobile data; the song
appears in Musicolet.
**Rests on:** A16, A17.

### Test plan
#### End-to-end
- The song appears in Musicolet without opening Syncthing-Fork, and plays in flight mode.
- The synced file is Opus and identical to the one on the box.
#### Integration
- A real download leaves only the finished file in `music/`.
#### Unit
- A failed download or tag write leaves nothing in `music/`.

## V2: Add from the phone

**Delivers:** R0, R4

1. Background worker over pending rows.
2. Make the page fit a phone and refresh status while downloading.
3. Jian, once: `sudo tailscale set --operator=$USER` and enable HTTPS certificates; then
   `tailscale serve` in front of ymdl.

**Demo:** on mobile data, search and tap add; the song turns up in Musicolet.

### Test plan
#### End-to-end
- A new song is in Musicolet within 2 minutes of tapping add, with no terminal command.
- A failed download shows its reason on the page and can be retried.
#### Unit
- The worker and `ymdl sync` never download the same row twice.
- A row left `downloading` by a restart is picked up again.

## V3: It stays up

**Delivers:** R5

1. Systemd user units for ymdl and Syncthing (linger is already on). Run ymdl from a separate
   checkout with `music/` and `data/` outside it, so branch switches cannot break it.
2. Scheduled yt-dlp update that keeps the old version if tests fail.
3. `ymdl doctor` checks Syncthing, the serve config and disk. Update README and CLAUDE.md.

**Demo:** reboot the box, then run V2's demo without touching it.

### Test plan
#### End-to-end
- After a reboot, V2's demo works with no manual step.
#### Integration
- A failed update leaves the running version working.
#### Unit
- Doctor reports each missing dependency with a fix.
