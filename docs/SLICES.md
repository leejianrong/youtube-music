# ymdl phone access: slices

## V1: Only finished files reach music/ (done, PR #6)

## V2: Add and save from the phone

**Delivers:** R0 to R4. Done (PR #7); checked on the phone.

1. Background worker, Save button, phone layout.
2. Jian, once: `sudo tailscale set --operator=$USER` and enable HTTPS certificates; then
   `tailscale serve` in front of ymdl.

**Demo:** on mobile data, search, add, save; the song plays in Musicolet in flight mode.

## V3: It stays up (built)

**Delivers:** R5

1. Systemd user unit for ymdl (linger is already on). Run ymdl from a separate
   checkout with `music/` and `data/` outside it, so branch switches cannot break it.
2. Scheduled yt-dlp update that keeps the old version if tests fail.
3. `ymdl doctor` checks the serve config and disk. Update README and CLAUDE.md.

**Demo:** reboot the box, then run V2's demo without touching it.

### Test plan
#### End-to-end
- After a reboot, V2's demo works with no manual step.
#### Integration
- A failed update leaves the running version working.
#### Unit
- Doctor reports each missing dependency with a fix.

## V4: Save into your music folder

Built (ADR 0011). Demo, on the phone: choose the Music folder, see which songs are saved, save
one, play it in Musicolet. Not yet tried on the phone.

## Later

- A "save all new songs" button.
