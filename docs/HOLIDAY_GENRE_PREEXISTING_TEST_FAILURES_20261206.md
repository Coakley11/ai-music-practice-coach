# Pre-existing test failures recorded during the Holiday genre work

**Date:** 2026-12-06
**Candidate:** `catalog/batch-c-ballads-20261203` — `b125f816`, `15f44bf0`
**Baseline compared against:** `ea7ddb85` (the candidate's own tip before the
Holiday work began)

Written for whoever triages the catalog test suite. These failures are **not
caused by the Holiday genre, the multi-genre architecture or the Christmas
artwork**, and they were deliberately left alone: the brief for this work was
explicit not to expand scope into unrelated defects.

## How "pre-existing" was established

The 66 test files matching `catalog|genre|song_card|picker|library|browse|search|card_art`
were run on the candidate. Every failing test ID was then re-run on a clean
worktree checked out at `ea7ddb85`, the commit immediately before the Holiday
work. **All 24 failed there too, identically.** The baseline worktree was
created detached, used only for this comparison, and removed afterwards.

This matters because a count alone proves nothing — a run that silently
collects zero baseline tests reports a false clean. Each ID below was executed
on both sides.

Candidate totals: **881 passed, 420 subtests passed, 24 failed.**

## The 24

| # | Test |
|---|---|
| 1 | `test_catalog_gravity_creative_upload_ownership.py::TestCatalogGravityCreativeUploadOwnership::test_switch_to_catalog_skips_poisoned_last_catalog` |
| 2 | `test_catalog_restore_bpm.py::TestCatalogRestoreBpmSlider::test_force_bpm_sync_overrides_stale_slider` |
| 3 | `test_creative_catalog_handoff_picker.py::TestCreativeCatalogHandoffPicker::test_hevenu_saved_select_other_catalog_song` |
| 4 | `test_creative_catalog_handoff_picker.py::TestCreativeCatalogHandoffPicker::test_reselect_original_say_restores_say_snapshot` |
| 5 | `test_genre_source_mt_fixes.py::TestMusicSourceAlignment::test_reconcile_sets_custom_source_widget` |
| 6 | `test_key_search_alias.py::test_both_cards_use_prefix_filtering_and_install_the_script_every_run` |
| 7 | `test_media_tone_catalog.py::TestMediaToneCatalog::test_ami_payload_best_worst_by_instrument` |
| 8 | `test_media_tone_catalog.py::TestMediaToneCatalog::test_ami_payload_excludes_deleted_tone_take` |
| 9 | `test_media_tone_catalog.py::TestMediaToneCatalog::test_ami_payload_includes_tone_summaries_by_instrument` |
| 10 | `test_song_card_guidance.py::TestCardDetailsAndHtml::test_card_html_shows_setup_and_the_four_guidance_rows` |
| 11 | `test_song_coach_handoff_browser.py::TestHandoffInBrowser::test_continue_stops_the_loop_and_back_returns_without_audio` |
| 12 | `test_song_identity_and_picker.py::TestActiveSongIdentityChanged::test_custom_to_catalog_resets_display_bpm_groove` |
| 13 | `test_song_identity_and_picker.py::TestDeferredCatalogPick::test_apply_pending_catalog_pick_before_widgets` |
| 14 | `test_song_identity_and_picker.py::TestDeferredPreviousCatalogRestore::test_apply_pending_restore_before_widgets` |
| 15 | `test_song_identity_and_picker.py::TestDisplayKeyCloudMerge::test_cloud_restore_display_key_wins_over_stale_session` |
| 16 | `test_song_identity_and_picker.py::TestFilteredCatalogSelectionIdentity::test_filter_without_active_match_uses_placeholder_not_first_result` |
| 17 | `test_song_identity_and_picker.py::TestFilteredCatalogSelectionIdentity::test_genre_filter_changes_do_not_leave_stale_dropdown_identity` |
| 18 | `test_songs_search_result_category_style.py::TestSearchResultCategoryStyle::test_renderer_keeps_one_button_with_unchanged_wiring` |
| 19 | `test_style_jam_catalog_release.py::TestStyleJamCatalogRelease::test_active_custom_cycle_each_explicit_click_wins` |
| 20 | `test_style_jam_catalog_release.py::TestStyleJamCatalogRelease::test_jam_release_clears_same_mode_sticky_dm` |
| 21 | `test_style_jam_catalog_release.py::TestStyleJamCatalogRelease::test_stale_pending_custom_does_not_clobber_active_click` |
| 22 | `test_v29k_picker_source_scenarios.py::TestV29kPickerSourceScenarios::test_scenario1_custom_toggle_after_catalog` |
| 23 | `test_v29k_picker_source_scenarios.py::TestV29kPickerSourceScenarios::test_scenario2_catalog_history_survives_custom_toggle` |
| 24 | `test_v29k_picker_source_scenarios.py::TestV29kPickerSourceScenarios::test_scenario4_custom_song_persists_across_source_toggle` |

Note `test_song_identity_and_picker.py` accounts for six of the 24 and the
three picker/jam files for another six, so roughly half cluster in catalog
picker / source-switch identity — likely one or two underlying causes rather
than twelve, if anyone picks this up.

## Two are order-dependent

Entries **1** and **2** passed in an earlier run of the same 66 files and
failed once `tests/test_holiday_genre_and_artwork.py` joined the batch and
shifted test ordering. They fail **in isolation on `ea7ddb85` as well**:

```
cd <baseline worktree>
python -m pytest -q -p no:randomly \
  tests/test_catalog_gravity_creative_upload_ownership.py \
  tests/test_catalog_restore_bpm.py
2 failed, 3 passed
```

So they are pre-existing and order-sensitive, not a side effect of the new
tests. They are worth a look on their own account: an order-dependent test
hides regressions, because whether it reports depends on what else ran.

## Two failures that WERE caused by this work, and were fixed

For completeness, the Holiday work did initially break two tests, both in
`tests/test_song_card_art.py`:

```
test_every_style_has_its_own_variation_inside_the_source_world[holiday-custom]
test_every_style_has_its_own_variation_inside_the_source_world[holiday-composition]
```

That test parametrised over every entry in `song_card_art.GENRES` and asserted
each has a `custom_<genre>.svg` and `composition_<genre>.svg`. Holiday is a
catalog repertoire genre — a Custom progression or a Composition is never "a
Holiday song" — so those two files deliberately do not exist. The test now
parametrises over `_SOURCE_STYLE_GENRES`, the list that actually decides which
variations exist, and `tests/test_holiday_genre_and_artwork.py` pins that
Holiday stays out of it. The assertion was not weakened for the other nine
genres.

## Not covered here

No browser verification has been done for the Holiday work. The shared heavy
slot (`C:\tmp\CLAUDE_HEAVY_JOB`) was held throughout 2026-12-06 and passes next
to another session, so the desktop and mobile screenshots remain outstanding.
