"""READ-ONLY check of backup files for Custom songs that may hold another song's content.

    python -I scripts/check_custom_song_identity.py BACKUP.json [MORE.json ...] [--names] [--json]

Input: any JSON export that holds the music workspace row and/or the ``custom_song`` saved items, in any nesting (a list of
rows, one row, a ``{"rows": [...]}`` wrapper; JSON stored as a string is opened too). Files are opened for reading only;
there is no network access and no import from the app. Titles are masked unless ``--names`` is given, so the output can be
shared.

Findings (a finding is a reason to LOOK, not proof of damage):
  HIGH    same-chords-transposed   one song's whole progression is another song's, moved by one interval
  HIGH    duplicate-id             one song id holds two different contents
  HIGH    stores-disagree          the workspace copy and the saved item of one id differ in title, key or chords
  HIGH    row-key-mismatch         a saved item's own key or title does not match the song inside it
  HIGH    active-mixed             the saved active song's id, title or key belong to different songs
  MEDIUM  key-vs-chords            the chords fit another key much better than the saved Original Key
  MEDIUM  long-shared-run          a long run of chords equals part of another song (common progressions do this too)
  LOW     editor-not-active        the saved Custom draft is another song than the saved active song
  LOW     practice-key             the saved Practice Key is in the other mode (major/minor) than the song

Exit code: 0 = nothing above LOW, 1 = something to look at, 2 = no Custom songs found (NOT a clean result).
"""

from __future__ import annotations

import argparse
import itertools
import json
import re
import sys

NOTE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
MAJOR, MINOR = (0, 2, 4, 5, 7, 9, 11), (0, 2, 3, 5, 7, 8, 10, 11)
CHORD = re.compile(r"^([A-G])([#b\u266f\u266d]?)([^/:]*)(?:/[^:]*)?(?::([0-9.]+))?$")


def pc(letter: str, acc: str) -> int:
    return (NOTE[letter] + {"#": 1, "\u266f": 1, "b": -1, "\u266d": -1}.get(acc, 0)) % 12


def parse_key(key) -> tuple[int, bool] | None:
    m = re.match(r"^\s*([A-G])([#b\u266f\u266d]?)\s*(.*)$", str(key or ""))
    if not m:
        return None
    rest = m.group(3).strip().lower()
    return pc(m.group(1), m.group(2)), (rest.startswith("m") and not rest.startswith("maj"))


def chords_of(prog: dict) -> list[tuple[int, str, str]]:
    """(root, quality, length) in section order; a split bar ``A:3|B:1`` is two chords."""
    secs = prog.get("original_sections") or prog.get("sections") or {}
    out = []
    for name in secs if isinstance(secs, dict) else []:
        for e in secs[name] or []:
            text = e.get("chord") if isinstance(e, dict) else e
            bars = str(e.get("bars", 1)) if isinstance(e, dict) else "1"
            for part in str(text or "").replace("|", " ").split():
                m = CHORD.match(part)
                if m:
                    out.append((pc(m.group(1), m.group(2)), m.group(3), bars + ":" + (m.group(4) or "")))
    return out


def is_minor_quality(q: str) -> bool:
    return q.startswith("m") and not q.startswith("maj")


def key_fit(chords, tonic: int, minor: bool) -> float:
    """Share of chords whose root (and third) belong to the key, plus a bonus for the tonic chord itself."""
    if not chords:
        return 0.0
    scale = MINOR if minor else MAJOR
    score = 0.0
    for root, q, _ in chords:
        deg = (root - tonic) % 12
        third = (deg + (3 if is_minor_quality(q) or q.startswith(("dim", "\u00f8", "\u00b0")) else 4)) % 12
        if deg in scale:
            score += 0.6 + (0.4 if third in scale else 0)
    tonic_ok = any((r - tonic) % 12 == 0 and is_minor_quality(q) == minor for r, q, _ in chords)
    return score / len(chords) + (0.25 if tonic_ok else 0)


def transposition(a, b) -> int | None:
    """The one interval that turns ``a`` into ``b``, or None."""
    if len(a) != len(b) or not a:
        return None
    d = (b[0][0] - a[0][0]) % 12
    return d if all((y[0] - x[0]) % 12 == d and x[1] == y[1] for x, y in zip(a, b)) else None


