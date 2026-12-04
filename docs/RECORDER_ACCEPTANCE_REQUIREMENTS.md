# Recorder acceptance requirements

Applies to every change to the browser recorder and the URLs it fetches:
`mission_recorder_component/`, `mission_recorder.py` (backing and monitor URLs), `multitrack_live_recorder`,
`composition_shared_recorder`, media URL registration, and Streamlit upgrades. Missions, Multitrack (backing and
every overdub monitor) and the Composition recorder all share this component.

## 1. Cloud-like URL prefix (permanent, since 2026-12-03)

Streamlit Community Cloud serves the app under `/~/+/`; a local server serves it at `/`. Streamlit registers media
as root-relative `/media/<id>.wav` and adds the base path only for its own elements. A custom component that
resolves that path against the site root works locally and fails on Cloud, where the escaped URL returns Cloud's
HTML page: "the generated backing track could not be loaded — its audio could not be played by this browser".
Fixed in `087a7218`; this requirement keeps it fixed.

Before a Dev push, all of the following pass:

1. `tests/test_mt_recorder_cloud_base_path_20261203.py` (Chromium, simulated Cloud wrapper).
2. The real app under a prefix, at 1280 px and 390 px:

       streamlit run streamlit_music_practice_app.py --server.baseUrlPath cloudbase

   Multitrack: prepare the backing, record Guitar with the backing, then overdub a second instrument with the
   backing and the Guitar layer. Every recorder fetch of the backing, the take and the overdub monitor goes to
   `/cloudbase/media/...` and returns 200 with an audio content type, never `text/html`.
3. The same flow served at `/` (control) still records.

## 2. Recording safety hold (unchanged)

The recorder never arms unless the backing and every monitored layer have been fetched and decoded. A fix for a
loading failure must never bypass or weaken this hold.

## 3. Real-device acceptance

Simulated runs do not replace a recording on the user's own device against Cloud Dev: prepare a backing, record
while hearing it, then overdub. Multitrack acceptance stays open until the user confirms both.
