"""Selection specifications: what a teacher prescribes, and how much is left to the student.

A prescribed setting used to be a scalar -- one song, one key, one tempo. The owner's Phase 3 brief
asks for the whole range between "play exactly this" and "choose whatever you like", for songs
(modes A-G) and equally for keys, tempos, sections and grooves.

A spec carries two independent things, and keeping them apart is the point:

  mode      how wide the choice is        exact / all_of / any_of / filter / range / any
  strength  what a difference MEANS       required / recommended / student_choice

Only a ``required`` spec can be violated. A difference from a ``recommended`` spec is reported as a
difference, because that is what it is. A difference from a ``student_choice`` spec is not a
difference at all -- the student was asked to choose, and they chose. The owner was explicit:
differences are "presented accurately rather than automatically treated as failures unless they
violate an explicit assignment requirement".

Honesty note about difficulty, which shapes this whole module. The catalog has **no song difficulty
rating**. It has ``chart_versions`` -- per-song chart arrangements at Beginner, Intermediate and
Advanced complexity -- on 145 of 172 songs. So a difficulty filter here means "this song has a chart
at that level", it is described in those words everywhere a human reads it, and the 27 songs with no
chart versions are excluded rather than given a guessed level. ``describe()`` is what the interface
shows, so the distinction cannot be lost between here and the teacher.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

# --- strength ---------------------------------------------------------------------------------
REQUIRED = "required"
RECOMMENDED = "recommended"
STUDENT_CHOICE = "student_choice"
STRENGTHS: tuple[str, ...] = (REQUIRED, RECOMMENDED, STUDENT_CHOICE)

# --- modes ------------------------------------------------------------------------------------
EXACT = "exact"          # A -- one specific value
ALL_OF = "all_of"        # B -- every listed value is required
ANY_OF = "any_of"        # C -- the student picks from the teacher's list
FILTER = "filter"        # D/E/F -- genre, chart level, or both
RANGE = "range"          # a tempo band
ANY = "any"              # G -- unrestricted within what the student is already authorised to use
MODES: tuple[str, ...] = (EXACT, ALL_OF, ANY_OF, FILTER, RANGE, ANY)

# Which modes make sense for which kind of field. A tempo has no genre; a song has no range.
_LIST_FIELDS = frozenset({"song", "key", "required_keys", "section", "feel", "mission", "exercise"})
_RANGE_FIELDS = frozenset({"tempo_bpm", "bars", "take_count", "repetitions"})

CHART_LEVELS: tuple[str, ...] = ("Beginner", "Intermediate", "Advanced")

# The twelve keys, for "all 12 keys" and for validating a key choice.
ALL_KEYS: tuple[str, ...] = (
    "C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B",
)

# --- comparison verdicts ------------------------------------------------------------------------
SATISFIED = "satisfied"    # what was used matches what was asked
DIFFERS = "differs"        # it does not match, but nothing required it to
VIOLATION = "violation"    # it does not match an explicit requirement
OPEN = "open"              # the student was asked to choose; their choice is recorded, not judged
UNREPORTED = "unreported"  # the activity reports no value for this field


class SpecError(ValueError):
    """A spec that could not mean anything. Raised at construction, never stored."""


@dataclass(frozen=True)
class SelectionSpec:
    """One prescribed setting, from 'exactly this' to 'anything you like'."""

    field_name: str
    mode: str = EXACT
    values: tuple[str, ...] = ()
    filters: Mapping[str, Any] = field(default_factory=dict)
    low: int | None = None
    high: int | None = None
    choose_count: int = 1
    strength: str = REQUIRED
    note: str = ""

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise SpecError(f"unknown selection mode {self.mode!r}; known: {list(MODES)}")
        if self.strength not in STRENGTHS:
            raise SpecError(f"unknown strength {self.strength!r}; known: {list(STRENGTHS)}")
        if self.mode in (EXACT, ALL_OF, ANY_OF) and not self.values:
            raise SpecError(f"{self.field_name!r} mode {self.mode!r} needs at least one value")
        if self.mode == EXACT and len(self.values) != 1:
            raise SpecError(
                f"{self.field_name!r} mode 'exact' takes exactly one value, got {len(self.values)}"
            )
        if self.mode == RANGE:
            if self.low is None or self.high is None:
                raise SpecError(f"{self.field_name!r} mode 'range' needs both low and high")
            if self.low > self.high:
                raise SpecError(f"{self.field_name!r} range {self.low}-{self.high} is inverted")
            if self.field_name not in _RANGE_FIELDS:
                raise SpecError(f"{self.field_name!r} is not a numeric field; 'range' cannot apply")
        if self.mode == FILTER:
            if not self.filters:
                raise SpecError(f"{self.field_name!r} mode 'filter' needs at least one filter")
            unknown = set(self.filters) - {"genre", "chart_level", "has_sections"}
            if unknown:
                raise SpecError(
                    f"{self.field_name!r} filter does not understand {sorted(unknown)}; the "
                    "catalog only carries genre and chart_versions"
                )
            level = self.filters.get("chart_level")
            if level is not None and level not in CHART_LEVELS:
                raise SpecError(
                    f"chart_level {level!r} is not one the catalog has; known: {list(CHART_LEVELS)}"
                )
        if self.mode == ANY_OF and self.choose_count > len(self.values):
            raise SpecError(
                f"{self.field_name!r} asks the student to choose {self.choose_count} of "
                f"{len(self.values)}"
            )
        if self.choose_count < 1:
            raise SpecError(f"{self.field_name!r} choose_count must be at least 1")
        # A spec the student is free to ignore cannot also be the thing they must do.
        if self.mode == ANY and self.strength == REQUIRED:
            raise SpecError(
                f"{self.field_name!r} mode 'any' cannot be 'required': there is nothing to require. "
                "Use strength 'student_choice'."
            )

    # -- serialisation ---------------------------------------------------------------------
    def to_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {"spec": 1, "mode": self.mode, "strength": self.strength}
        if self.values:
            out["values"] = list(self.values)
        if self.filters:
            out["filters"] = dict(self.filters)
        if self.low is not None:
            out["low"] = self.low
        if self.high is not None:
            out["high"] = self.high
        if self.choose_count != 1:
            out["choose_count"] = self.choose_count
        if self.note:
            out["note"] = self.note
        return out

    @property
    def is_open(self) -> bool:
        """True when the student is being asked to choose rather than to comply."""
        return self.strength == STUDENT_CHOICE or self.mode in (ANY_OF, FILTER, ANY)


def is_spec(value: Any) -> bool:
    """A stored setting is either a plain scalar or a spec. This tells them apart."""
    return isinstance(value, Mapping) and "spec" in value and "mode" in value


def from_json(field_name: str, value: Any) -> SelectionSpec:
    """Read a stored setting. A bare scalar is an exact, required spec -- which is what a scalar
    always meant, so old assignments keep working without migration."""
    if not is_spec(value):
        if isinstance(value, (list, tuple)):
            return SelectionSpec(field_name, ALL_OF, tuple(str(v) for v in value))
        return SelectionSpec(field_name, EXACT, (str(value),))
    data = dict(value)
    return SelectionSpec(
        field_name=field_name,
        mode=str(data.get("mode") or EXACT),
        values=tuple(str(v) for v in (data.get("values") or ())),
        filters=dict(data.get("filters") or {}),
        low=data.get("low"),
        high=data.get("high"),
        choose_count=int(data.get("choose_count") or 1),
        strength=str(data.get("strength") or REQUIRED),
        note=str(data.get("note") or ""),
    )


# -- constructors a builder actually calls ---------------------------------------------------

def exact(field_name: str, value: Any, *, strength: str = REQUIRED) -> SelectionSpec:
    return SelectionSpec(field_name, EXACT, (str(value),), strength=strength)


def all_of(field_name: str, values: Iterable[Any], *, strength: str = REQUIRED) -> SelectionSpec:
    return SelectionSpec(field_name, ALL_OF, tuple(str(v) for v in values), strength=strength)


def any_of(field_name: str, values: Iterable[Any], *, choose: int = 1,
           strength: str = STUDENT_CHOICE) -> SelectionSpec:
    return SelectionSpec(field_name, ANY_OF, tuple(str(v) for v in values),
                         choose_count=choose, strength=strength)


def by_filter(field_name: str, *, genre: str = "", chart_level: str = "",
              strength: str = STUDENT_CHOICE) -> SelectionSpec:
    filters: dict[str, Any] = {}
    if genre:
        filters["genre"] = genre
    if chart_level:
        filters["chart_level"] = chart_level
    return SelectionSpec(field_name, FILTER, filters=filters, strength=strength)


def in_range(field_name: str, low: int, high: int, *, strength: str = REQUIRED) -> SelectionSpec:
    return SelectionSpec(field_name, RANGE, low=int(low), high=int(high), strength=strength)


def student_choice(field_name: str, *, note: str = "") -> SelectionSpec:
    return SelectionSpec(field_name, ANY, strength=STUDENT_CHOICE, note=note)


def all_twelve_keys() -> SelectionSpec:
    return SelectionSpec("required_keys", ALL_OF, ALL_KEYS, strength=REQUIRED)


def any_n_keys(count: int) -> SelectionSpec:
    return SelectionSpec("required_keys", ANY_OF, ALL_KEYS, choose_count=int(count),
                         strength=STUDENT_CHOICE)


# -- description: the words a teacher and a student actually read -------------------------------

_FIELD_WORDS = {
    "song": "song", "required_keys": "keys", "key": "key", "tempo_bpm": "tempo",
    "section": "section", "feel": "groove", "instrument": "instrument",
    "mission": "mission", "exercise": "exercise", "scale_type": "scale",
    "melody_mode": "melody mode", "bars": "bars", "take_count": "takes",
}


def _joined(values: Iterable[str], conjunction: str = "and") -> str:
    items = [str(v) for v in values]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} {conjunction} {items[1]}"
    return ", ".join(items[:-1]) + f" {conjunction} {items[-1]}"


def describe(spec: SelectionSpec) -> str:
    """One line, in the words the interface shows. Difficulty is always described as a chart
    level, never as a property of the song, because the catalog does not carry one."""
    word = _FIELD_WORDS.get(spec.field_name, spec.field_name.replace("_", " "))
    if spec.mode == EXACT:
        return f"{word.capitalize()}: {spec.values[0]}"
    if spec.mode == ALL_OF:
        if spec.field_name == "required_keys" and set(spec.values) == set(ALL_KEYS):
            return "All 12 keys"
        return f"{word.capitalize()}: {_joined(spec.values)} (all required)"
    if spec.mode == ANY_OF:
        n = spec.choose_count
        if spec.field_name in ("required_keys", "key") and set(spec.values) == set(ALL_KEYS):
            # Spelling out all twelve reads as a list to memorise rather than as a free choice.
            if n == 1:
                return "Any key — student chooses"
            return f"Any {n} of the 12 keys — student chooses"
        plural = "" if n == 1 else f"{n} "
        return f"Student chooses {plural}from: {_joined(spec.values, 'or')}"
    if spec.mode == RANGE:
        unit = " BPM" if spec.field_name == "tempo_bpm" else ""
        return f"{word.capitalize()}: between {spec.low} and {spec.high}{unit}"
    if spec.mode == FILTER:
        genre = spec.filters.get("genre")
        level = spec.filters.get("chart_level")
        bits = []
        if genre:
            bits.append(f"a {genre} {word}")
        else:
            bits.append(f"any {word}")
        if level:
            article = "an" if level[:1].upper() in "AEIOU" else "a"
            bits.append(f"that has {article} {level} chart")
        return "Student chooses " + " ".join(bits)
    if spec.mode == ANY:
        # "from their own library" is true of a song and of nothing else: a section, a tempo or a
        # groove belongs to the piece, not to a library.
        if spec.field_name == "song":
            base = "Student chooses any song from their own library"
        else:
            base = f"Student chooses the {word}"
        return f"{base} — {spec.note}" if spec.note else base
    return word


def strength_note(spec: SelectionSpec) -> str:
    """What a difference from this spec would mean. Shown beside the requirement."""
    if spec.strength == REQUIRED:
        return "Required"
    if spec.strength == RECOMMENDED:
        return "Recommended — a different choice is recorded, not marked wrong"
    return "Student's choice — recorded for the teacher to see"


# -- resolving a song spec against the real catalog ---------------------------------------------

def _catalog_records() -> list[Mapping[str, Any]]:
    try:
        from song_catalog.catalog import curated_song_records
        return list(curated_song_records())
    except Exception:
        return []


def _record_genres(record: Mapping[str, Any]) -> list[str]:
    try:
        from song_catalog.catalog import song_genres
        return list(song_genres(record))
    except Exception:
        primary = str(record.get("genre") or "")
        return [primary] if primary else []


def _chart_levels(record: Mapping[str, Any]) -> tuple[str, ...]:
    versions = record.get("chart_versions") or {}
    if not isinstance(versions, Mapping):
        return ()
    return tuple(level for level in CHART_LEVELS if level in versions)


def catalog_genres() -> tuple[str, ...]:
    """Every genre the real catalog actually uses. Nothing invented, nothing hard-coded."""
    seen: dict[str, None] = {}
    for record in _catalog_records():
        for genre in _record_genres(record):
            seen.setdefault(str(genre), None)
    return tuple(sorted(seen))


def catalog_songs(*, genre: str = "", chart_level: str = "") -> tuple[str, ...]:
    """Song titles matching a genre and/or a chart level.

    A song with no chart versions is **excluded** from a chart-level filter rather than being
    assigned a level it does not have. 27 of the catalog's 172 songs are in that position.
    """
    out: list[str] = []
    for record in _catalog_records():
        title = str(record.get("title") or "")
        if not title:
            continue
        if genre and genre not in _record_genres(record):
            continue
        if chart_level and chart_level not in _chart_levels(record):
            continue
        out.append(title)
    return tuple(sorted(set(out)))


def resolve_options(spec: SelectionSpec) -> tuple[str, ...]:
    """What the student may pick. Empty for mode ANY, where the student's own library decides and
    the teacher never sees its contents."""
    if spec.mode in (EXACT, ALL_OF, ANY_OF):
        return tuple(spec.values)
    if spec.mode == FILTER and spec.field_name == "song":
        return catalog_songs(genre=str(spec.filters.get("genre") or ""),
                             chart_level=str(spec.filters.get("chart_level") or ""))
    return ()


def selectable_count(spec: SelectionSpec) -> int | None:
    """How many options the student has, or None when it is their own library."""
    if spec.mode == ANY:
        return None
    return len(resolve_options(spec))


# -- comparing what was asked with what was used --------------------------------------------------

@dataclass(frozen=True)
class Comparison:
    field_name: str
    verdict: str
    asked: str
    used: str
    detail: str = ""

    @property
    def is_violation(self) -> bool:
        return self.verdict == VIOLATION


def _as_values(used: Any) -> list[str]:
    if used is None or used == "":
        return []
    if isinstance(used, (list, tuple, set)):
        return [str(v) for v in used]
    return [str(used)]


def compare(spec: SelectionSpec, used: Any) -> Comparison:
    """What actually happened, against what was asked.

    The verdict distinguishes a broken requirement from a recorded difference from a free choice.
    Nothing here decides whether the student played well -- it only reports settings.
    """
    asked = describe(spec)
    used_values = _as_values(used)
    used_text = _joined(used_values) if used_values else ""

    if not used_values:
        return Comparison(spec.field_name, UNREPORTED, asked, "",
                          "the activity reported no value for this setting")

    def _verdict(ok: bool, detail: str = "") -> Comparison:
        if ok:
            return Comparison(spec.field_name, SATISFIED, asked, used_text)
        if spec.strength == REQUIRED:
            return Comparison(spec.field_name, VIOLATION, asked, used_text, detail)
        if spec.strength == RECOMMENDED:
            return Comparison(spec.field_name, DIFFERS, asked, used_text, detail)
        return Comparison(spec.field_name, OPEN, asked, used_text)

    if spec.mode == EXACT:
        return _verdict(used_values == [spec.values[0]],
                        f"asked for {spec.values[0]}, used {used_text}")
    if spec.mode == ALL_OF:
        missing = [v for v in spec.values if v not in used_values]
        return _verdict(not missing, f"missing {_joined(missing)}")
    if spec.mode == ANY_OF:
        outside = [v for v in used_values if v not in spec.values]
        if outside:
            return _verdict(False, f"{_joined(outside)} was not on the approved list")
        if len(used_values) < spec.choose_count:
            return _verdict(False,
                            f"chose {len(used_values)} of {spec.choose_count} required")
        return Comparison(spec.field_name, SATISFIED, asked, used_text)
    if spec.mode == RANGE:
        try:
            numbers = [int(float(v)) for v in used_values]
        except (TypeError, ValueError):
            return _verdict(False, f"{used_text} is not a number")
        low, high = int(spec.low or 0), int(spec.high or 0)
        outside = [n for n in numbers if not (low <= n <= high)]
        return _verdict(not outside, f"{_joined(str(n) for n in outside)} outside {low}-{high}")
    if spec.mode == FILTER:
        allowed = resolve_options(spec)
        if not allowed:
            return Comparison(spec.field_name, OPEN, asked, used_text,
                              "no catalog filter result to check against")
        outside = [v for v in used_values if v not in allowed]
        return _verdict(not outside, f"{_joined(outside)} does not match the filter")
    # mode ANY -- the student was asked to choose. Recording the choice is the whole job.
    return Comparison(spec.field_name, OPEN, asked, used_text)


def compare_all(settings: Mapping[str, Any], used: Mapping[str, Any]) -> list[Comparison]:
    """Every prescribed setting against what the activity reported."""
    out: list[Comparison] = []
    for name, value in sorted(settings.items()):
        try:
            spec = from_json(name, value)
        except SpecError:
            continue
        out.append(compare(spec, used.get(name)))
    return out


def violations(comparisons: Iterable[Comparison]) -> list[Comparison]:
    return [c for c in comparisons if c.is_violation]