def shared_run(a, b) -> int:
    best = 0
    for i, j in itertools.product(range(len(a)), range(len(b))):
        if a[i][1] != b[j][1]:
            continue
        d, n = (b[j][0] - a[i][0]) % 12, 0
        while i + n < len(a) and j + n < len(b) and a[i + n][1] == b[j + n][1] and (b[j + n][0] - a[i + n][0]) % 12 == d:
            n += 1
        best = max(best, n)
    return best


def load(path: str):
    with open(path, encoding="utf-8-sig") as fh:
        return json.load(fh)


def collect(node, where: str, found: dict, depth: int = 0) -> None:
    if depth > 40:
        return
    if isinstance(node, str) and node[:1] in "{[" and len(node) > 20:
        try:
            node = json.loads(node)
        except ValueError:
            return
    if isinstance(node, list):
        for v in node:
            collect(v, where, found, depth + 1)
        return
    if not isinstance(node, dict):
        return
    payload = node.get("payload")
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except ValueError:
            payload = None
    if isinstance(payload, dict) and isinstance(payload.get("progression"), dict):
        dead = node.get("valid") is False or payload.get("valid") is False or bool(node.get("deleted_at"))
        found["songs"].append({"store": "saved_item", "where": where, "prog": payload["progression"], "row_key": node.get("item_key"),
                               "row_title": node.get("title"), "inactive": dead})
        return
    for k, v in node.items():
        if k == "cpl_saved_progressions" and isinstance(v, dict):
            for name, prog in v.items():
                if isinstance(prog, dict):
                    found["songs"].append({"store": "workspace", "where": where, "prog": prog, "row_key": None, "row_title": name, "inactive": False})
        elif k in ("cpl_active_progression", "active_song_state", "selected_song", "practice_key_by_source") and isinstance(v, dict) and v:
            found["state"].setdefault(k, []).append(v)
        collect(v, where, found, depth + 1)


