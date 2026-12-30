import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "assets" / "web"


class WebAssetTests(unittest.TestCase):
    def test_index_has_codex_composer_controls(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        for element_id in [
            "conversation", "composer", "mode-button", "model-speed-button",
            "stop-button", "send-button", "appearance", "run-indicator",
            "book-menu", "book-file-input", "book-directory-input", "playback-speed-menu",
        ]:
            self.assertIn(f'id="{element_id}"', html)
        self.assertNotIn('id="model-button"', html)
        self.assertNotIn('id="speed-button"', html)

    def test_locales_have_required_keys(self):
        required = [
            "mode.reading", "mode.mixed", "mode.disguise",
            "speed.low", "speed.medium", "speed.high", "speed.veryHigh", "speed.normal", "speed.fast",
            "approval.ask", "approval.auto", "approval.custom",
            "menu.model", "menu.speed", "menu.reasoning",
            "action.pause", "action.send", "placeholder",
            "thinking",
            "sample.agent.opening", "sample.user", "sample.assistant.audit", "sample.assistant.verify",
        ]
        for locale in ["zh-CN", "en-US"]:
            payload = json.loads((WEB / "locales" / f"{locale}.json").read_text(encoding="utf-8"))
            for key in required:
                self.assertIn(key, payload)
            for obsolete in ["menu.mode", "action.resume", "status.ready"]:
                self.assertNotIn(obsolete, payload)
        zh = json.loads((WEB / "locales" / "zh-CN.json").read_text(encoding="utf-8"))
        self.assertEqual(zh["approval.ask"], "\u8bf7\u6c42\u6279\u51c6")
        self.assertEqual(zh["approval.auto"], "\u66ff\u6211\u5ba1\u6279")
        self.assertEqual(zh["thinking"], "\u6b63\u5728\u601d\u8003")

    def test_model_names_are_loaded_from_stream_policy_config(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        html = (WEB / "index.html").read_text(encoding="utf-8")

        self.assertIn('const modelProfiles = ["balanced", "work-heavy", "novel-heavy", "spark"]', script)
        self.assertIn("modelDisplayNames: {}", script)
        self.assertIn("payload.streamPolicy?.modelDisplayNames", script)
        self.assertIn("function modelDisplayName(profile)", script)
        self.assertIn("function modelMenuItems()", script)
        for hardcoded_name in ["5.6 Sol", "5.6 Terra", "5.6 Luna", "GPT-5.4", "GPT-5.3-Codex-Spark"]:
            self.assertNotIn(hardcoded_name, script)
            self.assertNotIn(hardcoded_name, html)

    def test_app_js_uses_plain_text_rendering(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("innerHTML", script)
        self.assertIn("textContent", script)
        self.assertNotIn("messages: []", script)

    def test_thread_view_matches_codex_reference_structure(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        for symbol in ["function renderThinking", "thinking-row"]:
            self.assertIn(symbol, script)
        self.assertNotIn("function addPreviewCard", script)
        self.assertNotIn("preview-card", script)

    def test_initial_thread_reads_like_working_codex_context(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        zh = json.loads((WEB / "locales" / "zh-CN.json").read_text(encoding="utf-8"))
        en = json.loads((WEB / "locales" / "en-US.json").read_text(encoding="utf-8"))
        self.assertIn("sample.agent.opening", script)
        self.assertIn("initialAssistantMessageKeys", script)
        self.assertIn('addMessage("assistant", "Codex", label("sample.agent.opening"))', script)
        self.assertGreater(
            script.index('addMessage("assistant", "Codex", label("sample.agent.opening"))'),
            script.index('addMessage("user", label("role.user"), label("sample.user"))'),
        )
        self.assertIn('addMessage("assistant", "Codex", label(key))', script)
        self.assertIn("sample.assistant.audit", script)
        self.assertIn("sample.assistant.verify", script)
        combined_zh = "\n".join([zh["sample.agent.opening"], zh["sample.user"], zh["sample.assistant.audit"], zh["sample.assistant.verify"]])
        combined_en = "\n".join([en["sample.agent.opening"], en["sample.user"], en["sample.assistant.audit"], en["sample.assistant.verify"]])
        self.assertIn("库存补货规则引擎", combined_zh)
        self.assertIn("stock_min", combined_zh)
        self.assertIn("inventory replenishment rules engine", combined_en)
        for forbidden in ["本地服务", "书籍", "播放", "Flask", "/api/stream", "插件", "小说"]:
            self.assertNotIn(forbidden, combined_zh)
        for forbidden in ["local service", "book", "playback", "Flask", "/api/stream", "plugin", "reader"]:
            self.assertNotIn(forbidden, combined_en)

    def test_composer_footer_stays_single_row_on_narrow_sidebar(self):
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn("flex-wrap: nowrap", css)
        self.assertNotIn("flex-direction: column", css)

    def test_composer_controls_match_codex_running_state(self):
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        script = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn("send-button playing", script)
        self.assertIn("run-indicator", css)
        self.assertIn("appearance", css)
        self.assertNotIn("preview-card", css)
        self.assertIn("send-button.playing", css)



    def test_hidden_controls_stay_hidden_when_button_display_is_flex(self):
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn("[hidden]", css)
        self.assertIn("display: none !important", css)
    def test_composer_initial_height_matches_codex_compact_input(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn('rows="1"', html)
        self.assertIn("height: 44px;", css)
        self.assertIn("min-height: 44px;", css)
    def test_codex_scrollbar_and_controls_use_drawn_icons(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        script = (WEB / "app.js").read_text(encoding="utf-8")
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn("scrollbar-width: thin", css)
        self.assertIn(".conversation::-webkit-scrollbar", css)
        for icon_class in ["icon-plus", "icon-hand", "icon-shield", "icon-gear", "icon-bolt", "icon-send-arrow"]:
            self.assertIn(icon_class, css)
        self.assertIn("function makeIcon", script)
        self.assertIn("setControlButton(elements.modeButton, modeTriggerIcon()", script)
        self.assertNotIn("setControlButton(elements.modeButton, \"icon-approval\"", script)
        self.assertNotIn(">+</button>", html)
        self.assertNotIn("&#8593;", html)

    def test_menus_use_more_solid_codex_popover_background(self):
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn("--menu-bg: rgba(252, 252, 252, 0.92);", css)
        self.assertIn("--menu-bg: rgba(43, 43, 43, 0.92);", css)
        self.assertNotIn("--menu-bg: rgba(252, 252, 252, 0.78);", css)
        self.assertNotIn("--menu-bg: rgba(43, 43, 43, 0.78);", css)

    def test_send_arrow_uses_centered_codex_uparrow_shape(self):
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn(".icon-send-arrow::before", css)
        self.assertIn(".icon-send-arrow::after", css)
        arrow_stem = css.split(".icon-send-arrow::before {", 1)[1].split("}", 1)[0]
        arrow_head = css.split(".icon-send-arrow::after {", 1)[1].split("}", 1)[0]
        self.assertIn("left: 50%;", arrow_stem)
        self.assertIn("transform: translateX(-50%);", arrow_stem)
        self.assertIn("left: 50%;", arrow_head)
        self.assertIn("transform: translateX(-50%) rotate(45deg);", arrow_head)
        self.assertIn("border-top: 2px solid currentColor;", arrow_head)
        self.assertIn("border-left: 2px solid currentColor;", arrow_head)
    def test_codex_font_scale_is_adjustable(self):
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn("--body-size: 14px;", css)
        self.assertIn("font-size: 10px;", css)
        self.assertIn("font-size: 12px;", css)
        self.assertIn("font: 13px/1.5 -apple-system", css)

    def test_model_speed_control_is_single_combined_popover(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        script = (WEB / "app.js").read_text(encoding="utf-8")
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn('id="model-speed-button"', html)
        self.assertNotIn('id="model-button"', html)
        self.assertNotIn('id="speed-button"', html)
        self.assertIn("elements.modelSpeedButton = $(\"model-speed-button\")", script)
        self.assertIn("elements.playbackSpeedMenu = $(\"playback-speed-menu\")", script)
        self.assertIn("function toggleModelSpeedMenu", script)
        self.assertIn("elements.modelSpeedButton.addEventListener(\"click\", toggleModelSpeedMenu)", script)
        self.assertIn("function reasoningTriggerLabel", script)
        self.assertIn("function setModelSpeedButton", script)
        self.assertIn("model-version-label", script)
        self.assertIn("reasoning-trigger-label", script)
        self.assertNotIn("toggleMenu(elements.modelMenu, elements.modelButton)", script)
        self.assertNotIn("elements.modelButton", script)
        self.assertNotIn("elements.speedButton", script)
        self.assertIn(".model-speed-menu-wrap", css)
        self.assertIn(".model-speed-button", css)
        self.assertIn(".model-version-label", css)
        self.assertIn("color: var(--text);", css)
        self.assertNotIn(".model-button", css)
        self.assertNotIn(".speed-button", css)

    def test_add_button_opens_book_library_popover(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        script = (WEB / "app.js").read_text(encoding="utf-8")
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn('id="book-menu"', html)
        self.assertIn('id="book-file-input"', html)
        self.assertIn('id="book-directory-input"', html)
        self.assertIn('type="file"', html)
        self.assertIn("webkitdirectory", html)
        self.assertIn("accept=\".txt,.md,.jsonl,.epub,.mobi\"", html)
        self.assertIn("elements.bookMenu = $(\"book-menu\")", script)
        self.assertIn("elements.bookFileInput = $(\"book-file-input\")", script)
        self.assertIn("elements.bookDirectoryInput = $(\"book-directory-input\")", script)
        self.assertIn("elements.addButton.addEventListener(\"click\", toggleBookMenu)", script)
        self.assertIn("function renderBookMenu", script)
        self.assertIn("function toggleBookMenu", script)
        self.assertIn("book-menu", css)
        self.assertIn("book-list", css)

    def test_book_library_path_can_be_copied_with_feedback(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        zh = json.loads((WEB / "locales" / "zh-CN.json").read_text(encoding="utf-8"))
        en = json.loads((WEB / "locales" / "en-US.json").read_text(encoding="utf-8"))
        self.assertIn("book.copyPath", zh)
        self.assertIn("book.copied", zh)
        self.assertIn("book.copyPath", en)
        self.assertIn("book.copied", en)
        self.assertIn("function createBookLibraryPathButton", script)
        self.assertIn("path.type = \"button\"", script)
        self.assertIn("bindDeliberateActivation(path, copyBookLibraryPath)", script)
        self.assertIn("async function copyBookLibraryPath", script)
        self.assertIn("navigator.clipboard.writeText", script)
        self.assertIn("function fallbackCopyText", script)
        self.assertIn("book-copy-feedback", script)
        self.assertIn("book-library-path", css)
        self.assertIn("book-copy-feedback", css)

    def test_book_popover_calls_scan_import_and_switch_book_apis(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        for symbol in [
            "async function loadBooks",
            "async function scanBooks",
            "async function importBooksFromInput",
            "async function switchBook",
            "renderBookList",
            "\"/api/books\"",
            "\"/api/books/scan\"",
            "\"/api/books/import\"",
            "\"/api/player/switch-book\"",
            "FormData",
            "book-progress",
        ]:
            self.assertIn(symbol, script)

    def test_book_rows_render_integrated_progress_meter(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn("function bookProgressPercent", script)
        self.assertIn("book-progress-percent", script)
        self.assertIn("await loadBooks();", script)
        self.assertIn("const isActive = book.id === state.currentBookId", script)
        self.assertIn("if (isActive) {", script)
        self.assertIn("button.style.setProperty(\"--book-progress-width\"", script)
        self.assertIn("button.append(main, percent);", script)
        self.assertNotIn("button.append(percent);", script)
        self.assertIn(".book-row.active", css)
        self.assertIn(".menu-item.book-row.active", css)
        self.assertIn(".book-row::before", css)
        self.assertIn(".book-row.active::before", css)
        self.assertIn("inset: 0 auto 0 0;", css)
        self.assertIn("background: var(--book-selected);", css)
        self.assertIn("background: var(--book-progress-active);", css)
        self.assertIn(".book-progress-percent", css)
        self.assertIn("width: var(--book-progress-width, 0%);", css)
        self.assertNotIn("book-progress-track", script)
        self.assertNotIn("book-progress-fill", script)
        self.assertNotIn(".book-progress-track", css)
        self.assertNotIn(".book-progress-fill", css)
        self.assertNotIn("color-mix(in srgb, var(--blue) 28%", css)
        self.assertNotIn("color-mix(in srgb, var(--blue) 38%", css)

    def test_book_menu_scrolls_and_filters_by_name(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        zh = json.loads((WEB / "locales" / "zh-CN.json").read_text(encoding="utf-8"))
        en = json.loads((WEB / "locales" / "en-US.json").read_text(encoding="utf-8"))
        self.assertIn("bookSearchQuery", script)
        self.assertIn("function filteredBooks", script)
        self.assertIn("function createBookSearchInput", script)
        self.assertIn("book-search-input", script)
        self.assertIn("book-list-scroll", script)
        self.assertIn("state.bookSearchQuery = input.value", script)
        self.assertIn("renderBookList(listContainer)", script)
        book_menu_block = script.split("function renderBookMenu()", 1)[1].split("function createBookLibraryPathButton", 1)[0]
        self.assertIn("menu.append(createBookSearchInput());", book_menu_block)
        self.assertIn("menu.append(listContainer);", book_menu_block)
        self.assertLess(
            book_menu_block.index("menu.append(createBookSearchInput());"),
            book_menu_block.index("menu.append(listContainer);"),
        )
        self.assertNotIn("function createBookSearchDivider", script)
        self.assertIn("book.search.placeholder", zh)
        self.assertIn("book.search.placeholder", en)
        self.assertIn(".book-list-scroll", css)
        self.assertIn("max-height: min(260px, 38dvh);", css)
        self.assertIn("overflow-y: auto;", css)
        self.assertIn(".book-search-input", css)
        search_rule = css.split(".book-search-input {", 1)[1].split("}", 1)[0]
        self.assertIn("background: transparent;", search_rule)
        self.assertNotIn("background: var(--menu-active);", search_rule)
        self.assertNotIn(".book-search-input:focus", css)
        self.assertNotIn(".book-search-divider", css)

    def test_speed_menu_matches_codex_reasoning_popover_structure(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn("function renderReasoningMenu", script)
        self.assertIn("function renderPlaybackSpeedMenu", script)
        self.assertIn("function modelFullLabel", script)
        self.assertIn("appendSubmenuRow(menu, modelFullLabel()", script)
        self.assertIn("speedRow.dataset.flyout = \"speed\"", script)
        self.assertIn("menu.reasoning", script)
        self.assertIn("menu-divider", script)
        self.assertIn("menu-subitem", script)
        self.assertIn("function makeRightChevron", script)
        self.assertIn(".menu-divider", css)
        self.assertIn(".menu-subitem", css)
        self.assertIn(".button-chevron.right", css)

    def test_playback_speed_lives_in_speed_flyout_not_reasoning_choices(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        reasoning_block = script.split("function renderReasoningMenu", 1)[1].split("function renderPlaybackSpeedMenu", 1)[0]
        speed_flyout_block = script.split("function renderPlaybackSpeedMenu", 1)[1].split("function renderApprovalMenu", 1)[0]

        self.assertNotIn("for (const item of speeds)", reasoning_block)
        self.assertIn("for (const item of reasoningLevels)", reasoning_block)
        self.assertIn("for (const item of speeds)", speed_flyout_block)
        self.assertIn("appendMenuChoice(menu, item, state.speed, onChooseSpeed)", speed_flyout_block)
        self.assertIn("speedRow.addEventListener(\"pointerenter\", schedulePlaybackSpeedFlyoutOpen)", reasoning_block)
        self.assertIn("bindDeliberateActivation(speedRow, openPlaybackSpeedFlyout)", reasoning_block)

    def test_combined_trigger_shows_reasoning_instead_of_display_speed(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        block = script.split("function setModelSpeedButton()", 1)[1].split("function renderStaticIcons", 1)[0]
        self.assertIn("reasoningTriggerLabel()", block)
        self.assertNotIn("speedTriggerLabel()", block)
        self.assertIn("function reasoningTriggerLabel()", script)

    def test_menu_activation_requires_a_complete_stationary_press(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn("function bindDeliberateActivation", script)
        self.assertIn('element.addEventListener("pointerdown"', script)
        self.assertIn('element.addEventListener("pointermove"', script)
        self.assertIn('element.addEventListener("pointercancel"', script)
        self.assertIn("Math.hypot", script)
        self.assertIn("distance > 6", script)
        self.assertIn("event.detail === 0", script)
        self.assertIn("bindDeliberateActivation(button", script)
        self.assertIn("bindDeliberateActivation(modelRow, openModelFlyout)", script)
        self.assertIn("bindDeliberateActivation(speedRow, openPlaybackSpeedFlyout)", script)

    def test_flyout_focus_only_opens_for_keyboard_focus(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn("function openFlyoutOnKeyboardFocus", script)
        self.assertIn('event.currentTarget.matches(":focus-visible")', script)
        self.assertIn("openFlyoutOnKeyboardFocus(event, openModelFlyout)", script)
        self.assertIn("openFlyoutOnKeyboardFocus(event, openPlaybackSpeedFlyout)", script)
        self.assertNotIn('modelRow.addEventListener("focus", openModelFlyout)', script)
        self.assertNotIn('speedRow.addEventListener("focus", openPlaybackSpeedFlyout)', script)

    def test_presentation_speed_only_has_normal_and_fast(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        speeds_block = script.split("const speeds = [", 1)[1].split("];", 1)[0]

        self.assertIn('["normal", "speed.normal"]', speeds_block)
        self.assertIn('["fast", "speed.fast"]', speeds_block)
        self.assertNotIn('["low",', speeds_block)
        self.assertNotIn('["medium",', speeds_block)
        self.assertNotIn('["high",', speeds_block)
        self.assertNotIn('["very-high",', speeds_block)

    def test_model_menu_opens_as_right_flyout_without_closing_reasoning_menu(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn("function openModelFlyout", script)
        self.assertIn("elements.speedMenu.hidden = false", script)
        self.assertIn("elements.modelMenu.hidden = false", script)
        self.assertIn("modelRow.dataset.flyout = \"model\"", script)
        self.assertIn("modelRow.addEventListener(\"pointerenter\", scheduleModelFlyoutOpen)", script)
        self.assertIn("openFlyoutOnKeyboardFocus(event, openModelFlyout)", script)
        self.assertIn("bindDeliberateActivation(modelRow, openModelFlyout)", script)
        self.assertNotIn("modelRow.addEventListener(\"mouseenter\", openModelFlyout)", script)
        self.assertNotIn("modelRow.addEventListener(\"mouseover\", openModelFlyout)", script)
        self.assertNotIn("closeMenus();\n    elements.modelMenu.hidden = false", script)
        self.assertIn("border: 0;", css)
        self.assertIn("background: var(--menu-bg);", css)
        self.assertIn("backdrop-filter: blur(24px) saturate(1.25);", css)
        self.assertIn("#model-menu,", css)
        self.assertIn("#playback-speed-menu", css)
        self.assertIn("function positionModelFlyout", script)
        self.assertIn("positionModelFlyout(modelRow)", script)
        self.assertIn("function mountMenuPortal", script)
        self.assertIn("function restoreMenuPortal", script)
        self.assertIn("document.body.append(menu)", script)
        self.assertIn("mountMenuPortal(elements.speedMenu)", script)
        self.assertIn("function positionFlyoutMenu(menu, row)", script)
        self.assertIn("mountMenuPortal(menu)", script)
        self.assertIn("positionFlyoutMenu(elements.modelMenu", script)
        self.assertIn("positionFlyoutMenu(elements.playbackSpeedMenu", script)
        self.assertIn('menu.style.position = "fixed"', script)
        self.assertIn('menu.style.left = `${left}px`', script)
        self.assertIn('menu.style.top = `${top}px`', script)
        self.assertIn(".menu.menu-portal", css)
        self.assertIn("position: fixed;", css)

    def test_model_flyout_closes_when_pointer_leaves_submenu_area(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn("modelFlyoutCloseTimer", script)
        self.assertIn("modelFlyoutOpenTimer", script)
        self.assertIn("const modelFlyoutOpenDelayMs = 420", script)
        self.assertIn("const flyoutCloseDelayMs = 260", script)
        self.assertEqual(script.count("window.setTimeout(closeModelFlyout, flyoutCloseDelayMs)"), 1)
        self.assertEqual(script.count("window.setTimeout(closePlaybackSpeedFlyout, flyoutCloseDelayMs)"), 1)
        self.assertIn("function cancelModelFlyoutOpen", script)
        self.assertIn("function cancelModelFlyoutClose", script)
        self.assertIn("function scheduleModelFlyoutOpen", script)
        self.assertIn("function scheduleModelFlyoutClose", script)
        self.assertIn("function closeModelFlyout", script)
        self.assertIn("function schedulePlaybackSpeedFlyoutOpen", script)
        self.assertIn("function schedulePlaybackSpeedFlyoutClose", script)
        self.assertIn("function closePlaybackSpeedFlyout", script)
        self.assertIn("function maybeCloseModelFlyoutOnPointerMove", script)
        self.assertIn("function isPointInsideElement", script)
        self.assertIn("insideModelRow", script)
        self.assertIn("insideSpeedRow", script)
        self.assertIn("const insideFlyoutRow = insideModelRow || insideSpeedRow", script)
        self.assertNotIn("insideSpeedMenu", script)
        self.assertIn("elements.modelMenu.hidden = true", script)
        self.assertIn("elements.playbackSpeedMenu.hidden = true", script)
        self.assertIn("restoreMenuPortal(elements.modelMenu)", script)
        self.assertIn("restoreMenuPortal(elements.playbackSpeedMenu)", script)
        self.assertIn("modelRow.addEventListener(\"pointerleave\", scheduleModelFlyoutClose)", script)
        self.assertIn("speedRow.addEventListener(\"pointerleave\", schedulePlaybackSpeedFlyoutClose)", script)
        self.assertIn("elements.speedMenu.addEventListener(\"pointerleave\", scheduleFlyoutClose)", script)
        self.assertIn("elements.modelMenu.addEventListener(\"pointerleave\", scheduleModelFlyoutClose)", script)
        self.assertIn("elements.modelMenu.addEventListener(\"pointerenter\", cancelModelFlyoutClose)", script)
        self.assertIn("elements.playbackSpeedMenu.addEventListener(\"pointerenter\", cancelPlaybackSpeedFlyoutClose)", script)
        self.assertIn("cancelModelFlyoutOpen();", script)
        self.assertIn("cancelPlaybackSpeedFlyoutOpen();", script)
        self.assertIn("document.addEventListener(\"pointermove\", maybeCloseModelFlyoutOnPointerMove)", script)

    def test_switching_flyout_rows_keeps_current_menu_until_replacement_opens(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        model_schedule = script.split("function scheduleModelFlyoutOpen", 1)[1].split(
            "function scheduleModelFlyoutClose", 1
        )[0]
        speed_schedule = script.split("function schedulePlaybackSpeedFlyoutOpen", 1)[1].split(
            "function schedulePlaybackSpeedFlyoutClose", 1
        )[0]

        self.assertIn("cancelPlaybackSpeedFlyoutClose();", model_schedule)
        self.assertNotIn("closePlaybackSpeedFlyout();", model_schedule)
        self.assertIn("cancelModelFlyoutClose();", speed_schedule)
        self.assertNotIn("closeModelFlyout();", speed_schedule)

    def test_zoom_keeps_model_flyout_inside_viewport(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn("function clamp", script)
        self.assertIn("window.innerWidth - modelRect.width - viewportPadding", script)
        self.assertIn("window.innerHeight - modelRect.height - viewportPadding", script)
        self.assertIn("rowRect.left - modelRect.width", script)
        self.assertIn("rowRect.right + modelRect.width <= window.innerWidth - viewportPadding", script)
        self.assertIn("max-height: calc(100dvh - 16px);", css)
        self.assertIn("overflow-y: auto;", css)

    def test_mode_menu_matches_codex_approval_popover_structure(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn("function renderApprovalMenu", script)
        self.assertIn("approvalMenuItems", script)
        self.assertIn("approval.title", script)
        self.assertIn("approval.learnMore", script)
        self.assertIn("approval.ask.description", script)
        self.assertIn("approval.auto.description", script)
        self.assertIn("approval.custom.description", script)
        self.assertIn("appendApprovalMenuItem", script)
        self.assertIn("function modeTriggerIcon", script)
        self.assertIn("icon-hand", script)
        self.assertIn("icon-shield", script)
        self.assertIn("icon-gear", script)
        self.assertIn("menu-help-link", script)
        self.assertIn("menu-item-description", script)
        self.assertIn("menu-item-icon", script)
        self.assertIn(".approval-menu", css)
        self.assertIn(".menu-help-link", css)
        self.assertIn(".menu-item-description", css)
        self.assertIn(".icon-shield::after", css)
        self.assertIn("border-right: 1.4px solid currentColor;", css)
        self.assertIn("border-bottom: 1.4px solid currentColor;", css)

    def test_assistant_messages_do_not_render_codex_title(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn('if (role === "system")', script)
        self.assertIn("node.append(meta);", script)
        self.assertIn("node.append(body);", script)
        self.assertNotIn("node.append(meta, body)", script)

    def test_book_messages_render_as_code_blocks_for_readability(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn("source: item.source || \"work\"", script)
        self.assertIn("function createMessageBody", script)
        self.assertIn("function bookMessageClass", script)
        self.assertIn('document.createElement("pre")', script)
        self.assertIn('document.createElement("code")', script)
        self.assertIn('state.speed === "fast"', script)
        self.assertIn("function applyBookPresentationMode", script)
        self.assertIn('document.querySelectorAll(".book-block")', script)
        self.assertIn("book-code-block", script)
        self.assertIn("book-plain-block", script)
        self.assertIn('addMessage("assistant", item.title || "Codex", item.text, item.source)', script)
        self.assertIn("--book-code-bg:", css)
        self.assertIn("--book-code-border:", css)
        self.assertIn(".message-body.book-block", css)
        self.assertIn(".message-body.book-code-block", css)
        self.assertIn(".message-body.book-plain-block", css)
        self.assertIn(".message-body.book-code-block code", css)
        self.assertIn("font-size: var(--body-size);", css)
        self.assertIn("line-height: 1.65;", css)

    def test_right_chevron_uses_centered_pseudo_element(self):
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn(".button-chevron::before", css)
        base_rule = css.split(".button-chevron {", 1)[1].split("}", 1)[0]
        self.assertIn("border: 0;", base_rule)
        self.assertIn("transform: none;", base_rule)
        self.assertIn(".button-chevron.right::before", css)
        right_rule = css.split(".button-chevron.right {", 1)[1].split("}", 1)[0]
        self.assertIn("border: 0;", right_rule)
        self.assertIn("transform: none;", right_rule)
    def test_empty_composer_disables_send_button_until_typing(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn("function updatePrimaryActionAvailability", script)
        self.assertIn("elements.input.addEventListener(\"input\", updatePrimaryActionAvailability)", script)
        self.assertIn("elements.sendButton.disabled = !state.playing && elements.input.value.trim().length === 0", script)
        self.assertIn(".send-button:disabled", css)

    def test_zoom_responsive_layout_uses_dynamic_viewport_and_clamped_spacing(self):
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn("height: 100dvh;", css)
        self.assertIn("max-width: min(980px, 100vw);", css)
        self.assertIn("padding: clamp(10px, 4vw, 26px) clamp(12px, 4vw, 24px) clamp(10px, 3vh, 18px);", css)
        self.assertIn("max-height: min(120px, 28dvh);", css)

    def test_zoom_compact_breakpoints_protect_composer_controls(self):
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn("@media (max-width: 380px)", css)
        self.assertIn(".run-indicator.active", css)
        self.assertIn(".pill-button .button-label {\n    display: none;", css)
        self.assertIn("@media (max-height: 520px)", css)
        self.assertIn("height: 38px;", css)
    def test_thread_scroll_container_is_viewport_bounded(self):
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn("html,", css)
        self.assertIn("height: 100%;", css)
        self.assertIn(".app-shell {\n  height: 100vh;", css)
        self.assertIn("overflow: hidden;", css)
        self.assertIn("overflow-y: auto;", css)
        self.assertIn("min-height: 0;", css)
    def test_playback_stream_auto_scrolls_to_bottom(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        for symbol in ["function startPlaybackLoop", "function stopPlaybackLoop", "function scheduleAutoScroll", "function scrollToBottom", "setTimeout"]:
            self.assertIn(symbol, script)
        self.assertIn("elements.conversation.scrollTop = elements.conversation.scrollHeight", script)

    def test_shutdown_phrase_uses_the_normal_send_path_to_stop_the_local_service(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        primary_action = script.split("async function primaryAction()", 1)[1].split("function isShutdownCommand", 1)[0]
        send_or_resume = script.split("async function sendOrResume()", 1)[1].split("function updatePrimaryActionAvailability", 1)[0]
        shutdown = script.split("async function shutdownService", 1)[1].split("async function sendOrResume()", 1)[0]

        self.assertIn('text === "不摸了"', script)
        self.assertIn('text.toLowerCase() === "loaf stop"', script)
        self.assertNotIn("isShutdownCommand", primary_action)
        self.assertIn("if (isShutdownCommand(text))", send_or_resume)
        self.assertIn("await shutdownService(text);", send_or_resume)
        self.assertIn('fetch("/api/shutdown", { method: "POST" })', shutdown)
        self.assertIn('addMessage("user", label("role.user"), text)', shutdown)
        self.assertIn('addMessage("assistant", "Codex", label("shutdown.done"))', shutdown)
        self.assertIn("cancelActiveMessageAnimation();", shutdown)
        self.assertIn("disableComposerAfterShutdown();", shutdown)

    def test_assistant_messages_use_typewriter_animation(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn("function typewriterCharsPerSecond()", script)
        self.assertIn("function setMessageText", script)
        self.assertIn("function shouldAnimateMessageText", script)
        self.assertIn("function animateMessageText", script)
        self.assertIn('role === "assistant"', script)
        self.assertIn('window.matchMedia("(prefers-reduced-motion: reduce)")', script)
        self.assertIn("function renderTypingFrame", script)
        self.assertIn("const stableText = text.slice(0, latestIndex);", script)
        self.assertIn("const latest = document.createElement(\"span\");", script)
        self.assertIn("latest.className = \"typing-latest-char\";", script)
        self.assertIn("latest.textContent = text[latestIndex];", script)
        self.assertIn("target.replaceChildren(document.createTextNode(stableText), latest);", script)
        self.assertIn("target.textContent = finalText;", script)
        self.assertIn("finish(text);", script)
        self.assertIn("window.requestAnimationFrame(step)", script)
        self.assertIn("scheduleAutoScroll();", script)
        self.assertIn('target.classList.add("typing-text")', script)
        self.assertIn("setMessageText(code, role, text)", script)
        self.assertIn("setMessageText(body, role, text)", script)
        self.assertIn("messageAnimationQueue = Promise.resolve();", script)
        self.assertIn("messageAnimationQueue.then(() => animateMessageText(target, normalizedText))", script)
        self.assertIn("messageAnimationQueue = animationDone.catch(() => {});", script)
        self.assertIn("return animationDone;", script)
        self.assertIn("return new Promise((resolve) => {", script)
        self.assertIn("resolve();", script)
        self.assertIn(".typing-text::after", css)
        self.assertIn(".typing-latest-char {", css)
        latest_rule = css.split(".typing-latest-char {", 1)[1].split("}", 1)[0]
        self.assertIn("color: var(--typing-base);", latest_rule)
        self.assertIn("typing-latest-char-reveal 180ms ease-out both", latest_rule)
        self.assertIn("@keyframes typing-latest-char-reveal", css)
        self.assertIn("@keyframes typing-caret", css)

    def test_plain_book_matches_conversation(self):
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertNotIn("--book-divider:", css)
        plain = css.split(".message-body.book-plain-block {", 1)[1].split("}", 1)[0]
        self.assertIn("font: inherit;", plain)
        self.assertNotIn("border", plain)
        latest = css.split(".typing-latest-char {", 1)[1].split("}", 1)[0]
        self.assertIn("typing-latest-char-reveal 180ms ease-out both", latest)
        self.assertIn("@keyframes typing-latest-char-reveal", css)
        self.assertNotIn("infinite", latest)

    def test_playback_waits_for_current_message_animation_before_next_tick(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        add_message = script.split("function addMessage", 1)[1].split("function createMessageBody", 1)[0]
        tick_stream = script.split("async function tickStream()", 1)[1].split("async function pause()", 1)[0]

        self.assertIn("return body.animationDone || Promise.resolve();", add_message)
        self.assertIn('await addMessage("assistant", item.title || "Codex", item.text, item.source);', tick_stream)
        self.assertLess(
            tick_stream.index('await addMessage("assistant", item.title || "Codex", item.text, item.source);'),
            tick_stream.index("schedulePlaybackTick(nextDelay);"),
        )
        self.assertNotIn('\n      addMessage("assistant", item.title || "Codex", item.text, item.source);', tick_stream)

    def test_pause_freezes_the_active_typewriter_animation(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        animate_message = script.split("function animateMessageText", 1)[1].split("function renderTypingFrame", 1)[0]
        pause_block = script.split("async function pause()", 1)[1].split("async function primaryAction()", 1)[0]

        self.assertIn("let activeMessageAnimation = null;", script)
        self.assertIn("function cancelActiveMessageAnimation", script)
        self.assertIn("activeMessageAnimation?.cancel();", script)
        self.assertIn("activeMessageAnimation = { target, cancel", animate_message)
        self.assertIn("if (settled) return;", animate_message)
        self.assertIn('target.classList.remove("typing-text");', animate_message)
        self.assertIn("target.textContent = finalText;", animate_message)
        self.assertIn("cancelActiveMessageAnimation();", pause_block)
        self.assertLess(
            pause_block.index("state.playing = false;"),
            pause_block.index("cancelActiveMessageAnimation();"),
        )
        self.assertLess(
            pause_block.index("cancelActiveMessageAnimation();"),
            pause_block.index("updatePlayingControls();"),
        )

    def test_thinking_row_uses_scanning_highlight_animation(self):
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        thinking_rule = css.split(".thinking-row {", 1)[1].split("}", 1)[0]
        self.assertIn("background: linear-gradient(90deg", thinking_rule)
        self.assertIn("background-clip: text;", thinking_rule)
        self.assertIn("animation: thinking-scan", thinking_rule)
        self.assertIn("@keyframes thinking-scan", css)
        self.assertIn("background-position", css)
        reduced_motion = css.split("@media (prefers-reduced-motion: reduce)", 1)[1]
        self.assertIn("animation: none;", reduced_motion)
        self.assertIn("background: none;", reduced_motion)

    def test_reasoning_controls_configured_playback_delay(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn("function reasoningDelayMs", script)
        self.assertIn("state.streamPolicy.reasoningDelayMs[state.reasoningLevel]", script)
        self.assertIn('if (source === "book") return Math.round(baseDelay * 1.25);', script)
        self.assertIn("return Math.round(baseDelay * 0.9);", script)
        self.assertNotIn('if (state.speed === "low")', script)
        self.assertNotIn('if (state.speed === "high")', script)
        self.assertNotIn("window.setInterval(tickStream", script)

    def test_reasoning_level_links_typewriter_and_wait_speed(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn("function typewriterCharsPerSecond()", script)
        self.assertIn(
            "state.streamPolicy.typewriterCharsPerSecond[state.reasoningLevel]",
            script,
        )
        self.assertIn(
            "state.streamPolicy.typewriterCharsPerSecond = payload.streamPolicy.typewriterCharsPerSecond",
            script,
        )
        animate = script.split("function animateMessageText", 1)[1].split("function renderTypingFrame", 1)[0]
        self.assertIn("const charsPerSecond = typewriterCharsPerSecond();", animate)
        self.assertIn("* charsPerSecond", animate)
        self.assertNotIn("typewriterCharsPerSecond = 96", script)

    def test_model_change_refreshes_next_item_without_interrupting_current_animation(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        render_menus = script.split("function renderMenus()", 1)[1].split("function rememberMenuHome", 1)[0]
        tick_stream = script.split("async function tickStream()", 1)[1].split("async function pause()", 1)[0]

        self.assertIn("state.settingsRefreshPending = true;", render_menus)
        self.assertIn("scheduleSettingsRefresh();", render_menus)
        self.assertIn("state.settingsRefreshPending ? 0 : playbackDelayMs(item.source)", tick_stream)
        self.assertIn("state.settingsRefreshPending = false;", tick_stream)
        self.assertLess(
            tick_stream.index('await addMessage("assistant", item.title || "Codex", item.text, item.source);'),
            tick_stream.index("state.settingsRefreshPending ? 0 : playbackDelayMs(item.source)"),
        )

    def test_reasoning_change_stays_frontend_only(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        render_menus = script.split("function renderMenus()", 1)[1].split("function rememberMenuHome", 1)[0]
        reasoning_handler = render_menus.split("renderReasoningMenu", 1)[1]

        self.assertIn("state.reasoningLevel = value;", reasoning_handler)
        self.assertIn("reschedulePlaybackForReasoning();", reasoning_handler)
        self.assertNotIn("savePlayerSettings", reasoning_handler)

    def test_failed_setting_save_reverts_optimistic_model_and_speed_state(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        render_menus = script.split("function renderMenus()", 1)[1].split("function rememberMenuHome", 1)[0]
        save_settings = script.split("async function savePlayerSettings", 1)[1].split("function addMessage", 1)[0]

        self.assertIn("const previousModelProfile = state.modelProfile;", render_menus)
        self.assertIn("const modelSaved = await savePlayerSettings({ modelProfile: value });", render_menus)
        self.assertIn("state.modelProfile = previousModelProfile;", render_menus)
        self.assertIn("const previousSpeed = state.speed;", render_menus)
        self.assertIn("const speedSaved = await savePlayerSettings({ speed: value });", render_menus)
        self.assertIn("state.speed = previousSpeed;", render_menus)
        self.assertIn("return true;", save_settings)
        self.assertIn("return false;", save_settings)

    def test_playback_stream_fetches_one_backend_item_per_tick(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn("streamRequestPending", script)
        self.assertIn('fetch("/api/stream/next", { method: "POST" })', script)
        self.assertIn("payload.playing === false", script)
        self.assertIn("state.streamRequestPending = true", script)
        self.assertIn("state.streamRequestPending = false", script)
        send_or_resume = script.split("async function sendOrResume()", 1)[1].split("function updatePrimaryActionAvailability", 1)[0]
        self.assertNotIn("await loadStreamItems();", send_or_resume)
        self.assertIn('const response = await fetch("/api/player/play"', send_or_resume)

    def test_initial_page_load_forces_player_stopped_until_user_sends(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        init_block = script.split("async function init()", 1)[1].split("function bindElements", 1)[0]
        refresh_status = script.split("async function refreshStatus(", 1)[1].split("async function savePlayerSettings", 1)[0]
        self.assertIn("await pausePlaybackOnInitialLoad();", init_block)
        self.assertIn("await refreshStatus({ allowPlaying: false });", init_block)
        self.assertIn("async function pausePlaybackOnInitialLoad()", script)
        self.assertIn('fetch("/api/player/pause", { method: "POST" })', script)
        self.assertIn("state.playing = false", script)
        self.assertIn("stopPlaybackLoop();", script)
        self.assertIn("allowPlaying && Boolean(payload.playing)", refresh_status)

    def test_theme_follows_browser_without_stale_local_override(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        markup = (WEB / "index.html").read_text(encoding="utf-8")

        self.assertIn('data-theme="auto"', markup)
        self.assertNotIn("codex-loaf-theme", script)
        self.assertNotIn("applyTheme", script)
        self.assertIn('const response = await fetch("/api/player/play"', script)

    def test_mode_trigger_uses_codex_approval_label(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn("function modeTriggerLabel", script)
        self.assertIn("function modeTriggerIcon", script)
        self.assertIn("setControlButton(elements.modeButton, modeTriggerIcon(), modeTriggerLabel(), true)", script)

    def test_status_refresh_resyncs_control_labels(self):
        script = (WEB / "app.js").read_text(encoding="utf-8")
        refresh_status = script.split("async function refreshStatus(", 1)[1].split("async function savePlayerSettings", 1)[0]
        self.assertIn("renderMenus();", refresh_status)

    def test_summary_sidebar_disguises_chapter_navigation(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        script = (WEB / "app.js").read_text(encoding="utf-8")
        for element_id in [
            "summary-panel", "sidebar-open-button", "summary-filter-button",
            "summary-close-button", "summary-current-item", "summary-add-button",
            "summary-search-input", "summary-sources", "summary-status",
        ]:
            self.assertIn(f'id="{element_id}"', html)
        self.assertIn(".summary-panel", css)
        self.assertIn(".workspace", css)
        self.assertIn('"/api/player/switch-chapter"', script)
        self.assertIn("async function switchChapter", script)
        self.assertIn("function renderSummarySidebar", script)
        self.assertIn("function renderSummarySources", script)
        zh = json.loads((WEB / "locales" / "zh-CN.json").read_text(encoding="utf-8"))
        en = json.loads((WEB / "locales" / "en-US.json").read_text(encoding="utf-8"))
        required_keys = [
            "sidebar.title", "sidebar.open", "sidebar.close",
            "sidebar.filterHideEmpty", "sidebar.filterShowAll",
            "sidebar.section.current", "sidebar.section.sources",
            "sidebar.addSource", "sidebar.current.empty",
            "sidebar.sources.empty", "sidebar.search.placeholder",
            "sidebar.search.empty", "sidebar.viewAll",
            "sidebar.showLess", "sidebar.loadMore", "sidebar.switched",
        ]
        for key in required_keys:
            self.assertIn(key, zh)
            self.assertIn(key, en)
        combined_zh = "\n".join(zh[k] for k in required_keys)
        combined_en = "\n".join(en[k] for k in required_keys)
        for forbidden in ["小说", "章节", "阅读", "书籍", "播放", "摸鱼"]:
            self.assertNotIn(forbidden, combined_zh)
        for forbidden in ["novel", "chapter", "book", "reader", "playback"]:
            self.assertNotIn(forbidden, combined_en)


if __name__ == "__main__":
    unittest.main()
