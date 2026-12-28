# ADR 0008 — Keep every fetched song, and only move complete files into the library

Date: 2026-12-28
Status: accepted

## Context

Playing an unowned song downloads it. The downloader currently writes straight into `music/`,
which Navidrome watches.

## Decision

Every fetched song is permanent: a normal `Track` row and file. Download and tag in a staging
directory on the same filesystem, outside `music/`, then move the finished file in.

Since ADR 0009 the watcher of `music/` is Syncthing rather than Navidrome; the rule is unchanged.

## Rejected

- **A temporary cache with a save button.** Needs cleanup rules; disk is not scarce (325 GB free).
- **Writing directly into `music/`.** Navidrome could index a partial or untagged file.

## Consequences

The library collects songs played once. Removing them is a manual delete.
