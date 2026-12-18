"""Smoke tests for studio page navigation and history stacks."""

from unittest.mock import patch

from app_ui import OPENAI_PAGE_ID, sidebar_studio_page_items
from studio_nav_history import (
    STUDIO_PAGE_IDS,
    go_back,
    go_forward,
    init_nav_history,
    navigate_studio_page,
)
from studio_page_persistence import handle_studio_page_transition


def test_sidebar_openai_page_only_when_ai_enabled():
    without = [pid for pid, _ in sidebar_studio_page_items(ai_enabled=False)]
    with_ai = [pid for pid, _ in sidebar_studio_page_items(ai_enabled=True)]
    assert OPENAI_PAGE_ID not in without
    assert OPENAI_PAGE_ID in with_ai
    assert "practice" in without and "practice" in with_ai


def test_nav_history_public_exports():
    import studio_nav_history as mod

    for name in (
        "init_nav_history",
        "navigate_studio_page",
        "render_floating_nav_history",
        "render_studio_history_toolbar",
        "render_sidebar_nav_history",
        "render_nav_deploy_marker",
    ):
        assert hasattr(mod, name), name
        assert callable(getattr(mod, name))
    assert getattr(mod, "NAVIGATION_UI_DEPLOY_MARKER", "")


def test_studio_page_order_includes_all_pages():
    expected = {
        "home",
        "practice",
        "picker",
        "backing",
        "custom",
        "composer",
        "creative",
        "multitrack",
        "analysis",
        "log",
        "jazz_pop_library",
        "openai",
    }
    assert expected == set(STUDIO_PAGE_IDS)


@patch("music_persistent_state.after_studio_page_change")
def test_navigate_studio_page_records_history(_mock_save):
    state: dict = {"studio_page": "practice"}
    init_nav_history(state)
    assert navigate_studio_page(state, "backing") is True
    _mock_save.assert_called_once()
    assert state["studio_page"] == "backing"
    assert len(state["studio_nav_back"]) == 1
    assert state["studio_nav_forward"] == []


@patch("music_persistent_state.after_studio_page_change")
def test_back_and_forward_restore_pages(_mock_save):
    state: dict = {"studio_page": "practice"}
    init_nav_history(state)
    navigate_studio_page(state, "picker")
    navigate_studio_page(state, "backing")
    assert state["studio_page"] == "backing"
    assert go_back(state) is True
    handle_studio_page_transition(state)
    assert state["studio_page"] == "picker"
    assert go_forward(state) is True
    handle_studio_page_transition(state)
    assert state["studio_page"] == "backing"


def test_invalid_page_id_is_rejected():
    state: dict = {"studio_page": "practice"}
    init_nav_history(state)
    assert navigate_studio_page(state, "not_a_page") is False
    assert state["studio_page"] == "practice"


def test_same_page_navigation_is_noop():
    state: dict = {"studio_page": "practice"}
    init_nav_history(state)
    assert navigate_studio_page(state, "practice") is False
    assert state["studio_nav_back"] == []


def test_quick_nav_css_restores_art_face_without_hidden_buttons():
    from app_ui import (
        STUDIO_QUICK_NAV_PANEL_KEY,
        _nav_art_face_html,
        _quick_nav_artistic_css,
        _resolve_quick_nav_current_page,
        _studio_quick_nav_button_key,
        nav_compact_button_label,
    )

    css = _quick_nav_artistic_css().lower()
    assert "opacity: 0" not in css
    assert "color: transparent" not in css
    assert "text-indent: -9999" not in css
    assert "position: absolute" not in css
    assert "caveat" in css
    assert "ui-nav-script-label" in css
    assert "ui-nav-art-face" in css
    assert STUDIO_QUICK_NAV_PANEL_KEY == "studio_quick_nav_panel"
    assert _studio_quick_nav_button_key("practice") == "studio_quick_nav_btn_practice"
    assert nav_compact_button_label("picker") == "Songs"
    assert _resolve_quick_nav_current_page({"studio_page": "backing"}, "practice") == "backing"
    from app_ui import nav_icon_button_label

    practice_btn = nav_icon_button_label("practice")
    songs_btn = nav_icon_button_label("picker")
    assert practice_btn.endswith("Practice")
    assert "🎯" in practice_btn
    assert songs_btn.endswith("Songs")
    assert "🎼" in songs_btn
    face = _nav_art_face_html("practice", active=True)
    assert "Practice" in face
    assert "ui-nav-icon" in face
    assert "_art_" not in _studio_quick_nav_button_key("picker")


def test_quick_nav_uses_one_stable_button_key_per_page():
    from app_ui import TOP_NAV_PAGE_IDS, _studio_quick_nav_button_key

    keys = [_studio_quick_nav_button_key(page_id) for page_id in TOP_NAV_PAGE_IDS]
    assert len(keys) == len(set(keys))
    assert all(key.startswith("studio_quick_nav_btn_") for key in keys)
    assert all("_art_" not in key for key in keys)


