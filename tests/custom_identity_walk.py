"""Run song / editor switch scenarios through the real app and write one JSON per scenario.

    MUSIC_APP_DATA_DIR is set per scenario to a fresh temporary folder.
    python tests/custom_identity_walk.py --out DIR [--only NAME[,NAME]] [--shard i/n] [--trace]

A scenario is a list of steps ``verb:arg``. Verbs are the user's actions (see Driver). A step that could not be done or
measured ends the scenario as HARNESS, never as a pass.
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["MUSIC_APP_DATA_DIR"] = tempfile.mkdtemp(prefix="cid_")  # before the app is imported
# Sign-in off: the persistent local workspace is an explicit opt-in (suite_storage_config); without it every refresh is a new visitor.
os.environ.setdefault("MUSIC_LOCAL_SINGLE_USER", "1")
import custom_identity_harness as H  # noqa: E402


def activate(token: str) -> list[str]:
    return [f"songs:{token}"]


def scenarios() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    tour = ["nav:practice", "play", "nav:creative", "nav:picker", "nav:custom"]
    # 1. every ordered pair among A, B, C, D: X active, then Y through each entry point
    for x, y in itertools.permutations("ABCD", 2):
        out[f"songs_{x}_{y}"] = [f"songs:{x}", "play", f"songs:{y}", *tour]
        if y in "BC":
            out[f"load_{x}_{y}"] = [f"songs:{x}", "play", f"load:{y}", *tour]
            out[f"setactive_{x}_{y}"] = [f"songs:{x}", f"load:{y}", "setactive", *tour]
        if y == "D":
            out[f"compopen_{x}"] = [f"songs:{x}", "play", "compopen", *tour]
            out[f"compactive_{x}"] = [f"songs:{x}", "compactive", *tour]
    # 1b. two catalog songs with one title (title + artist is the identity)
    out["dup_AJ_AL"] = ["songs:AJ", "play", "songs:AL", *tour]
    out["dup_AL_C_AJ"] = ["songs:AL", "load:C", "nav:practice", "play", "songs:AJ", "nav:practice", "play"]
    out["dup_AJ_setactive_AL"] = ["songs:AJ", "load:B", "setactive", "songs:AL", "nav:practice", "play", "refresh", "nav:practice"]
    # 2. the owner's shapes
    for x, y in itertools.permutations(("BL", "TF", "TR"), 2):
        out[f"own_load_{x}_{y}"] = [f"songs:{x}", "play", f"load:{y}", "nav:practice", "play", "nav:picker", "nav:custom"]
        out[f"own_songs_{x}_{y}"] = [f"songs:{x}", "nav:custom", f"songs:{y}", "nav:custom", "nav:backing", "play"]
        out[f"own_loadload_{x}_{y}"] = [f"load:{x}", f"load:{y}", "nav:picker", "nav:custom", "save", "refresh", "nav:custom"]
    # 2b. the first action after opening the app again (a restored session is still being put together)
    for x, y in (("BL", "TF"), ("TF", "BL"), ("B", "C")):
        for page in ("custom", "backing", "practice", "picker"):
            out[f"fresh_load_{page}_{x}_{y}"] = [f"songs:{x}", f"nav:{page}", "refresh", f"load:{y}", "nav:practice", "play", "nav:custom"]
        out[f"fresh_songs_backing_{x}_{y}"] = [f"songs:{x}", "nav:backing", "refresh", f"songs:{y}", "nav:custom", "nav:practice", "play"]
        out[f"fresh_load_pk_{x}_{y}"] = [f"songs:{x}", "pk:" + {"BL": "Gm", "TF": "D", "B": "F"}[x], "nav:backing", "refresh", f"load:{y}", "nav:custom", "save", "nav:practice"]
    # 2c. another song in the editor, then the browser is refreshed and Play pressed (real-browser finding 2026-12-21)
    for x, y in (("B", "C"), ("BL", "TF"), ("C", "B"), ("TF", "TR"), ("TF", "BL"), ("TR", "TF")):
        out[f"load_refresh_{x}_{y}"] = [f"songs:{x}", "play", f"load:{y}", "nav:practice", "play", "refresh", "nav:backing", "play", "nav:custom"]
    # 3. variations on the pair that differs most
    out["pk_load"] = ["songs:BL", "pk:Gm", "load:TF", "nav:practice", "play", "nav:custom", "save", "refresh", "nav:custom"]
    out["pk_load_songs"] = ["songs:B", "pk:F", "load:C", "nav:picker", "nav:backing", "play", "nav:custom"]
    out["edit_unsaved"] = ["songs:B", "load:C", "bpm:60", "nav:practice", "play", "nav:custom"]
    out["edit_save"] = ["songs:B", "load:C", "bpm:60", "save", "nav:practice", "play", "refresh", "nav:practice", "nav:custom"]
    out["save_after_load"] = ["songs:B", "load:C", "save", "nav:backing", "play", "refresh", "nav:backing", "play"]
    out["refresh_on_custom"] = ["songs:B", "load:C", "refresh", "nav:picker", "nav:practice", "play", "nav:custom"]
    out["refresh_on_practice"] = ["songs:B", "load:C", "nav:practice", "refresh", "nav:backing", "play", "nav:custom"]
    out["catalog_refresh"] = ["songs:A", "load:C", "refresh", "nav:practice", "play", "nav:custom"]
    out["reselect_after_load"] = ["songs:B", "load:C", "songs:B", "nav:custom", "play"]
    out["select_loaded"] = ["songs:B", "load:C", "nav:picker", "songs:C", "nav:custom", "play"]
    out["rapid_load"] = ["songs:B", "load:C", "load:B", "load:C", "load:BL", "nav:practice", "play", "nav:custom"]
    out["rapid_songs"] = ["songs:B", "songs:C", "songs:BL", "songs:TF", "nav:custom", "play"]
    out["comp_then_custom"] = ["songs:D", "load:B", "nav:practice", "play", "songs:C", "nav:custom", "compopen", "play"]
    out["fresh_songs_custom"] = ["songs:B", "nav:custom", "refresh", "nav:custom"]
    # 4. what each feature receives: the same visit with and without another song loaded in the editor
    for tag, mid in (("control", []), ("loaded", ["load:C"])):
        out[f"feat_coach_{tag}"] = ["songs:B", *mid, "coach"]
        out[f"feat_jamgen_{tag}"] = ["songs:B", *mid, "jam:gen", "generate"]
        out[f"feat_stylejam_{tag}"] = ["songs:B", *mid, "jam:style", "generate"]
    # 5. the visit stamp: Set as Active, then straight to Creative (an _ACTIVATION_SKIP_PAGES page)
    for x in ("B", "A"):
        out[f"visit_custom_direct_{x}"] = [f"songs:{x}", "tempo:111", "load:C", "setactive", "coachhere", "play", "nav:practice"]
        out[f"visit_custom_nav_{x}"] = [f"songs:{x}", "tempo:111", "load:C", "setactive", "nav:creative", "play", "nav:practice"]
        out[f"visit_custom_via_{x}"] = [f"songs:{x}", "tempo:111", "load:C", "setactive", "nav:practice", "nav:custom", "coachhere", "play"]
        out[f"visit_comp_direct_{x}"] = [f"songs:{x}", "tempo:111", "compactive", "coachhere", "play", "nav:practice"]
        out[f"visit_comp_via_{x}"] = [f"songs:{x}", "tempo:111", "compactive", "nav:practice", "nav:composer", "coachhere", "play"]
        out[f"visit_reverse_{x}"] = [f"songs:{x}", "tempo:111", "nav:creative", "songs:C", "coachhere", "play"]
        out[f"visit_refresh_{x}"] = [f"songs:{x}", "tempo:111", "load:C", "setactive", "refresh", "nav:creative", "play"]
    for x, y in (("BL", "TF"), ("TR", "C"), ("C", "TR")):  # keys that are not the app's own defaults (a jam starts in Eb)
        out[f"visit_own_direct_{x}_{y}"] = [f"songs:{x}", "tempo:111", f"load:{y}", "setactive", "coachhere", "play", "nav:practice"]
        out[f"visit_own_songs_{x}_{y}"] = [f"songs:{x}", "tempo:111", f"songs:{y}", "coach", "play", "nav:practice"]
        out[f"visit_own_clean_{x}_{y}"] = [f"load:{y}", "setactive", "coachhere", "play", "nav:practice"]  # no earlier song: control
    # 6. "every applicable feature immediately recognizes that song": activation x first page. Song Bravo was visited
    # first, with its own tempo, so a stale value is visible.
    first = {"practice": ["nav:practice"], "backing": ["nav:backing", "play"], "creative": ["nav:creative"], "coach": ["coachhere"],
             "jamgen": ["jam:gen", "generate"], "stylejam": ["jam:style", "generate"], "multitrack": ["nav:multitrack"],
             "picker": ["nav:picker"], "custom": ["nav:custom"], "composer": ["nav:composer"], "kc": ["kc", "play"], "log": ["nav:log"]}
    src = {"songsC": ["songs:C"], "setactC": ["load:C", "setactive"], "songsD": ["songs:D"], "compactD": ["compactive"], "songsA": ["songs:A"]}
    for a, acts in src.items():
        for p, steps in first.items():
            if (a, p) in (("setactC", "custom"), ("compactD", "composer")) or (p == "picker" and a.startswith("songs")):
                continue  # the page the user is already on
            out[f"mx_{a}_{p}"] = ["songs:B", "tempo:111", *acts, *steps]
    # 7. Multitrack: a saved project keeps its own song; a new one takes the active song's; an open unsaved one: observe
    out["mt_saved"] = ["songs:B", "mttake", "mtsave", "songs:A", "nav:multitrack", "songs:C", "nav:practice", "nav:multitrack", "songs:D",
                       "nav:multitrack", "refresh", "nav:multitrack", "mtopen", "nav:practice", "nav:multitrack"]
    out["mt_open_unsaved"] = ["songs:B", "mttake", "songs:C", "nav:multitrack", "songs:A", "nav:multitrack", "refresh", "nav:multitrack"]
    out["mt_new_after_change"] = ["songs:B", "mttake", "mtsave", "songs:C", "nav:multitrack", "mtnew", "mttake", "mtsave"]
    out["mt_comp_key"] = ["songs:B", "mttake", "mtsave", "songs:D", "nav:multitrack", "nav:practice"]
    out["mt_comp_control"] = ["songs:B", "nav:multitrack", "songs:D", "nav:multitrack", "nav:practice"]
    out["mt_editor_load"] = ["songs:B", "mttake", "mtsave", "load:C", "nav:multitrack"]
    out["mx_restart_compactD"] = ["songs:B", "tempo:111", "compactive", "refresh", "nav:backing", "play"]
    return out


def run(steps: list[str], data_dir: str, trace: bool) -> tuple[list[dict], str]:
    d = H.Driver(data_dir, trace=trace)
    lib0 = d.library()
    if len(lib0) < 6:
        raise H.Harness(f"seed incomplete: {lib0}")
    verbs = {"songs": d.songs_pick, "load": d.load, "nav": d.nav, "pk": d.practice_key}
    plain = {"setactive": d.set_active, "compopen": d.comp_open, "compactive": d.comp_activate, "play": d.play, "save": d.save,
             "refresh": d.refresh, "coach": d.coach, "coachhere": d.coach_here, "generate": d.generate, "mttake": d.mt_take, "mtsave": d.mt_save, "mtnew": d.mt_new, "mtopen": d.mt_open, "kc": d.key_cycling}
    pk: dict[str, str] = {}
    edited_bpm = ""  # the tempo the musician typed in the editor, until Save
    chosen = ""  # the song whose tempo the musician changed in this visit
    for i, step in enumerate(steps):
        v, _, arg = step.partition(":")
        H.TRACE.clear()
        try:
            if v == "bpm":
                d.edit_bpm(int(arg))
            elif v == "tempo":
                d.tempo(int(arg))
                chosen = d.active
            elif v == "jam":
                d.creative_entry({"gen": "Jam Session Generator", "style": "Style Jam Mode"}[arg])
            elif v in plain:
                plain[v]()
            else:
                verbs[v](arg)
        except H.Harness as exc:
            return d.rows, f"HARNESS at {i} {step}: {exc}"
        if v in ("songs", "setactive", "compactive") and chosen and d.active != chosen:
            chosen = ""
        row = d.snap(step)
        if v == "bpm":
            edited_bpm = arg
        elif v == "save" and edited_bpm:
            # The musician saved a new tempo: that one field of that one song is meant to change, nothing else.
            sid = str(row["editor"]["id"])
            old, now = lib0.get(sid, "").split("|"), str(row["library"].get(sid) or "").split("|")
            if len(old) == len(now) > 4 and old[3] != now[3] == edited_bpm and old[1:3] + old[4:] == now[1:3] + now[4:]:
                lib0 = {**lib0, sid: row["library"][sid]}
            edited_bpm = ""
        if v == "pk":
            pk = {d.active: arg}
        elif v in ("songs", "setactive", "compactive") and d.active not in pk:
            pk = {}
        row["tempo_chosen"], row["pk_chosen"] = bool(chosen), pk.get(d.active, "")
        row["problems"] = H.problems(row, lib0)
        if trace:
            row["trace"] = [dict(t) for t in H.TRACE]
        if v in ("save", "bpm"):
            row["library_after"] = row["library"]
    return d.rows, ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default="")
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--trace", action="store_true")
    ap.add_argument("--cloud", action="store_true", help="keep the workspace in a local stand-in Supabase as well (one scenario per process)")
    ap.add_argument("--list", action="store_true", help="print the scenario names")
    args = ap.parse_args()
    if args.list:
        print("\n".join(scenarios()))
        return 0
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    allsc = scenarios()
    names = [n for n in args.only.split(",") if n] or list(allsc)
    names = [n for n in allsc if n.split("_")[0] + "_" in names or n in names]  # "mx_" = the whole group
    i, n = (int(x) for x in args.shard.split("/"))
    bad = 0
    if len(names[i::n]) > 1:
        # The app fixes its data folder when it is imported: one process per scenario, or they would share one workspace.
        import subprocess

        for name in names[i::n]:
            cmd = [sys.executable, __file__, "--out", str(out), "--only", name, *(["--trace"] if args.trace else []), *(["--cloud"] if args.cloud else [])]
            subprocess.run(cmd, check=False)
        return 0
    if args.cloud:
        if len(names) != 1:
            raise SystemExit("--cloud runs one scenario per process (the app keeps one client)")
        import subprocess
        import urllib.error
        import urllib.request

        db = (out / f"cloud_{names[0]}.json").resolve()
        db.write_text("{}", encoding="utf-8")
        port = 8800 + os.getpid() % 900
        srv = subprocess.Popen([sys.executable, "-X", "utf8", str(H.ROOT / "scripts" / "_fake_supabase.py"), str(port), str(db), str(db) + "l"])
        os.environ.update(SUITE_SUPABASE_URL=f"http://127.0.0.1:{port}", SUITE_SUPABASE_KEY="isolated-test-key-not-a-secret",
                          SUITE_USER_ID="00000000-0000-4000-8000-0000000000c1", MUSIC_EGRESS_STRICT="1", CID_CLOUD_DB=str(db))
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1)
                break
            except urllib.error.HTTPError:
                break
            except Exception:
                time.sleep(0.5)
        import atexit

        atexit.register(srv.terminate)
    for name in names[i::n]:
        t0 = time.time()
        data = os.environ["MUSIC_APP_DATA_DIR"]
        try:
            rows, err = run(allsc[name], data, args.trace)
        except Exception as exc:
            rows, err = [], f"HARNESS {type(exc).__name__}: {exc}\n{traceback.format_exc()[-1500:]}"
        (out / f"{name}.json").write_text(json.dumps({"name": name, "steps": allsc[name], "error": err, "rows": rows}, indent=1, default=str), encoding="utf-8")
        nprob = sum(len(r["problems"]) for r in rows if "problems" in r)
        bad += bool(nprob or err)
        print(f"== {name}: {'FAIL' if nprob or err else 'PASS'} problems={nprob} {time.time() - t0:.0f}s {err[:600]}", flush=True)
        for r in rows:
            for p in r.get("problems", []):
                print(f"     [{r['step']} @{r['page']}] {p[:260]}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
