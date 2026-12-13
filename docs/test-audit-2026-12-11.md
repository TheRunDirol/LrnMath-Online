# Аудит 43 ошибок Desktop-тестов

Дата: 2026-12-11. Запуск: `.venv\Scripts\python.exe -m pytest tests -q --tb=short`.

Состояние: 44 failed, 129 passed. Первые 43 ниже совпадают с прежним набором; дополнительная ошибка относится к LrnMath.spec.

## Причины

1–3: устаревшие интеграционные ожидания Gemini. В HEAD уже нет `cache_button`; валидатор сообщает о несоответствии ответа раньше проверки эквивалентных вариантов; тест ожидает один вызов генерации, фактически происходит два.
4–7: устаревшие ожидания локальных XP и завершения темы. В HEAD уже действуют награда за достижение и обязательная проверенная практика до завершения темы.
8–43: блокировка тестового окружения. `UiStabilityTests.setUp` создаёт MainWindow, который вызывает OnlineClient.has_session → keyring.get_password → Windows CredRead; Windows возвращает WinError 5 до выполнения assertions. Это не доказывает работоспособность дальнейших UI проверок.

## Все 43 падения

1. `test_ai_practice_cache_session_resume_isolated_from_standard_practice` — устаревший интеграционный тест.
2. `test_choice_answers_are_computed_and_equivalent_correct_options_rejected` — устаревший интеграционный тест.
3. `test_explicit_mock_generation_runs_in_qthread_then_caches_verified_questions` — устаревший интеграционный тест.
4. `test_attempt_progress_xp_and_error_history` — устаревшее ожидание локальной БД.
5. `test_legacy_completed_topic_is_not_rewarded_again_after_reset` — устаревшее ожидание локальной БД.
6. `test_topic_reward_survives_reset_and_recompletion` — устаревшее ожидание локальной БД.
7. `test_topic_xp_is_awarded_only_once` — устаревшее ожидание локальной БД.
8. `test_assessment_contents_are_top_aligned_and_icons_are_consistent` — отказ Credential Manager до проверки UI.
9. `test_assessment_history_reopens_and_mistakes_can_be_retried_then_resolved` — отказ Credential Manager до проверки UI.
10. `test_assessment_splitter_adapts_from_windowed_to_full_width` — отказ Credential Manager до проверки UI.
11. `test_automatic_theme_resolves_system_scheme_and_preferences_are_bounded` — отказ Credential Manager до проверки UI.
12. `test_confirmation_and_result_counts_include_wrong_and_skipped` — отказ Credential Manager до проверки UI.
13. `test_every_geometry_catalog_item_renders_in_the_3d_viewport` — отказ Credential Manager до проверки UI.
14. `test_exam_cooldown_persists_when_page_is_recreated_and_is_per_discipline` — отказ Credential Manager до проверки UI.
15. `test_exam_for_underprepared_subject_is_not_fabricated` — отказ Credential Manager до проверки UI.
16. `test_exam_sampling_is_subject_scoped_unique_and_spans_available_topics` — отказ Credential Manager до проверки UI.
17. `test_exam_visual_questions_results_and_subject_specific_lock` — отказ Credential Manager до проверки UI.
18. `test_geometry_3d_tab_reacts_to_parameters_toggles_and_camera` — отказ Credential Manager до проверки UI.
19. `test_golden_widget_animation_toggles_and_viewport_controls` — отказ Credential Manager до проверки UI.
20. `test_legacy_exam_history_without_new_question_fields_remains_reviewable` — отказ Credential Manager до проверки UI.
21. `test_loading_facts_are_curated_by_subject_and_topic` — отказ Credential Manager до проверки UI.
22. `test_math_lab_canvas_and_short_memory_card_are_compact` — отказ Credential Manager до проверки UI.
23. `test_math_lab_rejects_untrusted_coordinate_input` — отказ Credential Manager до проверки UI.
24. `test_math_lab_splitters_use_wide_ratio_and_stack_on_narrow_windows` — отказ Credential Manager до проверки UI.
25. `test_matrix_viewport_is_bounded_and_zoom_changes_coordinate_limits` — отказ Credential Manager до проверки UI.
26. `test_matrix_visual_widget_uses_sliders_and_renders_expected_transform` — отказ Credential Manager до проверки UI.
27. `test_minimum_window_sizes_are_supported` — отказ Credential Manager до проверки UI.
28. `test_notes_can_be_searched_and_refreshed_repeatedly` — отказ Credential Manager до проверки UI.
29. `test_pet_profile_and_top_bar_share_xp_level_and_selected_pet` — отказ Credential Manager до проверки UI.
30. `test_practice_answers_are_deferred_persisted_and_navigation_covers_all_15` — отказ Credential Manager до проверки UI.
31. `test_practice_includes_self_check_feedback_and_explanations` — отказ Credential Manager до проверки UI.
32. `test_practice_recovery_and_repeat_make_new_attempt_without_losing_history` — отказ Credential Manager до проверки UI.
33. `test_settings_save_apply_themes_scale_animations_sound_and_local_account_state` — отказ Credential Manager до проверки UI.
34. `test_stats_can_be_refreshed_repeatedly` — отказ Credential Manager до проверки UI.
35. `test_step_solver_ui_reveals_steps_copies_answer_and_stores_history` — отказ Credential Manager до проверки UI.
36. `test_topic_navigation_has_only_primary_tabs_and_embeds_matrix_map` — отказ Credential Manager до проверки UI.
37. `test_topic_practice_stays_in_viewport_at_windowed_and_maximized_sizes` — отказ Credential Manager до проверки UI.
38. `test_unprepared_topic_has_no_practice_or_test_fallback` — отказ Credential Manager до проверки UI.
39. `test_unregistered_topic_game_is_hidden_but_fibonacci_game_remains` — отказ Credential Manager до проверки UI.
40. `test_work_area_uses_full_width_for_topics_exam_and_profile_at_1920` — отказ Credential Manager до проверки UI.
41. `test_wrong_and_skipped_practice_items_are_saved_for_targeted_review` — отказ Credential Manager до проверки UI.
42. `test_all_first_discipline_lessons_render_in_theory_page` — отказ Credential Manager до проверки UI.
43. `test_theory_renderer_displays_structured_content_and_formula_widget` — отказ Credential Manager до проверки UI.

## Дополнительно

- `test_shared_brand_icon_assets_have_expected_sizes_and_build_links`: текущий незакоммиченный `LrnMath.spec` содержит абсолютный путь к ICO, тест ожидает буквальную строку `assets/lrnmath.ico`. Изменение spec предшествовало аудиту.
- Запуск `pytest` из корня собрал тесты из `dist-onefile` и `dist-test` и дал 125 ошибок коллекции. Для проектного набора использован `pytest tests`.
- `git show HEAD` подтверждает, что `database/db.py`, `ui/ai_practice.py`, `ui/main_window.py`, `core/ai_validator.py`, `tests/test_core.py` не менялись в рабочем дереве. Последние изменения синхронизации находятся в `server/app/routes.py` и не участвуют в этих 43 tracebacks.
- Подтверждённых регрессий среди 43 нет. Код и assertions в ходе аудита не изменены.