def test_quick_nav_skips_duplicate_render_same_run():
    from unittest.mock import MagicMock, patch

    import app_ui as nav_mod
    from app_ui import (
        render_page_quick_nav,
        reset_quick_nav_render_diagnostics,
    )

    state: dict = {"studio_page": "practice"}
    reset_quick_nav_render_diagnostics(state)

    with patch("app_ui._render_quick_nav_row") as mock_row, patch(
        "app_ui._render_music_coach_insight_below_quick_nav"
    ), patch("streamlit.container"):
        render_page_quick_nav(state, current_page="practice", rerun_fn=lambda: None)
        render_page_quick_nav(state, current_page="practice", rerun_fn=lambda: None)

    assert nav_mod._QUICK_NAV_RENDERED_THIS_EXEC is True
    assert state["quick_nav_render_count"] == 1
    assert mock_row.call_count == 2
    locations = state.get("quick_nav_render_locations") or []
    assert len(locations) == 2
    assert locations[0].get("skipped_duplicate") is False
    assert locations[1].get("skipped_duplicate") is True
    assert locations[0].get("container_id") == "studio_quick_nav_panel"


def test_quick_nav_resets_between_script_runs():
    from unittest.mock import patch

    import app_ui as nav_mod
    from app_ui import render_page_quick_nav, reset_quick_nav_render_diagnostics

    state: dict = {"studio_page": "practice"}

    with patch("app_ui._render_quick_nav_row") as mock_row, patch(
        "app_ui._render_music_coach_insight_below_quick_nav"
    ), patch("streamlit.container"):
        reset_quick_nav_render_diagnostics(state)
        render_page_quick_nav(state, current_page="practice", rerun_fn=lambda: None)
        assert mock_row.call_count == 2

        reset_quick_nav_render_diagnostics(state)
        assert nav_mod._QUICK_NAV_RENDERED_THIS_EXEC is False
        render_page_quick_nav(state, current_page="backing", rerun_fn=lambda: None)
        assert mock_row.call_count == 4


def test_cross_page_links_skips_when_canonical_nav_rendered():
    from unittest.mock import patch

    from app_ui import (
        _QUICK_NAV_RENDERED_THIS_EXEC,
        render_cross_page_links,
        render_page_quick_nav,
        reset_quick_nav_render_diagnostics,
    )

    state: dict = {"studio_page": "practice"}
    reset_quick_nav_render_diagnostics(state)

    with patch("app_ui._render_quick_nav_row"), patch(
        "app_ui._render_music_coach_insight_below_quick_nav"
    ), patch("streamlit.container"), patch("app_ui._render_nav_art_cell") as mock_art:
        render_page_quick_nav(state, current_page="practice", rerun_fn=lambda: None)
        assert _QUICK_NAV_RENDERED_THIS_EXEC is True
        render_cross_page_links(
            state,
            current_page="practice",
            rerun_fn=lambda: None,
            key_prefix="practice_nav",
            pages=["picker", "backing"],
        )

    assert mock_art.call_count == 0
    locations = state.get("quick_nav_render_locations") or []
    skipped = [loc for loc in locations if loc.get("skipped_duplicate")]
    assert any(loc.get("key_prefix") == "practice_nav" for loc in skipped)


def test_simple_nav_mode_uses_plain_button_keys():
    from app_ui import (
        SIMPLE_NAV_PAGE_IDS,
        USE_SIMPLE_MUSIC_NAV_KEY,
        _simple_nav_css,
        _studio_simple_nav_button_key,
        use_simple_music_nav,
    )

    css = _simple_nav_css().lower()
    assert "caveat" not in css
    assert "ui-nav-art" not in css
    assert "studio_simple_nav_btn_" in css
    assert use_simple_music_nav({USE_SIMPLE_MUSIC_NAV_KEY: True})
    assert not use_simple_music_nav({})
    assert not use_simple_music_nav({USE_SIMPLE_MUSIC_NAV_KEY: False})
    keys = [_studio_simple_nav_button_key(page_id) for page_id in SIMPLE_NAV_PAGE_IDS]
    assert keys == [
        "studio_simple_nav_btn_home",
        "studio_simple_nav_btn_practice",
        "studio_simple_nav_btn_picker",
        "studio_simple_nav_btn_backing",
        "studio_simple_nav_btn_custom",
        "studio_simple_nav_btn_composer",
        "studio_simple_nav_btn_creative",
        "studio_simple_nav_btn_analysis",
        "studio_simple_nav_btn_multitrack",
        "studio_simple_nav_btn_log",
    ]