def check(found: dict, show_names: bool = False) -> list[dict]:
    songs, out, labels = [], [], {}
    for s in found["songs"]:
        p = s["prog"]
        s = dict(s, id=str(p.get("id") or ""), name=str(p.get("name") or s["row_title"] or ""), key=p.get("original_key_center") or p.get("key_center"),
                 chords=chords_of(p))
        sig = (s["store"], s["id"], s["name"], str(s["key"]), json.dumps(s["chords"]))
        if sig not in [x["sig"] for x in songs]:
            songs.append(dict(s, sig=sig))

    def lab(s: dict) -> str:
        key = s["id"] or s["name"]
        labels.setdefault(key, f"song-{len(labels) + 1}")
        shown = f"{labels[key]} id={key[:10]}" + (f" '{s['name']}'" if show_names else "")
        return shown + f" [{s['store']}{' inactive' if s['inactive'] else ''}] key={s['key']} chords={len(s['chords'])}"

    def add(level: str, kind: str, text: str) -> None:
        item = {"level": level, "kind": kind, "detail": text}
        if item not in out:
            out.append(item)

    for a, b in itertools.combinations(songs, 2):
        same_id = bool(a["id"] and a["id"] == b["id"])
        if same_id:
            diffs = []
            if a["name"] != b["name"]:
                diffs.append("title")
            if parse_key(a["key"]) != parse_key(b["key"]):
                diffs.append("key")
            if a["chords"] != b["chords"]:
                t = transposition(a["chords"], b["chords"])
                diffs.append("chords" + (f" (moved by {t} semitones)" if t else ""))
            if diffs:
                add("HIGH", "stores-disagree" if a["store"] != b["store"] else "duplicate-id", f"{lab(a)}  vs  {lab(b)}: {', '.join(diffs)}")
            continue
        t = transposition(a["chords"], b["chords"])
        if t is not None and len(a["chords"]) >= 3:
            add("HIGH", "same-chords-transposed", f"{lab(a)}  ==  {lab(b)} moved by {t} semitones")
        else:
            run = shared_run(a["chords"], b["chords"])
            if run >= 5:
                add("MEDIUM", "long-shared-run", f"{lab(a)}  and  {lab(b)} share {run} chords in a row")
    for s in songs:
        if s["store"] == "saved_item":
            if s["id"] and s["row_key"] and re.sub(r"\W", "", s["id"]) not in re.sub(r"\W", "", str(s["row_key"])):
                add("HIGH", "row-key-mismatch", f"{lab(s)}: the row's item key names another song id")
            if s["row_title"] and s["name"] and str(s["row_title"]).strip() != s["name"].strip():
                add("HIGH", "row-key-mismatch", f"{lab(s)}: the row's title differs from the title inside")
        elif s["row_title"] and s["prog"].get("name") and str(s["row_title"]).strip() != str(s["prog"]["name"]).strip():
            add("HIGH", "row-key-mismatch", f"{lab(s)}: stored under another title than its own")
        key = parse_key(s["key"])
        if key is None:
            add("MEDIUM", "key-vs-chords", f"{lab(s)}: no readable Original Key")
        elif len(s["chords"]) >= 3:
            own = key_fit(s["chords"], *key)
            best = max(((key_fit(s["chords"], r, m), r, m) for r in range(12) for m in (False, True)), key=lambda x: x[0])
            if best[0] - own >= 0.35:
                names = "C Db D Eb E F Gb G Ab A Bb B".split()
                add("MEDIUM", "key-vs-chords", f"{lab(s)}: chords fit {names[best[1]]}{'m' if best[2] else ''} ({best[0]:.2f}) better than {s['key']} ({own:.2f})")
    by_id = {s["id"]: s for s in songs if s["id"] and s["store"] == "workspace"} or {s["id"]: s for s in songs if s["id"]}
    state = found["state"]
    actives = []
    for rec in state.get("active_song_state", []) + state.get("selected_song", []):
        pick = str(rec.get("pick_key") or "")
        if not pick.startswith("custom::"):
            continue
        sid = pick[8:]
        actives.append(sid)
        song = by_id.get(sid)
        if not song:
            continue
        title = str(rec.get("custom_progression_name") or rec.get("title") or "").strip()
        key = rec.get("custom_home_key") or rec.get("key")
        wrong = [w for w, bad in (("title", title and title != song["name"].strip()), ("key", key and parse_key(key) != parse_key(song["key"]))) if bad]
        if wrong:
            add("HIGH", "active-mixed", f"saved active song {lab(song)}: {' and '.join(wrong)} belong to another song")
    for draft in state.get("cpl_active_progression", []):
        did = str(draft.get("id") or "")
        song = by_id.get(did)
        if did and actives and did not in actives:
            add("LOW", "editor-not-active", f"the Custom draft is id={did[:10]}, the active song is id={actives[0][:10]}")
        if song and chords_of(draft) and chords_of(draft) != song["chords"]:
            other = [o for o in by_id.values() if o["id"] != did and transposition(o["chords"], chords_of(draft)) is not None and len(o["chords"]) >= 3]
            if other:
                add("HIGH", "active-mixed", f"the Custom draft of {lab(song)} holds the chords of {lab(other[0])}")
    for store in state.get("practice_key_by_source", []):
        for pick, val in store.items():
            song = by_id.get(str(pick)[8:]) if str(pick).startswith("custom::") else None
            val = val.get("key") if isinstance(val, dict) else val
            k, home = parse_key(val), parse_key(song["key"]) if song else None
            if k and home and k[1] != home[1]:
                add("LOW", "practice-key", f"{lab(song)}: saved Practice Key {val} is in the other mode")
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    return sorted(out, key=lambda f: order[f["level"]])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--names", action="store_true", help="print song titles")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    found: dict = {"songs": [], "state": {}}
    for path in args.files:
        collect(load(path), path, found)
    n = {s: sum(1 for x in found["songs"] if x["store"] == s) for s in ("workspace", "saved_item")}
    findings = check(found, args.names)
    if args.json:
        print(json.dumps({"read": n, "findings": findings}, indent=1))
    else:
        print(f"read {n['workspace']} workspace songs and {n['saved_item']} saved-item songs from {len(args.files)} file(s)")
        for f in findings:
            print(f"{f['level']:6} {f['kind']:23} {f['detail']}")
        if not found["songs"]:
            print("NO CUSTOM SONGS FOUND: nothing was checked (this is not a clean result)")
        elif not findings:
            print("no findings")
    if not found["songs"]:
        return 2
    return 1 if any(f["level"] != "LOW" for f in findings) else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
