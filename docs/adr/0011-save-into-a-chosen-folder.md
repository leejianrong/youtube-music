# ADR 0011 — Save into a chosen folder, and read it to know what is saved

Date: 2026-12-30
Status: accepted. Extends ADR 0010.

## Context

Jian wants to see which songs are already on the phone, choose where Save puts them, and see
what that folder holds.

## Decision

The page asks for one folder with the browser's File System Access API (Chrome, Android 132+).
Save writes into it. A song counts as saved when a file with its name is in that folder or a
subfolder. Browsers without the API keep the plain download.

## Rejected

- **Recording taps on Save.** Says nothing about files moved, deleted or saved earlier.
- **Our own Android app.** More capable, far more work; still a later option.

## Consequences

- The grant covers that folder only, not all files.
- The browser may ask to allow the folder again on a later visit.
- A file renamed on the phone no longer counts as saved.
