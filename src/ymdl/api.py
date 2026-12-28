"""The HTTP layer.

Thin on purpose. Every endpoint translates a request into one :class:`~ymdl.library.Library`
call and translates the result back; no decision-making lives here. That keeps the API and
the CLI genuinely equivalent — they are two front doors onto the same logic, not two
implementations of it.

The testability seam is :func:`get_library`. Tests override that one dependency to get an
in-memory database and fake adapters, so the whole API is exercised in-process with no
network, no ffmpeg and no server to start.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path

import structlog
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from ymdl import __version__
from ymdl.adapters import MutagenTagger, YtDlpDownloader, YtMusicSearch
from ymdl.config import Settings
from ymdl.db import create_db_engine, session_scope
from ymdl.library import Library
from ymdl.models import Status, Track
from ymdl.schemas import (
    AddRequest,
    AddResponse,
    FailedAdd,
    HealthOut,
    SearchResult,
    StatsOut,
    TrackOut,
    TrackUpdate,
)
from ymdl.worker import SyncWorker

log = structlog.get_logger(__name__)

# The Vite dev server runs on its own port, so during frontend development the browser
# origin differs from the API's. In production the SvelteKit build is served by this same
# app from the same origin, and no cross-origin access is wanted at all.
DEV_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]


def get_library(request: Request) -> Iterator[Library]:
    """The dependency seam. Overridden wholesale in tests.

    A fresh session per request; the adapters are built once at startup and shared,
    because constructing the YouTube Music client is slow enough to notice if it happened
    on every keystroke in the search box.
    """
    state = request.app.state
    with session_scope(state.engine) as session:
        yield Library(
            session,
            downloader=state.downloader,
            search=state.search,
            tagger=state.tagger,
            music_dir=state.settings.music_dir,
        )


def _background_sync(app: FastAPI) -> None:
    state = app.state
    with session_scope(state.engine) as session:
        Library(
            session,
            downloader=state.downloader,
            tagger=state.tagger,
            music_dir=state.settings.music_dir,
        ).sync(include_failed=False)


def _wake_worker(request: Request) -> None:
    worker: SyncWorker | None = getattr(request.app.state, "worker", None)
    if worker is not None:
        worker.wake()


def create_app(
    settings: Settings | None = None, *, dev: bool = False, background: bool = False
) -> FastAPI:
    resolved = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = resolved
        app.state.engine = create_db_engine(resolved.db_path)
        app.state.downloader = YtDlpDownloader(cookies_from_browser=resolved.cookies_from_browser)
        app.state.search = YtMusicSearch()
        app.state.tagger = MutagenTagger()
        log.info(
            "api_started",
            music_dir=str(resolved.music_dir),
            db=str(resolved.db_path),
        )
        app.state.worker = None
        if background:
            app.state.worker = SyncWorker(lambda: _background_sync(app))
            app.state.worker.start()
        yield
        if app.state.worker is not None:
            app.state.worker.stop()
        app.state.engine.dispose()

    app = FastAPI(
        title="ymdl",
        version=__version__,
        summary="Local music library built from YouTube.",
        lifespan=lifespan,
    )

    if dev:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=DEV_ORIGINS,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    _register_routes(app)
    # Mounted last, at the root, so it can never shadow an API route.
    _mount_frontend(app)
    return app


def frontend_dir() -> Path:
    """Where `npm run build` puts the SvelteKit output."""
    return Path(__file__).resolve().parent.parent.parent / "web" / "build"


def _mount_frontend(app: FastAPI) -> None:
    """Serve the built table, if it has been built.

    Absence is a normal state, not an error: a checkout that has only run `uv sync` has
    no `web/build` yet, and the API is perfectly usable without it. So the root route
    says what to run rather than returning a 404 that looks like a bug.
    """
    build = frontend_dir()
    index = build / "index.html"

    if not index.exists():

        @app.get("/", include_in_schema=False)
        def frontend_missing() -> HTMLResponse:
            return HTMLResponse(
                "<h1>ymdl</h1><p>The table has not been built yet. "
                "Run <code>make up</code>, which builds it and starts the server.</p>"
                '<p>The API is running: <a href="/docs">/docs</a></p>',
                status_code=503,
            )

        return

    # html=True serves index.html for a bare directory request, and SvelteKit's static
    # adapter writes an index.html fallback so client-side routing resolves too.
    app.mount("/", StaticFiles(directory=build, html=True), name="frontend")


def _register_routes(app: FastAPI) -> None:
    @app.get("/healthz", response_model=HealthOut, tags=["meta"])
    def healthz(library: Library = Depends(get_library)) -> HealthOut:
        """Liveness plus enough context to tell which library is being served.

        The path that actually matters for this program's failure modes is
        ``ymdl doctor`` — ffmpeg, codecs, disk. This answers the narrower question of
        whether the process is up and can read its database.
        """
        return HealthOut(
            status="ok",
            version=__version__,
            music_dir=str(library.music_dir),
            tracks=len(library.all_tracks()),
        )

    @app.get("/api/stats", response_model=StatsOut, tags=["tracks"])
    def get_stats(library: Library = Depends(get_library)) -> StatsOut:
        return StatsOut.from_stats(library.stats())

    @app.get("/api/tracks", response_model=list[TrackOut], tags=["tracks"])
    def list_tracks(
        library: Library = Depends(get_library),
        track_status: Status | None = Query(default=None, alias="status"),
        pending: bool = Query(default=False, description="Exactly what a sync would fetch."),
    ) -> list[TrackOut]:
        """Return the library.

        No pagination, no server-side sorting, no text search. A personal library is
        hundreds of rows, which the browser sorts and filters instantly; adding a
        server-side query language here would be work spent on a problem this project
        does not have. See ADR 0004.
        """
        if pending:
            tracks: list[Track] = library.pending()
        elif track_status is not None:
            tracks = list(library.by_status(track_status))
        else:
            tracks = list(library.all_tracks())
        return [_out(library, track) for track in tracks]

    @app.post(
        "/api/tracks",
        response_model=AddResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["tracks"],
    )
    def add_tracks(
        payload: AddRequest, request: Request, library: Library = Depends(get_library)
    ) -> AddResponse:
        """Add songs from URLs, playlist URLs or pasted text.

        Partial success is the normal outcome — one dead video in a paste of forty should
        not lose the other thirty-nine — so this reports three lists rather than failing
        the request.
        """
        urls = payload.all_urls()
        if not urls:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "no URLs supplied")

        report = library.add_urls(urls)
        _wake_worker(request)
        return AddResponse(
            added=[_out(library, track) for track in report.added],
            duplicates=report.duplicates,
            failed=[FailedAdd(url=url, error=error) for url, error in report.failed],
        )

    @app.post(
        "/api/tracks/from-search",
        response_model=TrackOut,
        status_code=status.HTTP_201_CREATED,
        tags=["tracks"],
    )
    def add_from_search(
        result: SearchResult, request: Request, library: Library = Depends(get_library)
    ) -> TrackOut:
        """Add a search result directly.

        Skips probing entirely: YouTube Music already returned properly separated artist,
        title and album, and re-deriving them from the video title would be strictly
        worse metadata. See ADR 0002.
        """
        library.add_meta([result.to_meta()])
        _wake_worker(request)
        track = library.get(result.video_id)
        if track is None:  # pragma: no cover - add_meta either inserts or the row exists
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "row vanished after add")
        return _out(library, track)

    @app.get("/api/search", response_model=list[SearchResult], tags=["search"])
    def search(
        q: str = Query(min_length=1, description="Free text, e.g. 'artist song name'."),
        limit: int = Query(default=5, ge=1, le=25),
        library: Library = Depends(get_library),
    ) -> list[SearchResult]:
        try:
            results = library.search(q, limit=limit)
        except RuntimeError as exc:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
        return [SearchResult.from_meta(meta) for meta in results]

    @app.patch("/api/tracks/{video_id}", response_model=TrackOut, tags=["tracks"])
    def update_track(
        video_id: str, payload: TrackUpdate, library: Library = Depends(get_library)
    ) -> TrackOut:
        if payload.is_empty():
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "no fields to update")
        try:
            track = library.retag(
                video_id, title=payload.title, artist=payload.artist, album=payload.album
            )
        except KeyError:
            raise _not_found(video_id) from None
        return _out(library, track)

    @app.post("/api/tracks/{video_id}/reset", response_model=TrackOut, tags=["tracks"])
    def reset_track(
        video_id: str, request: Request, library: Library = Depends(get_library)
    ) -> TrackOut:
        """Queue a song for re-download, clearing its failure history."""
        try:
            track = library.reset(video_id)
        except KeyError:
            raise _not_found(video_id) from None
        _wake_worker(request)
        return _out(library, track)

    @app.get("/api/tracks/{video_id}/file", response_class=FileResponse, tags=["tracks"])
    def download_file(video_id: str, library: Library = Depends(get_library)) -> FileResponse:
        """Hand the audio file to the browser, to save on whatever device it is on."""
        try:
            path = library.file_for(video_id)
        except KeyError:
            raise _not_found(video_id) from None
        # A generic type, so no browser renames the file after guessing at its contents.
        return FileResponse(path, media_type="application/octet-stream", filename=path.name)

    @app.delete("/api/tracks/{video_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["tracks"])
    def delete_track(
        video_id: str,
        delete_file: bool = Query(
            default=False,
            description="Also remove the audio file. Off by default: rows are cheap to "
            "recreate, downloads are not.",
        ),
        library: Library = Depends(get_library),
    ) -> Response:
        try:
            library.delete(video_id, delete_file=delete_file)
        except KeyError:
            raise _not_found(video_id) from None
        return Response(status_code=status.HTTP_204_NO_CONTENT)


def _out(library: Library, track: Track) -> TrackOut:
    return TrackOut.from_track(track, file_present=not library.file_missing(track))


def _not_found(video_id: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"no such track: {video_id}")


def serve(
    *,
    host: str = "127.0.0.1",
    port: int = 8080,
    dev: bool = False,
    reload: bool = False,
) -> None:
    """Run the API.

    Binds to loopback by default. This program has no authentication whatsoever — it is a
    local tool — so binding it to ``0.0.0.0`` would hand anyone on the network the ability
    to read and delete your library. Overriding the host is possible and deliberately not
    the default.
    """
    import uvicorn

    if reload:
        # The reloader needs an import string rather than an object, so settings travel
        # through the environment to the child process.
        os.environ.setdefault("YMDL_DEV", "1" if dev else "0")
        uvicorn.run("ymdl.api:app_factory", host=host, port=port, reload=True, factory=True)
        return

    uvicorn.run(create_app(dev=dev, background=True), host=host, port=port)


def app_factory() -> FastAPI:
    """Entry point for uvicorn's reloader, which cannot be handed a live object."""
    return create_app(dev=os.environ.get("YMDL_DEV") == "1", background=True)
