# ADR 0002 — Search YouTube Music via ytmusicapi, not yt-dlp

Date: 2026-08-05
Status: accepted

## Context

Adding songs by hand means finding them first. The obvious option is yt-dlp's built-in
search (`ytsearch5:artist song`), which needs no extra dependency since yt-dlp is already
here.

The problem is what comes back. A plain YouTube search returns video titles — one
promotional string per result, which then has to be guessed apart:

```
【MV】Song Name (Official Music Video) 4K
Some Artist - Song Name [Official Audio]
Song Name — Some Artist | Lyric Video
```

There is no reliable rule for splitting those into artist, title and album, because there
is no rule the uploaders followed. `src/ymdl/metadata.py` guesses as well as heuristics
can, which is well short of correct.

A YouTube Music search returns the catalogue's own structured fields instead:

```python
{
    "videoId": "...",
    "title": "Song Name",
    "artists": [{"name": "Some Artist"}],
    "album": {"name": "Album Name"},
    "duration_seconds": 213,
}
```

Correct tags are the point of the whole exercise — they are what the phone's music app
reads to build its library. Taking them from the service that already holds them correctly
removes most of the manual correction.

## Decision

Use `ytmusicapi` for search, and keep yt-dlp for probing and downloading.

`ytmusicapi` needs no authentication for search. The `videoId` it returns is handed
straight to yt-dlp for the download, so the two libraries meet at one field.

The heuristics in `metadata.py` stay, because they are still needed for the URL-paste and
playlist paths where all we have is a video title.

## Consequences

- One extra dependency, no credentials, no config.
- Search results carry proper artist and album fields, so rows added this way usually need
  no editing at all.
- Search is limited to YouTube Music's catalogue. Something that exists only as a plain
  YouTube upload — a live recording, a rip, an unofficial mix — will not appear in search
  results. Those get added by pasting the URL, which is why that path remains first-class.
- `ytmusicapi` is an unofficial client for a private API and can break. It is isolated
  behind the `MusicSearch` Protocol, and its adapter returns an empty list rather than
  raising, so a broken search degrades to "no results" instead of taking down `ymdl add`.

## Rejected

- **yt-dlp `ytsearch5:`.** No extra dependency, but returns exactly the unstructured
  titles this decision exists to avoid.
- **Authenticated ytmusicapi** for library and playlist access. More capable, but it needs
  browser headers pasted into a config file — a credential to manage, for a feature nobody
  asked for.
