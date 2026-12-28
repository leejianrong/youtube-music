# ADR 0010 — Save songs to the phone from the web page

Date: 2026-12-29
Status: accepted. Supersedes ADR 0009.

## Context

ADR 0009 synced `music/` with Syncthing. Its Android app asks for access to all files on the
phone, which Jian does not want to grant. Tapping once per song is acceptable.

## Decision

The web page offers a Save button for each downloaded song. The browser saves the file to the
phone, and Musicolet reads that folder. A background worker downloads added songs.

## Rejected

- **Syncthing.** All-files access.
- **Taildrop.** Automatic, but where Android puts the files is unconfirmed; worth a later look.

## Consequences

- No app or permission is added to the phone.
- One tap per song; deleting and retagging on the box do not reach the phone.