def test_quick_nav_rows_cover_all_top_nav_pages():
    from app_ui import QUICK_NAV_ROW_PRIMARY, QUICK_NAV_ROW_SECONDARY, TOP_NAV_PAGE_IDS

    assert set(QUICK_NAV_ROW_PRIMARY + QUICK_NAV_ROW_SECONDARY) == set(TOP_NAV_PAGE_IDS)


def test_jazz_pop_library_is_not_a_standalone_nav_destination():
    """The showcase is a transient VIEW on Song Selection ("picker"), not a
    second page - Home > Explore Jazz/Pop Songs are the only entry points,
    and no nav surface offers it directly. Its old page id's metadata
    (icon/colour/STUDIO_PAGE_IDS membership) stays registered as inert
    history - nothing sets studio_page to it any more."""
    from app_ui import (
        QUICK_NAV_ROW_PRIMARY,
        QUICK_NAV_ROW_SECONDARY,
        SIMPLE_NAV_PAGE_IDS,
        STUDIO_PAGE_META,
        TOP_NAV_PAGE_IDS,
        sidebar_studio_page_items,
        studio_page_accent,
    )

    assert "jazz_pop_library" not in QUICK_NAV_ROW_PRIMARY + QUICK_NAV_ROW_SECONDARY
    assert "jazz_pop_library" not in SIMPLE_NAV_PAGE_IDS
    assert "jazz_pop_library" not in TOP_NAV_PAGE_IDS
    assert "jazz_pop_library" not in [pid for pid, _ in sidebar_studio_page_items(ai_enabled=False)]
    assert "jazz_pop_library" not in [pid for pid, _ in sidebar_studio_page_items(ai_enabled=True)]

    # Inert metadata only - kept so an old history/back-forward entry still
    # resolves a label/colour rather than crashing; nothing navigates here.
    assert "jazz_pop_library" in STUDIO_PAGE_IDS
    assert STUDIO_PAGE_META["jazz_pop_library"]["label"] == "Jazz & Pop Library"
    assert studio_page_accent("jazz_pop_library").startswith("#")


def test_floating_nav_history_renders_side_buttons():
    import inspect

    import studio_nav_history as mod

    src = inspect.getsource(mod.render_floating_nav_history)
    assert "studio_nav_back_btn" in src
    assert "studio_nav_forward_btn" in src
    assert "studio_nav_toolbar" not in src
    assert "columns" not in src


def test_studio_history_nav_gutter_pin_script():
    import inspect

    from app_ui import _inject_studio_history_nav_pin_script

    src = inspect.getsource(_inject_studio_history_nav_pin_script)
    assert "gutterBackLeft" in src
    assert "ResizeObserver" in src
    assert "MutationObserver" not in src
    assert "--studio-history-back-left" in src


def test_songs_page_creative_button_uses_existing_nav_icon():
    from app_ui import STUDIO_PAGE_META, nav_compact_button_label, nav_icon_button_label

    assert STUDIO_PAGE_META["creative"]["icon"] == "🎨"
    assert nav_compact_button_label("creative") == "Creative"
    assert nav_icon_button_label("creative") == "🎨 Creative"


def test_songs_page_creative_button_is_pure_picker_navigation():
    from pathlib import Path

    from studio_page_persistence import _NON_RESTORABLE_WIDGET_KEYS

    src = (Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py").read_text(
        encoding="utf-8"
    )
    assert 'key="picker_card_creative"' in src
    assert 'nav_icon_button_label("creative")' in src
    assert '_picker_navigate("creative")' in src
    assert "picker_card_creative" in _NON_RESTORABLE_WIDGET_KEYS
    assert '"creative":' not in src.split("_PICKER_NAV_ANCHORS", 1)[1].split("_CATALOG_RECENT_KEY", 1)[0]


@patch("music_persistent_state.after_studio_page_change")
def test_songs_to_creative_navigation_does_not_mutate_source_ownership(_mock_save):
    state = {
        "studio_page": "picker",
        "active_music_source": "catalog",
        "active_catalog_pick_key": "Pop\x1fShape of You",
        "song": "Shape of You",
        "display_key": "Bm",
        "written_charts": True,
        "guitar_shape": "CAGED",
        "improv_song_source": "Active song",
        "sbi_preview_source": "Active song",
        "last_custom_source": {"title": "Trial Song", "key": "D"},
        "_backing_explicit_handoff_source": "song_improv",
    }
    init_nav_history(state)
    before = {
        key: state[key]
        for key in (
            "active_music_source",
            "active_catalog_pick_key",
            "song",
            "display_key",
            "written_charts",
            "guitar_shape",
            "improv_song_source",
            "sbi_preview_source",
            "last_custom_source",
            "_backing_explicit_handoff_source",
        )
    }
    assert navigate_studio_page(state, "creative") is True
    assert state["studio_page"] == "creative"
    for key, value in before.items():
        assert state[key] == value, key
    assert state.get("_backing_open_intent") in (None, "")
