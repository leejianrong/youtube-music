"""The command line: `ymdl add`, `ymdl search`, `ymdl list`, `ymdl sync`, `ymdl doctor`."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.table import Table

from ymdl.config import Settings, configure_logging, open_library
from ymdl.doctor import Level, run_checks, worst_level
from ymdl.library import Library
from ymdl.models import Status, Track
from ymdl.ports import TrackMeta

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Build a local music library from YouTube, at the best quality YouTube offers.",
)
console = Console()

_LEVEL_STYLE = {Level.OK: "green", Level.WARN: "yellow", Level.FAIL: "red"}
_LEVEL_MARK = {Level.OK: "ok", Level.WARN: "warn", Level.FAIL: "FAIL"}
_STATUS_STYLE = {
    Status.DONE: "green",
    Status.PENDING: "cyan",
    Status.DOWNLOADING: "yellow",
    Status.FAILED: "red",
}


@app.callback()
def main(
    verbose: Annotated[bool, typer.Option("--verbose", "-v", help="Debug logging.")] = False,
) -> None:
    configure_logging(verbose=verbose)


@app.command()
def add(
    urls: Annotated[list[str] | None, typer.Argument(help="URLs, or bare video ids.")] = None,
    from_file: Annotated[
        Path | None,
        typer.Option("--file", "-f", help="Read one URL per line; # starts a comment."),
    ] = None,
) -> None:
    """Add songs by URL, playlist URL, or a text file of them."""
    collected = list(urls or [])
    if from_file is not None:
        if not from_file.exists():
            console.print(f"[red]no such file:[/red] {from_file}")
            raise typer.Exit(2)
        collected.extend(from_file.read_text(encoding="utf-8").splitlines())

    if not collected:
        console.print("[yellow]nothing to add[/yellow] — pass URLs or --file")
        raise typer.Exit(2)

    settings = Settings.from_env()
    with open_library(settings) as library:
        with console.status("resolving…"):
            report = library.add_urls(collected)

        for track in report.added:
            console.print(f"[green]+[/green] {track.artist} — {track.title}")
        for video_id in report.duplicates:
            console.print(f"[dim]= {video_id} already in library[/dim]")
        for url, error in report.failed:
            console.print(f"[red]![/red] {url}: {error}")

        console.print(f"\n{report.summary}")
        if report.added:
            console.print("[dim]run `make sync` to download[/dim]")


@app.command()
def search(
    query: Annotated[str, typer.Argument(help="Free text, e.g. 'artist song name'.")],
    limit: Annotated[int, typer.Option("--limit", "-n", help="How many results.")] = 5,
    first: Annotated[bool, typer.Option("--first", help="Add the top hit without asking.")] = False,
) -> None:
    """Search YouTube Music and add a result to the library."""
    settings = Settings.from_env()
    with open_library(settings) as library:
        with console.status(f"searching for {query!r}…"):
            results = library.search(query, limit=limit)

        if not results:
            console.print("[yellow]no results[/yellow]")
            raise typer.Exit(1)

        if first:
            _add_choice(library, results[0])
            return

        table = Table(box=None, pad_edge=False)
        table.add_column("#", style="dim", width=3)
        table.add_column("Artist", style="cyan")
        table.add_column("Title")
        table.add_column("Album", style="dim")
        table.add_column("Length", justify="right", style="dim")
        for index, meta in enumerate(results, start=1):
            table.add_row(
                str(index),
                meta.artist,
                meta.title,
                meta.album or "",
                _format_duration(meta.duration_s),
            )
        console.print(table)

        choice = typer.prompt(
            "\nadd which? (number, or blank to cancel)", default="", show_default=False
        )
        if not choice.strip():
            console.print("[dim]cancelled[/dim]")
            return
        try:
            index = int(choice)
            meta = results[index - 1]
        except (ValueError, IndexError):
            console.print(f"[red]not a listed choice:[/red] {choice}")
            raise typer.Exit(2) from None

        _add_choice(library, meta)


def _add_choice(library: Library, meta: TrackMeta) -> None:
    report = library.add_meta([meta])
    if report.added:
        console.print(f"[green]+[/green] {meta.artist} — {meta.title}")
    else:
        console.print(f"[dim]= already in library:[/dim] {meta.artist} — {meta.title}")


@app.command("list")
def list_tracks(
    status: Annotated[
        Status | None, typer.Option("--status", "-s", help="Show only this status.")
    ] = None,
    pending_only: Annotated[
        bool, typer.Option("--pending", help="Show exactly what `sync` would fetch.")
    ] = False,
) -> None:
    """Show the library."""
    settings = Settings.from_env()
    with open_library(settings) as library:
        if pending_only:
            tracks: list[Track] = library.pending()
        elif status is not None:
            tracks = list(library.by_status(status))
        else:
            tracks = list(library.all_tracks())

        if not tracks:
            console.print("[dim]nothing to show[/dim]")
            return

        table = Table(box=None, pad_edge=False)
        table.add_column("Status", width=11)
        table.add_column("Artist", style="cyan", max_width=28)
        table.add_column("Title", max_width=40)
        table.add_column("Length", justify="right", style="dim")
        table.add_column("Quality", style="dim")
        table.add_column("Note", style="red", max_width=40)

        for track in tracks:
            style = _STATUS_STYLE.get(Status(track.status), "white")
            quality = ""
            if track.codec:
                quality = track.codec
                if track.bitrate_kbps:
                    quality += f" {track.bitrate_kbps}k"
            table.add_row(
                f"[{style}]{track.status}[/{style}]",
                track.artist,
                track.title,
                _format_duration(track.duration_s),
                quality,
                track.last_error or "",
            )
        console.print(table)

        done = sum(1 for t in tracks if t.status == Status.DONE)
        console.print(
            f"\n{len(tracks)} tracks, {done} downloaded, {len(library.pending())} pending"
        )


@app.command()
def sync(
    limit: Annotated[int | None, typer.Option("--limit", "-n", help="Stop after N songs.")] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="List what would be downloaded, download nothing.")
    ] = False,
    cookies_from_browser: Annotated[
        str | None,
        typer.Option(
            "--cookies-from-browser",
            help="Read cookies from a browser (firefox, chrome, …) if YouTube demands sign-in.",
        ),
    ] = None,
) -> None:
    """Download every song that is not already on disk."""
    settings = Settings.from_env()
    if cookies_from_browser:
        settings = Settings(
            music_dir=settings.music_dir,
            db_path=settings.db_path,
            cookies_from_browser=cookies_from_browser,
        )

    with open_library(settings) as library:
        queue = library.pending()
        if limit is not None:
            queue = queue[:limit]

        if not queue:
            console.print("[green]nothing to do[/green] — everything is downloaded")
            return

        if dry_run:
            for track in queue:
                console.print(f"[cyan]would download[/cyan] {track.artist} — {track.title}")
            console.print(f"\n{len(queue)} songs")
            return

        console.print(f"downloading {len(queue)} song(s) to {settings.music_dir}\n")

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("{task.completed}/{task.total}"),
            TimeElapsedColumn(),
            console=console,
        ) as progress:
            task_id = progress.add_task("starting…", total=len(queue))

            def on_progress(track: Track, event: str) -> None:
                label = f"{track.artist} — {track.title}"
                if event == "start":
                    progress.update(task_id, description=label[:60])
                elif event == "retry":
                    progress.update(task_id, description=f"retrying {label[:50]}")
                else:
                    progress.advance(task_id)

            report = library.sync(limit=limit, on_progress=on_progress)

        for track in report.downloaded:
            quality = track.codec or "?"
            if track.bitrate_kbps:
                quality += f" {track.bitrate_kbps}k"
            console.print(f"[green]✓[/green] {track.artist} — {track.title} [dim]({quality})[/dim]")
        for track in report.failed:
            console.print(f"[red]✗[/red] {track.artist} — {track.title}: {track.last_error}")

        console.print(f"\n{report.summary}")
        if report.failed:
            console.print("[dim]failed rows are retried on the next sync[/dim]")
            raise typer.Exit(1)


@app.command()
def retag(
    video_id: Annotated[str, typer.Argument(help="The video id of the row to correct.")],
    title: Annotated[str | None, typer.Option("--title")] = None,
    artist: Annotated[str | None, typer.Option("--artist")] = None,
    album: Annotated[str | None, typer.Option("--album")] = None,
) -> None:
    """Correct a song's tags, rewriting the file's tags too if it is downloaded."""
    if title is None and artist is None and album is None:
        console.print("[yellow]nothing to change[/yellow] — pass --title, --artist or --album")
        raise typer.Exit(2)

    settings = Settings.from_env()
    with open_library(settings) as library:
        try:
            track = library.retag(video_id, title=title, artist=artist, album=album)
        except KeyError:
            console.print(f"[red]not in library:[/red] {video_id}")
            raise typer.Exit(1) from None
        console.print(f"[green]✓[/green] {track.artist} — {track.title}")


@app.command()
def reset(
    video_id: Annotated[str, typer.Argument(help="The video id to queue for re-download.")],
) -> None:
    """Mark a song for re-download, clearing its failure history."""
    settings = Settings.from_env()
    with open_library(settings) as library:
        try:
            track = library.reset(video_id)
        except KeyError:
            console.print(f"[red]not in library:[/red] {video_id}")
            raise typer.Exit(1) from None
        console.print(f"[cyan]queued[/cyan] {track.artist} — {track.title}")


@app.command("serve")
def serve_command(
    port: Annotated[int, typer.Option("--port", "-p", help="Port to listen on.")] = 8080,
    host: Annotated[
        str,
        typer.Option("--host", help="Interface to bind. Loopback by default, on purpose."),
    ] = "127.0.0.1",
    dev: Annotated[
        bool, typer.Option("--dev", help="Allow the Vite dev server's origin (frontend work).")
    ] = False,
    reload: Annotated[bool, typer.Option("--reload", help="Restart on code changes.")] = False,
) -> None:
    """Run the web API.

    Binds to loopback. There is no authentication of any kind — this is a local tool — so
    exposing it on the network would let anyone there read and delete your library.
    `--host 0.0.0.0` exists but is deliberately not the default.
    """
    from ymdl.api import serve

    settings = Settings.from_env()
    console.print(f"[green]ymdl[/green] on http://{host}:{port}  [dim](docs at /docs)[/dim]")
    console.print(f"[dim]library {settings.db_path} · music {settings.music_dir}[/dim]\n")
    if host not in {"127.0.0.1", "localhost", "::1"}:
        console.print(
            f"[yellow]warning:[/yellow] bound to {host}, which has no authentication in "
            "front of it\n"
        )

    serve(host=host, port=port, dev=dev, reload=reload)


@app.command()
def doctor() -> None:
    """Check that this machine can actually download and tag audio."""
    settings = Settings.from_env()
    checks = run_checks(music_dir=settings.music_dir, db_path=settings.db_path)

    table = Table(box=None, pad_edge=False)
    table.add_column("", width=5)
    table.add_column("Check", style="bold")
    table.add_column("Detail")
    for check in checks:
        style = _LEVEL_STYLE[check.level]
        detail = check.detail
        if check.fix:
            detail += f"\n[dim]fix: {check.fix}[/dim]"
        table.add_row(f"[{style}]{_LEVEL_MARK[check.level]}[/{style}]", check.name, detail)
    console.print(table)

    worst = worst_level(checks)
    if worst is Level.FAIL:
        console.print("\n[red]not ready[/red] — fix the failures above")
        raise typer.Exit(1)
    if worst is Level.WARN:
        console.print("\n[yellow]usable, with warnings[/yellow]")
        return
    console.print("\n[green]all good[/green]")


def _format_duration(seconds: int | None) -> str:
    if not seconds:
        return ""
    minutes, secs = divmod(int(seconds), 60)
    if minutes >= 60:
        hours, minutes = divmod(minutes, 60)
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


if __name__ == "__main__":
    app()
