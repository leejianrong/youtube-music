# ymdl phone access: plan

Status: agreed direction · Milestone: tap add, wait, tap save · 2026-12-28

## Problem

Songs are downloaded on a computer and copied to the phone by hand, and there is no way to get a
new song while away from that computer.

## Solution

Open the ymdl page on the phone, search, tap add, wait a few seconds, tap Save. Musicolet plays
the saved file.

## Scope

**In:** adding and saving from the phone, away from home; automatic download; services that
survive a reboot.

**Out:** streaming, automatic sync, one combined app, an Android app of our own (possible later),
public access, other users, iOS, backups.

## Requirements

| ID | Requirement |
|----|-------------|
| R0 | A song added on the phone can be saved there and plays in Musicolet |
| R1 | Works on mobile data, away from home |
| R2 | Opus, never re-encoded (ADR 0001) |
| R3 | Saved songs play with no signal |
| R4 | Ready to save within 1 minute of tapping add |
| R5 | Runs unattended after a reboot, and says why when it cannot |

## Shape

| Part | Mechanism | ADR |
|------|-----------|-----|
| S1 | ymdl on the home box, on loopback, published to the tailnet by `tailscale serve` | 0006 |
| S2 | Background worker downloads pending rows; a file lock keeps it and `ymdl sync` apart | 0010 |
| S3 | Download and tag in staging, move complete files into `music/` | 0008 |
| S4 | `GET /api/tracks/{id}/file` behind a Save button | 0010 |
| S5 | User-level systemd units, scheduled yt-dlp update | 0006 |

## Open risks

- **Where the phone's browser puts the file**, and whether Musicolet sees it without setup. Checked
  on the phone in V2.
- **YouTube changes break downloads.** V3 keeps yt-dlp current.
