"""The Backing page player streams its take from a per-session static file, not from RAM.

``st.audio(<path>)`` made Streamlit's in-memory media storage read the whole WAV (87-137 MB
at loops 10) and keep it while the session's last run referenced it: one copy per session,
two during a swap. The page player now hands ``st.audio`` a ``/app/static/bk/<token>/<name>``
URL, which Streamlit passes to the browser untouched.

Guarantees tested here: random per-session folder token and random file names (no song,
signature or session id in a URL); a second session cannot reach the first one's files (no
listing, guesses 404); identical bytes with range requests (seek); the same take keeps its URL
across reruns; superseded files are deleted (at once beyond two, else after a short grace);
idle folders of sessions that are gone are collected; fallback to the old path when static
serving is off or the file is too large to be served statically.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

import pytest

import backing_static_audio as bsa

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def static_env(tmp_path: Path, monkeypatch):
    app_dir = tmp_path / "app"
    root = app_dir / "static" / "bk"
    root.mkdir(parents=True)
    (app_dir / "app.py").write_text("", encoding="utf-8")
    monkeypatch.setattr(bsa, "_root_override", root)
    monkeypatch.setattr(bsa, "static_serving_enabled", lambda: True)
    monkeypatch.setattr(bsa, "_ensure_sweeper", lambda: None)
    monkeypatch.setattr(bsa, "_TOKEN_OWNERS", {})
    monkeypatch.setattr(bsa, "_SID_CURRENT", {})
    monkeypatch.setattr(bsa, "_last_collect", 0.0)
    spill = tmp_path / "spill"
    spill.mkdir()
    return {"app_dir": app_dir, "root": root, "spill": spill}


def _take(spill: Path, name: str, payload: bytes) -> str:
    p = spill / name
    p.write_bytes(payload)
    return str(p)


def _url_path(root: Path, url: str) -> Path:
    assert url.startswith(bsa.BK_STATIC_URL_PREFIX)
    return root.joinpath(*url[len(bsa.BK_STATIC_URL_PREFIX):].split("/"))


def test_url_is_random_per_session_and_names_nothing(static_env) -> None:
    take = _take(static_env["spill"], "3f2a9c.wav", b"RIFF" + b"a" * 1000)
    s1: dict = {}
    s2: dict = {}
    u1 = bsa.backing_page_audio_url(s1, take)
    u2 = bsa.backing_page_audio_url(s2, take)
    m = re.fullmatch(r"/app/static/bk/([A-Za-z0-9_-]{32})/([A-Za-z0-9_-]{22})\.wav", u1)
    assert m, u1
    assert u2 != u1
    assert u1.split("/")[4] != u2.split("/")[4]          # one folder per session
    assert "3f2a9c" not in u1                            # nothing from the spill name / signature
    assert _url_path(static_env["root"], u1).read_bytes() == Path(take).read_bytes()
    assert _url_path(static_env["root"], u2).read_bytes() == Path(take).read_bytes()


def test_same_take_keeps_its_url_across_reruns(static_env) -> None:
    take = _take(static_env["spill"], "t.wav", b"RIFF" + b"b" * 500)
    s: dict = {}
    first = bsa.backing_page_audio_url(s, take)
    for _ in range(5):
        assert bsa.backing_page_audio_url(s, take) == first


def test_superseded_takes_are_deleted_and_the_folder_stays_bounded(static_env, monkeypatch) -> None:
    s: dict = {}
    urls = []
    clock = [1000.0]
    monkeypatch.setattr(bsa.time, "time", lambda: clock[0])
    for i in range(5):
        take = _take(static_env["spill"], f"t{i}.wav", b"RIFF" + bytes([65 + i]) * (300 + i))
        urls.append(bsa.backing_page_audio_url(s, take))
        clock[0] += 1
        folder = _url_path(static_env["root"], urls[-1]).parent
        assert len(list(folder.iterdir())) <= bsa.BK_STATIC_OWN_MAX_FILES
    # The current take and, for a short grace, the one it replaced.
    assert _url_path(static_env["root"], urls[-1]).is_file()
    assert _url_path(static_env["root"], urls[-2]).is_file()
    for url in urls[:-2]:
        assert not _url_path(static_env["root"], url).exists()
    clock[0] += bsa.BK_STATIC_SUPERSEDED_GRACE_SEC + 1
    assert bsa.backing_page_audio_url(s, str(static_env["spill"] / "t4.wav")) == urls[-1]
    assert not _url_path(static_env["root"], urls[-2]).exists()
    assert _url_path(static_env["root"], urls[-1]).is_file()


def test_release_removes_every_file_of_the_session(static_env) -> None:
    s: dict = {}
    url = bsa.backing_page_audio_url(s, _take(static_env["spill"], "t.wav", b"RIFF" + b"c" * 100))
    folder = _url_path(static_env["root"], url).parent
    bsa.release_session_files(s)
    assert not folder.exists()
    assert bsa.SESSION_CURRENT_KEY not in s


def test_idle_folders_of_gone_sessions_are_collected_live_ones_kept(static_env, monkeypatch) -> None:
    live: dict = {}
    gone: dict = {}
    monkeypatch.setattr(bsa, "_current_session_id", lambda: "sid-live")
    url_live = bsa.backing_page_audio_url(live, _take(static_env["spill"], "a.wav", b"RIFF" + b"l" * 100))
    monkeypatch.setattr(bsa, "_current_session_id", lambda: "sid-gone")
    url_gone = bsa.backing_page_audio_url(gone, _take(static_env["spill"], "b.wav", b"RIFF" + b"g" * 100))
    # A folder left by an earlier server process: no owner in this process.
    orphan = static_env["root"] / ("o" * 32)
    orphan.mkdir()
    (orphan / "x.wav").write_bytes(b"RIFF")
    monkeypatch.setattr(bsa, "_current_session_id", lambda: "")
    monkeypatch.setattr(bsa, "_session_active", lambda sid: sid == "sid-live")
    now = time.time()
    # Within the grace nothing goes.
    assert bsa.collect_inactive(now=now + 60) == []
    removed = bsa.collect_inactive(now=now + bsa.BK_STATIC_INACTIVE_GRACE_SEC + 5)
    assert set(removed) == {url_gone.split("/")[4], orphan.name}
    assert _url_path(static_env["root"], url_live).is_file()
    assert not _url_path(static_env["root"], url_gone).exists()


def test_over_budget_shortens_the_grace(static_env, monkeypatch) -> None:
    s: dict = {}
    monkeypatch.setattr(bsa, "_current_session_id", lambda: "sid-x")
    url = bsa.backing_page_audio_url(s, _take(static_env["spill"], "a.wav", b"RIFF" + b"p" * 4000))
    monkeypatch.setattr(bsa, "_current_session_id", lambda: "")
    monkeypatch.setattr(bsa, "_session_active", lambda sid: False)
    monkeypatch.setattr(bsa, "BK_STATIC_BUDGET_BYTES", 1000)
    now = time.time()
    assert bsa.collect_inactive(now=now + bsa.BK_STATIC_PRESSURE_GRACE_SEC - 30) == []
    assert bsa.collect_inactive(now=now + bsa.BK_STATIC_PRESSURE_GRACE_SEC + 5) == [url.split("/")[4]]


def test_falls_back_when_static_serving_is_off_or_file_too_large(static_env, monkeypatch) -> None:
    take = _take(static_env["spill"], "t.wav", b"RIFF" + b"d" * 100)
    monkeypatch.setattr(bsa, "static_serving_enabled", lambda: False)
    assert bsa.backing_page_audio_url({}, take) == ""
    monkeypatch.setattr(bsa, "static_serving_enabled", lambda: True)
    monkeypatch.setattr(bsa, "BK_STATIC_MAX_FILE_BYTES", 50)
    assert bsa.backing_page_audio_url({}, take) == ""
    assert bsa.backing_page_audio_url({}, str(static_env["spill"] / "missing.wav")) == ""
    assert bsa.backing_page_audio_url({}, "") == ""


def test_copy_when_hard_links_are_unavailable(static_env, monkeypatch) -> None:
    take = _take(static_env["spill"], "t.wav", b"RIFF" + b"e" * 777)

    def no_link(*_a, **_k):
        raise OSError("cross-device link")

    monkeypatch.setattr(bsa.os, "link", no_link)
    url = bsa.backing_page_audio_url({}, take)
    assert _url_path(static_env["root"], url).read_bytes() == Path(take).read_bytes()


def test_streamlit_passes_the_url_through_without_media_storage(static_env) -> None:
    """st.audio(<static url>) sets proto.url and never loads the file into media storage."""
    from streamlit.elements import media
    from streamlit.proto.Audio_pb2 import Audio as AudioProto

    url = bsa.backing_page_audio_url({}, _take(static_env["spill"], "t.wav", b"RIFF" + b"f" * 100))
    proto = AudioProto()
    calls: list = []
    orig = media._marshall_av_media
    media._marshall_av_media = lambda *a, **k: calls.append(a)
    try:
        media.marshall_audio(None, "coords", proto, url, "audio/wav")
    finally:
        media._marshall_av_media = orig
    assert proto.url == url
    assert calls == []


def test_served_by_streamlit_static_route_isolated_and_seekable(static_env) -> None:
    from starlette.applications import Starlette
    from starlette.testclient import TestClient
    from streamlit.web.server.starlette.starlette_routes import create_app_static_serving_routes

    payload = b"RIFF" + bytes(range(256)) * 40
    s1: dict = {}
    url = bsa.backing_page_audio_url(s1, _take(static_env["spill"], "t.wav", payload))
    app = Starlette(routes=create_app_static_serving_routes(str(static_env["app_dir"] / "app.py"), None))
    client = TestClient(app)
    r = client.get(url)
    assert r.status_code == 200 and r.content == payload
    r = client.get(url, headers={"Range": "bytes=100-199"})
    assert r.status_code == 206 and r.content == payload[100:200]
    token, name = url.split("/")[4], url.split("/")[5]
    # No listing, no guessing another name, no traversal.
    assert client.get(f"/app/static/bk/{token}/").status_code == 404
    assert client.get(f"/app/static/bk/{token}").status_code == 404
    assert client.get("/app/static/bk/").status_code == 404
    assert client.get(f"/app/static/bk/{token}/{'A' * 22}.wav").status_code == 404
    assert client.get(f"/app/static/bk/{'B' * 32}/{name}").status_code == 404
    assert client.get("/app/static/bk/%2e%2e/%2e%2e/app.py").status_code in (400, 404)


def test_page_player_hands_st_audio_the_static_url_with_path_fallback() -> None:
    src = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
    block = src.split('with st.container(key="backing_page_player_slot"):', 1)[1]
    block = block.split("if _mounted and _page_autoplay:", 1)[0]
    assert "_page_src = backing_page_audio_url(st.session_state, _wav_path) or _wav_path" in block
    assert "st.audio(\n                                _page_src," in block
    # Same-take detection for autoplay props still keys on the spill path.
    assert "page_player_autoplay(st.session_state, _wav_path)" in block


def test_static_bk_is_git_ignored() -> None:
    assert "static/bk/" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()


def test_download_wav_reads_the_take_on_press_not_every_run() -> None:
    """Passing the bytes kept a full copy of the take in media storage while the button showed."""
    src = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
    block = src.split('"⬇ Download WAV",', 1)[0].rsplit("if backing_ready:", 1)[1]
    assert "_dl_wav = _dl_partial(_DlPath(_dl_path).read_bytes)" in block
    assert '_dl_wav = load_backing_wav_bytes(st.session_state) or b""' in block  # no file on disk: as before


def test_deferred_download_callable_returns_identical_bytes(tmp_path: Path) -> None:
    from functools import partial

    from streamlit.elements.widgets import button as st_button
    from streamlit.proto.DownloadButton_pb2 import DownloadButton as DownloadButtonProto

    take = tmp_path / "t.wav"
    take.write_bytes(b"RIFF" + b"q" * 300)
    data = partial(Path(take).read_bytes)
    assert callable(data) and data() == take.read_bytes()
    proto = DownloadButtonProto()
    # Outside a running app Streamlit leaves the URL empty and does not read the callable.
    st_button.marshall_file("c", data, proto, "audio/wav", file_name="t.wav")
    assert proto.url == ""


def test_a_cleared_session_state_supersedes_its_old_folder(static_env, monkeypatch) -> None:
    monkeypatch.setattr(bsa, "_current_session_id", lambda: "sid-1")
    s: dict = {}
    old_url = bsa.backing_page_audio_url(s, _take(static_env["spill"], "a.wav", b"RIFF" + b"r" * 100))
    s.clear()  # e.g. a reset that drops the session's private keys
    new_url = bsa.backing_page_audio_url(s, _take(static_env["spill"], "a2.wav", b"RIFF" + b"s" * 100))
    assert old_url.split("/")[4] != new_url.split("/")[4]
    monkeypatch.setattr(bsa, "_current_session_id", lambda: "")
    monkeypatch.setattr(bsa, "_session_active", lambda sid: sid == "sid-1")
    now = time.time()
    assert bsa.collect_inactive(now=now + 10) == []
    assert bsa.collect_inactive(now=now + bsa.BK_STATIC_SUPERSEDED_GRACE_SEC + 5) == [old_url.split("/")[4]]
    assert _url_path(static_env["root"], new_url).is_file()
