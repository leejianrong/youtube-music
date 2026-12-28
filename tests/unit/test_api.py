"""The HTTP layer, exercised end to end with no infrastructure.

``get_library`` is the only seam that needs replacing: overriding that one dependency
swaps in an in-memory database and fake adapters, and the entire API then runs in-process
through ``TestClient``. No server is started, no port is bound, no network is touched, so
these belong in the fast layer alongside the rest.

Nothing here monkeypatches internals. If a test ever needs to, the seam is in the wrong
place.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.conftest import meta
from tests.fakes import FakeDownloader, FakeSearch, FakeTagger
from ymdl.api import create_app, get_library
from ymdl.library import Library
from ymdl.models import Status

ID_A = "aaaaaaaaaaa"
ID_B = "bbbbbbbbbbb"
URL_A = f"https://www.youtube.com/watch?v={ID_A}"


@pytest.fixture
def client(library: Library) -> Iterator[TestClient]:
    """A client wired to the shared in-memory ``library`` fixture.

    The same Library object serves every request, which is what lets a test set up state
    directly and then assert on it through HTTP.
    """
    app = create_app()

    def override() -> Iterator[Library]:
        yield library

    app.dependency_overrides[get_library] = override

    # Deliberately not `with TestClient(app)`. The context-manager form runs the app's
    # lifespan, which opens the real on-disk database and builds the yt-dlp and
    # ytmusicapi clients — none of which this test needs, and the first of which wrote
    # `data/library.db` into the working tree when it was used here. Without the context
    # manager no lifespan runs, and the override supplies everything the handlers touch.
    yield TestClient(app)


# ------------------------------------------------------------------------------ meta


def test_healthz_reports_the_library_it_is_serving(client: TestClient, library: Library) -> None:
    library.add_meta([meta(ID_A)])

    body = client.get("/healthz").json()

    assert body["status"] == "ok"
    assert body["tracks"] == 1
    assert body["music_dir"] == str(library.music_dir)


def test_stats_aggregate(client: TestClient, library: Library) -> None:
    library.add_meta([meta(ID_A), meta(ID_B)])
    library.sync(limit=1)

    body = client.get("/api/stats").json()

    assert body["total"] == 2
    assert body["done"] == 1
    assert body["pending"] == 1
    assert body["bytes_on_disk"] > 0


# ---------------------------------------------------------------------------- listing


def test_listing_an_empty_library_returns_an_empty_list(client: TestClient) -> None:
    response = client.get("/api/tracks")
    assert response.status_code == 200
    assert response.json() == []


def test_listing_returns_the_fields_the_table_needs(client: TestClient, library: Library) -> None:
    library.add_meta([meta(ID_A, title="Song", artist="Artist", album="Album")])
    library.sync()

    row = client.get("/api/tracks").json()[0]

    assert row["video_id"] == ID_A
    assert (row["title"], row["artist"], row["album"]) == ("Song", "Artist", "Album")
    assert row["status"] == "done"
    assert row["codec"] == "opus"
    assert row["bitrate_kbps"] == 152
    assert row["file_present"] is True


def test_file_present_is_false_when_the_file_was_deleted(
    client: TestClient, library: Library, music_dir: Path
) -> None:
    """The column the table uses to show which 'done' rows a sync will quietly refetch.

    Without it a row reads as complete right up until the file silently reappears.
    """
    library.add_meta([meta(ID_A, artist="Artist", title="Song")])
    library.sync()
    (music_dir / "Artist - Song.opus").unlink()

    row = client.get("/api/tracks").json()[0]

    assert row["status"] == "done"
    assert row["file_present"] is False


def test_filtering_by_status(client: TestClient, library: Library) -> None:
    library.add_meta([meta(ID_A), meta(ID_B)])
    library.sync(limit=1)

    done = client.get("/api/tracks", params={"status": "done"}).json()
    pending = client.get("/api/tracks", params={"status": "pending"}).json()

    assert len(done) == 1
    assert len(pending) == 1


def test_pending_filter_matches_what_sync_would_fetch(
    client: TestClient, library: Library, music_dir: Path
) -> None:
    """Not the same as status=pending: a 'done' row whose file has gone is also pending."""
    library.add_meta([meta(ID_A, artist="Artist", title="Song")])
    library.sync()
    (music_dir / "Artist - Song.opus").unlink()

    rows = client.get("/api/tracks", params={"pending": True}).json()

    assert [r["video_id"] for r in rows] == [ID_A]
    assert client.get("/api/tracks", params={"status": "pending"}).json() == []


def test_an_unknown_status_is_rejected(client: TestClient) -> None:
    assert client.get("/api/tracks", params={"status": "nonsense"}).status_code == 422


# ----------------------------------------------------------------------------- adding


def test_adding_by_url(client: TestClient, downloader: FakeDownloader) -> None:
    downloader.probe_results[URL_A] = [meta(ID_A, title="Song", artist="Artist")]

    response = client.post("/api/tracks", json={"urls": [URL_A]})

    assert response.status_code == 201
    body = response.json()
    assert len(body["added"]) == 1
    assert body["added"][0]["title"] == "Song"
    assert body["duplicates"] == []
    assert body["failed"] == []


def test_adding_by_pasted_text(client: TestClient, downloader: FakeDownloader) -> None:
    """The paste box sends raw text; splitting and comment-stripping happen server-side
    so the rule lives in one place rather than in the browser too."""
    downloader.probe_results[URL_A] = [meta(ID_A)]

    response = client.post(
        "/api/tracks",
        json={"text": f"# my list\n{URL_A}\n\n   \n"},
    )

    assert response.status_code == 201
    assert len(response.json()["added"]) == 1


def test_adding_reports_partial_success(client: TestClient, downloader: FakeDownloader) -> None:
    """One dead video in a paste of many must not lose the rest."""
    good = f"https://www.youtube.com/watch?v={ID_B}"
    downloader.probe_results[good] = [meta(ID_B)]

    body = client.post(
        "/api/tracks", json={"urls": ["https://www.youtube.com/watch?v=zzzzzzzzzzz", good]}
    ).json()

    assert len(body["added"]) == 1
    assert len(body["failed"]) == 1
    assert body["failed"][0]["url"].endswith("zzzzzzzzzzz")


def test_adding_a_known_song_reports_it_as_duplicate(
    client: TestClient, downloader: FakeDownloader
) -> None:
    downloader.probe_results[URL_A] = [meta(ID_A)]
    client.post("/api/tracks", json={"urls": [URL_A]})

    body = client.post("/api/tracks", json={"urls": [URL_A]}).json()

    assert body["added"] == []
    assert body["duplicates"] == [ID_A]


def test_adding_nothing_is_rejected(client: TestClient) -> None:
    assert client.post("/api/tracks", json={"urls": []}).status_code == 422
    assert client.post("/api/tracks", json={"text": "  \n # only a comment"}).status_code == 422


def test_an_oversized_paste_is_rejected_rather_than_hanging(client: TestClient) -> None:
    """Probing thousands of URLs would tie the request up for many minutes with no
    progress visible. Better to fail immediately and let the user split it."""
    response = client.post("/api/tracks", json={"urls": [URL_A] * 501})
    assert response.status_code == 422


# ----------------------------------------------------------------------------- search


def test_search_returns_structured_results(client: TestClient, searcher: FakeSearch) -> None:
    searcher.results = [meta(ID_A, title="Song", artist="Artist", album="Album")]

    body = client.get("/api/search", params={"q": "artist song"}).json()

    assert body == [
        {
            "video_id": ID_A,
            "title": "Song",
            "artist": "Artist",
            "album": "Album",
            "duration_s": 210,
        }
    ]
    assert searcher.queries == ["artist song"]


def test_search_honours_the_limit(client: TestClient, searcher: FakeSearch) -> None:
    searcher.results = [meta(f"{i:011d}") for i in range(10)]

    body = client.get("/api/search", params={"q": "x", "limit": 3}).json()

    assert len(body) == 3


def test_an_empty_query_is_rejected(client: TestClient) -> None:
    assert client.get("/api/search", params={"q": ""}).status_code == 422


def test_an_absurd_limit_is_rejected(client: TestClient) -> None:
    assert client.get("/api/search", params={"q": "x", "limit": 1000}).status_code == 422


def test_adding_a_search_result_keeps_its_metadata_verbatim(
    client: TestClient, downloader: FakeDownloader
) -> None:
    """The whole point of ADR 0002: YouTube Music already separated artist from title,
    so the row must be created without re-deriving anything from a video title."""
    payload = {
        "video_id": ID_A,
        "title": "Song",
        "artist": "Artist",
        "album": "Album",
        "duration_s": 213,
    }

    response = client.post("/api/tracks/from-search", json=payload)

    assert response.status_code == 201
    row = response.json()
    assert (row["title"], row["artist"], row["album"]) == ("Song", "Artist", "Album")
    assert row["status"] == "pending"
    assert downloader.probe_calls == []  # no probing at all


# ------------------------------------------------------------------ update and delete


def test_retagging_updates_the_row_and_the_file(
    client: TestClient, library: Library, tagger: FakeTagger
) -> None:
    library.add_meta([meta(ID_A, title="Bad", artist="Wrong")])
    library.sync()
    tagger.writes.clear()

    row = client.patch(f"/api/tracks/{ID_A}", json={"title": "Good", "artist": "Right"}).json()

    assert (row["title"], row["artist"]) == ("Good", "Right")
    assert len(tagger.writes) == 1
    assert tagger.writes[0].title == "Good"


def test_retagging_leaves_omitted_fields_alone(client: TestClient, library: Library) -> None:
    library.add_meta([meta(ID_A, title="Keep", artist="Change", album="Keep Album")])

    row = client.patch(f"/api/tracks/{ID_A}", json={"artist": "Changed"}).json()

    assert row["title"] == "Keep"
    assert row["album"] == "Keep Album"
    assert row["artist"] == "Changed"


def test_an_empty_patch_is_rejected(client: TestClient, library: Library) -> None:
    library.add_meta([meta(ID_A)])
    assert client.patch(f"/api/tracks/{ID_A}", json={}).status_code == 422


def test_reset_requeues_a_failed_row(
    client: TestClient, library: Library, downloader: FakeDownloader
) -> None:
    downloader.fail_video_ids[ID_A] = -1
    library.add_meta([meta(ID_A)])
    library.sync()

    row = client.post(f"/api/tracks/{ID_A}/reset").json()

    assert row["status"] == Status.PENDING
    assert row["attempts"] == 0
    assert row["last_error"] is None


def test_delete_keeps_the_file_by_default(
    client: TestClient, library: Library, music_dir: Path
) -> None:
    library.add_meta([meta(ID_A, artist="Artist", title="Song")])
    library.sync()

    response = client.delete(f"/api/tracks/{ID_A}")

    assert response.status_code == 204
    assert library.get(ID_A) is None
    assert (music_dir / "Artist - Song.opus").exists()


def test_delete_removes_the_file_when_explicitly_asked(
    client: TestClient, library: Library, music_dir: Path
) -> None:
    library.add_meta([meta(ID_A, artist="Artist", title="Song")])
    library.sync()

    client.delete(f"/api/tracks/{ID_A}", params={"delete_file": True})

    assert not (music_dir / "Artist - Song.opus").exists()


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("patch", f"/api/tracks/{ID_B}"),
        ("post", f"/api/tracks/{ID_B}/reset"),
        ("delete", f"/api/tracks/{ID_B}"),
    ],
)
def test_unknown_ids_are_404_not_500(client: TestClient, method: str, path: str) -> None:
    kwargs = {"json": {"title": "x"}} if method == "patch" else {}
    response = getattr(client, method)(path, **kwargs)
    assert response.status_code == 404
    assert ID_B in response.json()["detail"]


# ------------------------------------------------------------------------- app config


def test_cors_is_off_by_default() -> None:
    """A local tool with no authentication should not invite other origins in.

    In production the frontend is served by this same app from the same origin, so CORS
    buys nothing and only widens what a malicious page can reach.
    """
    app = create_app()
    assert not any("CORSMiddleware" in str(m.cls) for m in app.user_middleware)


def test_cors_is_enabled_only_in_dev_mode() -> None:
    """Needed while the Vite dev server runs on its own port."""
    app = create_app(dev=True)
    assert any("CORSMiddleware" in str(m.cls) for m in app.user_middleware)


def test_building_the_app_touches_no_real_paths(tmp_path: Path) -> None:
    """Constructing the app must not open a database or contact anything.

    A regression guard: the API fixture once ran the app lifespan and created
    `data/library.db` in the working tree. Everything expensive belongs in the lifespan,
    and nothing may leak out of it at construction time.
    """
    from ymdl.config import Settings

    settings = Settings(music_dir=tmp_path / "music", db_path=tmp_path / "data" / "library.db")

    create_app(settings)

    assert not (tmp_path / "data").exists()
    assert not (tmp_path / "music").exists()


def test_api_routes_win_over_the_static_mount(client: TestClient, library: Library) -> None:
    """The frontend is mounted at "/", which would shadow every API path if it were
    registered first. Cheap to get wrong, invisible until the whole API 404s."""
    library.add_meta([meta(ID_A)])

    assert client.get("/api/tracks").status_code == 200
    assert client.get("/healthz").status_code == 200


def test_a_missing_frontend_build_explains_itself(monkeypatch: pytest.MonkeyPatch) -> None:
    """A checkout that has only run `uv sync` has no web/build, which is normal.

    Returning a bare 404 there reads as a bug; the root route should say what to run.
    """
    import ymdl.api

    monkeypatch.setattr(ymdl.api, "frontend_dir", lambda: Path("/nonexistent/web/build"))
    app = create_app()

    response = TestClient(app).get("/")

    assert response.status_code == 503
    assert "make up" in response.text


def test_the_suite_is_pointed_away_from_the_real_library() -> None:
    """Proves the autouse isolation fixture is actually in force.

    Without this, the guard could be silently removed and nothing would notice until a
    test wrote to the developer's own music directory again.
    """
    from ymdl.config import Settings

    settings = Settings.from_env()

    assert "ymdl-root" in str(settings.db_path)
    assert "ymdl-root" in str(settings.music_dir)


# --------------------------------------------------------------------------- saving


def test_downloading_the_file_keeps_its_name(client: TestClient, library: Library) -> None:
    library.add_meta([meta("aaaaaaaaaaa", title="Señor", artist="Artist")])
    library.sync()

    response = client.get("/api/tracks/aaaaaaaaaaa/file")

    assert response.status_code == 200
    assert response.content.startswith(b"OpusHead")
    assert response.headers["content-disposition"] == (
        "attachment; filename*=utf-8''Artist%20-%20Se%C3%B1or.opus"
    )


@pytest.mark.parametrize("video_id", ["aaaaaaaaaaa", "zzzzzzzzzzz"])
def test_there_is_no_file_to_save_before_download(
    client: TestClient, library: Library, video_id: str
) -> None:
    library.add_meta([meta("aaaaaaaaaaa")])

    assert client.get(f"/api/tracks/{video_id}/file").status_code == 404
