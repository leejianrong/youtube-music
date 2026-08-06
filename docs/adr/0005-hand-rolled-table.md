# ADR 0005 — A hand-written table instead of a table library

Date: 2026-08-06
Status: accepted

## Context

The frontend's whole job is one table with sorting, filtering, text search and row
selection. The obvious choice is TanStack Table, which reached a stable `9.0.0` for
Svelte 5 and would supply all of that.

## Decision

Write the table by hand: `web/src/lib/table.ts` holds sorting, filtering and search as
pure functions over an array, and `+page.svelte` renders a plain `<table>` with Svelte 5
runes for state.

The deciding reason is testability, and it is the same reason the Python side has
Protocols and fakes. As pure functions, the interesting logic is tested in `table.test.ts`
with no component mounted, no DOM, no browser — 36 assertions that run in under a second
and belong in the pre-push gate. TanStack keeps its sorting and filtering state inside a
table instance bound to a component, so exercising the same behaviour would mean mounting
components with a DOM environment, which is slower, more fragile, and a heavier gate.

Supporting reasons:

- The whole feature set is about 120 lines. The library would be more code to configure
  than to replace.
- Several behaviours here are specific enough that a library would need overriding anyway
  (see below), and configuring around a default is usually worse than writing the rule.
- One fewer dependency in a project that is deliberately small.

## What the hand-written version encodes that a default would not

- **Status sorts by how much attention a row wants**, not alphabetically: failed,
  downloading, pending, done. Alphabetically "done" sorts before "failed", which buries
  failures in the middle of the list.
- **Search requires every term but not adjacency or order**, so "daft world" finds "Daft
  Punk — Around the World".
- **Missing numbers sort below real ones** rather than throwing or landing arbitrarily.
- **Ties break on video id**, so rows never shuffle between renders while being read.
- **Text columns start ascending, quantities and dates start descending**, because A–Z is
  the useful first reading of a name and largest-first is the useful first reading of a
  size.
- **`visibleTracks` does not mutate its input.** The page holds `tracks` in Svelte state;
  sorting in place would reorder it underneath the keyed `{#each}`.

## Consequences

- Frontend logic is covered by fast, hermetic tests that run in the same gate as the
  Python ones.
- No component-level tests exist. Rendering is verified by using the app, not by an
  assertion. That is a real gap; a Playwright smoke test is the thing that would close it,
  and it belongs in the slow layer if it gets written.
- Features a table library gives away — virtualisation, grouping, column resizing,
  pinning — would have to be built. None are wanted at a few hundred rows.

## Revisit if

The table grows past a few thousand rows and needs virtualisation, or grouping and
pivoting become real requirements. At that point the library is worth its weight and the
pure functions here map onto its sorting and filtering interfaces cleanly.
