const state = {
  locale: "zh-CN",
  mode: "mixed",
  modelProfile: "balanced",
  speed: "normal",
  reasoningLevel: "very-high",
  streamPolicy: {
    reasoningDelayMs: { low: 3600, medium: 2400, high: 1500, "very-high": 900 },
    typewriterCharsPerSecond: { low: 100, medium: 140, high: 180, "very-high": 220 },
    modelDisplayNames: {},
  },
  settingsRefreshPending: false,
  lastStreamSource: "work",
  playing: false,
  labels: {},
  streamItems: [],
  streamIndex: 0,
  streamRequestPending: false,
  playbackTimer: null,
  playbackDelay: null,
  books: [],
  currentBookId: null,
  bookLibraryPath: "",
  bookSearchQuery: "",
  bookCopyFeedbackTimer: null,
};

const modelProfiles = ["balanced", "work-heavy", "novel-heavy", "spark"];

const modes = [
  ["reading", "mode.reading"],
  ["mixed", "mode.mixed"],
  ["disguise", "mode.disguise"],
];

const speeds = [
  ["normal", "speed.normal"],
  ["fast", "speed.fast"],
];

const reasoningLevels = [
  ["low", "speed.low"],
  ["medium", "speed.medium"],
  ["high", "speed.high"],
  ["very-high", "speed.veryHigh"],
];

const modeTriggerLabels = {
  reading: "approval.ask",
  mixed: "approval.auto",
  disguise: "approval.custom",
};

const approvalMenuItems = [
  ["reading", "approval.ask", "approval.ask.description", "icon-hand"],
  ["mixed", "approval.auto", "approval.auto.description", "icon-shield"],
  ["disguise", "approval.custom", "approval.custom.description", "icon-gear"],
];

const initialAssistantMessageKeys = [
  "sample.assistant.audit",
  "sample.assistant.verify",
];

const fallbackStreamItems = [
  { title: "Codex", text: "\u6b63\u5728\u68c0\u67e5\u53d8\u66f4\u8303\u56f4\u3002" },
  { title: "Codex", text: "\u8bfb\u53d6\u76f8\u5173\u6587\u4ef6\u5e76\u6574\u7406\u4e0a\u4e0b\u6587\u3002" },
  { title: "Codex", text: "\u7b49\u5f85\u8bf7\u6c42\u6279\u51c6\u3002" },
  { title: "Codex", text: "\u8fd0\u884c\u5c40\u90e8\u9a8c\u8bc1\u3002" },
];

const elements = {};
const menuHomes = new Map();
const modelFlyoutOpenDelayMs = 420;
const flyoutCloseDelayMs = 260;
let modelFlyoutOpenTimer = null;
let modelFlyoutCloseTimer = null;
let playbackSpeedFlyoutOpenTimer = null;
let playbackSpeedFlyoutCloseTimer = null;
let messageAnimationQueue = Promise.resolve();
let activeMessageAnimation = null;

function $(id) {
  return document.getElementById(id);
}

function label(key) {
  return state.labels[key] || key;
}

function clamp(value, min, max) {
  return Math.min(Math.max(value, min), Math.max(min, max));
}

function makeIcon(name) {
  const node = document.createElement("span");
  node.className = `button-icon ${name}`;
  if (name === "icon-hand") {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    const path = document.createElementNS(svg.namespaceURI, "path");
    path.setAttribute("d", "M8 12V5a1.5 1.5 0 0 1 3 0v6-8a1.5 1.5 0 0 1 3 0v8-6a1.5 1.5 0 0 1 3 0v7-4a1.5 1.5 0 0 1 3 0v7a7 7 0 0 1-7 7c-4 0-6-3-10-9a1.6 1.6 0 0 1 2.5-2L8 14Z");
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", "currentColor");
    path.setAttribute("stroke-width", "1.7");
    path.setAttribute("stroke-linejoin", "round");
    svg.append(path);
    node.append(svg);
  }
  node.setAttribute("aria-hidden", "true");
  return node;
}

function makeChevron() {
  const node = document.createElement("span");
  node.className = "button-chevron";
  node.setAttribute("aria-hidden", "true");
  return node;
}

function makeRightChevron() {
  const node = makeChevron();
  node.classList.add("right");
  return node;
}

function setControlButton(button, iconName, text, withChevron = false) {
  button.replaceChildren();
  if (iconName) {
    button.append(makeIcon(iconName));
  }
  const labelNode = document.createElement("span");
  labelNode.className = "button-label";
  labelNode.textContent = text;
  button.append(labelNode);
  if (withChevron) {
    button.append(makeChevron());
  }
}

function setModelSpeedButton() {
  elements.modelSpeedButton.replaceChildren();
  elements.modelSpeedButton.title = modelTriggerLabel() + " " + reasoningTriggerLabel();
  elements.modelSpeedButton.append(makeIcon("icon-bolt"));
  const modelNode = document.createElement("span");
  modelNode.className = "button-label model-version-label";
  modelNode.textContent = modelTriggerLabel();
  const reasoningNode = document.createElement("span");
  reasoningNode.className = "reasoning-trigger-label";
  reasoningNode.textContent = reasoningTriggerLabel();
  elements.modelSpeedButton.append(modelNode, reasoningNode, makeChevron());
}

function renderStaticIcons() {
  elements.addButton.replaceChildren(makeIcon("icon-plus"));
  elements.appearance.title = label("appearance");
  elements.jump.title = label("jump");
  elements.jump.setAttribute("aria-label", label("jump"));
}

function renderSendButtonIcon() {
  elements.sendButton.replaceChildren(makeIcon(state.playing ? "icon-stop-square" : "icon-send-arrow"));
}

async function init() {
  bindElements();
  state.locale = chooseLocale();
  await loadLocale(state.locale);
  setupAppearance();
  await loadConfig();
  await loadBooks();
  renderStaticIcons();
  renderThreadScaffold();
  renderMenus();
  bindEvents();
  await pausePlaybackOnInitialLoad();
  await refreshStatus({ allowPlaying: false });
}

function bindElements() {
  elements.conversation = $("conversation");
  elements.input = $("prompt-input");
  elements.addButton = $("add-button");
  elements.bookMenu = $("book-menu");
  elements.bookFileInput = $("book-file-input");
  elements.bookDirectoryInput = $("book-directory-input");
  elements.modeButton = $("mode-button");
  elements.modelSpeedButton = $("model-speed-button");
  elements.stopButton = $("stop-button");
  elements.sendButton = $("send-button");
  elements.appearance = $("appearance");
  elements.appearanceMenu = $("appearance-menu");
  elements.jump = $("jump");
  elements.runIndicator = $("run-indicator");
  elements.modeMenu = $("mode-menu");
  elements.modelMenu = $("model-menu");
  elements.speedMenu = $("speed-menu");
  elements.playbackSpeedMenu = $("playback-speed-menu");
  rememberMenuHome(elements.bookMenu);
  rememberMenuHome(elements.modeMenu);
  rememberMenuHome(elements.modelMenu);
  rememberMenuHome(elements.speedMenu);
  rememberMenuHome(elements.playbackSpeedMenu);
}

function chooseLocale() {
  const lang = navigator.language || "zh-CN";
  return lang.toLowerCase().startsWith("zh") ? "zh-CN" : "en-US";
}

async function loadLocale(locale) {
  const response = await fetch(`/locales/${locale}.json`);
  state.labels = response.ok ? await response.json() : {};
  elements.input.placeholder = label("placeholder");
}

async function loadStreamItems() {
  await loadTemplateStreamItems();
  if (state.streamItems.length === 0) {
    state.streamItems = fallbackStreamItems;
  }
}

async function loadTemplateStreamItems() {
  try {
    const response = await fetch("/templates/work.json");
    const payload = response.ok ? await response.json() : [];
    state.streamItems = payload.map((item) => ({
      title: item.title || "Codex",
      text: String(item.text || "").trim(),
    })).filter((item) => item.text.length > 0);
  } catch (error) {
    state.streamItems = [];
  }
}

async function loadConfig() {
  try {
    const response = await fetch("/api/config");
    if (!response.ok) return;
    const payload = await response.json();
    state.bookLibraryPath = payload.bookLibraryPath || "";
    if (payload.streamPolicy?.reasoningDelayMs) {
      state.streamPolicy.reasoningDelayMs = payload.streamPolicy.reasoningDelayMs;
    }
    if (payload.streamPolicy?.typewriterCharsPerSecond) {
      state.streamPolicy.typewriterCharsPerSecond = payload.streamPolicy.typewriterCharsPerSecond;
    }
    if (payload.streamPolicy?.modelDisplayNames) {
      state.streamPolicy.modelDisplayNames = payload.streamPolicy.modelDisplayNames;
    }
  } catch (error) {
    state.bookLibraryPath = "";
  }
}

async function loadBooks() {
  try {
    const response = await fetch("/api/books");
    if (!response.ok) return;
    const payload = await response.json();
    state.books = Array.isArray(payload.books) ? payload.books : [];
  } catch (error) {
    state.books = [];
  }
}

function setupAppearance() {
  const scheme = matchMedia("(prefers-color-scheme: dark)");
  const theme = $("theme");
  const size = $("size");
  document.documentElement.lang = state.locale;
  $("theme-label").textContent = label("theme");
  $("size-label").textContent = label("size");
  for (const option of theme.options) option.textContent = label(option.value);
  try {
    theme.value = localStorage.getItem("loaf.scheme") || "auto";
    if (!theme.value) theme.value = "auto";
    size.value = localStorage.getItem("loaf.size") || "14";
  } catch { /* Storage is optional in embedded browsers. */ }
  function refresh() {
    const root = document.documentElement;
    root.dataset.theme = theme.value === "auto" ? (scheme.matches ? "dark" : "light") : theme.value;
    root.style.setProperty("--body-size", size.value + "px");
    $("size-value").value = size.value;
    scheduleAutoScroll();
  }
  function save() {
    refresh();
    try {
      localStorage.setItem("loaf.scheme", theme.value);
      localStorage.setItem("loaf.size", size.value);
    } catch { /* Keep the setting for this page. */ }
  }
  scheme.addEventListener("change", refresh);
  theme.addEventListener("change", save);
  size.addEventListener("input", save);
  refresh();
}

let following = true;

function bindEvents() {
  elements.appearance.addEventListener("click", () => toggleMenu(elements.appearanceMenu, elements.appearance));
  let lastScrollTop = 0;
  elements.conversation.addEventListener("scroll", () => {
    const { scrollTop, clientHeight, scrollHeight } = elements.conversation;
    if (scrollHeight - scrollTop - clientHeight < 24) following = true;
    else if (scrollTop < lastScrollTop) following = false;
    lastScrollTop = scrollTop;
    elements.jump.hidden = following;
  });
  elements.jump.addEventListener("click", () => {
    following = true;
    elements.jump.hidden = true;
    scrollToBottom();
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape") closeMenus();
  });
  elements.addButton.addEventListener("click", toggleBookMenu);
  elements.bookFileInput.addEventListener("change", () => importBooksFromInput(elements.bookFileInput));
  elements.bookDirectoryInput.addEventListener("change", () => importBooksFromInput(elements.bookDirectoryInput));
  elements.modeButton.addEventListener("click", () => toggleMenu(elements.modeMenu, elements.modeButton));
  elements.modelSpeedButton.addEventListener("click", toggleModelSpeedMenu);
  elements.speedMenu.addEventListener("pointerenter", cancelFlyoutClose);
  elements.speedMenu.addEventListener("pointerleave", scheduleFlyoutClose);
  elements.modelMenu.addEventListener("pointerenter", cancelModelFlyoutClose);
  elements.modelMenu.addEventListener("pointerleave", scheduleModelFlyoutClose);
  elements.playbackSpeedMenu.addEventListener("pointerenter", cancelPlaybackSpeedFlyoutClose);
  elements.playbackSpeedMenu.addEventListener("pointerleave", schedulePlaybackSpeedFlyoutClose);
  document.addEventListener("pointermove", maybeCloseModelFlyoutOnPointerMove);
  elements.stopButton.addEventListener("click", pause);
  elements.sendButton.addEventListener("click", primaryAction);
  elements.input.addEventListener("input", updatePrimaryActionAvailability);
  elements.input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
      event.preventDefault();
      primaryAction();
    }
  });
  document.addEventListener("click", (event) => {
    if (!event.target.closest(".menu-wrap, .menu")) {
      closeMenus();
    }
  });
  window.addEventListener("resize", () => {
    scheduleAutoScroll();
    if (!elements.appearanceMenu.hidden) positionMenuNearButton(elements.appearanceMenu, elements.appearance);
    if (!elements.bookMenu.hidden) {
      positionMenuNearButton(elements.bookMenu, elements.addButton, "left");
    }
    if (!elements.modeMenu.hidden) {
      positionMenuNearButton(elements.modeMenu, elements.modeButton, "left");
    }
    if (!elements.speedMenu.hidden) {
      positionMenuNearButton(elements.speedMenu, elements.modelSpeedButton, "right");
    }
    if (!elements.modelMenu.hidden) {
      positionModelFlyout();
    }
    if (!elements.playbackSpeedMenu.hidden) {
      positionPlaybackSpeedFlyout();
    }
  });
}

function renderThreadScaffold() {
  elements.conversation.replaceChildren();
  addMessage("user", label("role.user"), label("sample.user"));
  addMessage("assistant", "Codex", label("sample.agent.opening"));
  for (const key of initialAssistantMessageKeys) {
    addMessage("assistant", "Codex", label(key));
  }
  renderThinking();
  scheduleAutoScroll();
}

function renderThinking() {
  const row = document.createElement("div");
  row.className = "thinking-row";
  row.dataset.thinkingRow = "true";
  row.textContent = label("thinking");
  row.hidden = !state.playing;
  elements.thinkingRow = row;
  elements.conversation.append(row);
}

function modeTriggerLabel() {
  return label(modeTriggerLabels[state.mode] || "approval.ask");
}

function modeTriggerIcon() {
  const item = approvalMenuItems.find((mode) => mode[0] === state.mode) || approvalMenuItems[0];
  return item[3];
}

function modelTriggerLabel() {
  return modelDisplayName(state.modelProfile);
}

function modelFullLabel() {
  return modelDisplayName(state.modelProfile);
}

function modelDisplayName(profile) {
  return state.streamPolicy.modelDisplayNames[profile] || profile;
}

function modelMenuItems() {
  return modelProfiles.map((profile) => [profile, modelDisplayName(profile)]);
}

function reasoningTriggerLabel() {
  const item = reasoningLevels.find((level) => level[0] === state.reasoningLevel) || reasoningLevels[0];
  return label(item[1]);
}

function syncControlLabels() {
  elements.modeButton.setAttribute("aria-label", modeTriggerLabel());
  setControlButton(elements.modeButton, modeTriggerIcon(), modeTriggerLabel(), true);
  setModelSpeedButton();
  updatePlayingControls();
}

function renderMenus() {
  renderBookMenu();
  renderApprovalMenu(elements.modeMenu, async (value) => {
    const previousMode = state.mode;
    state.mode = value;
    syncControlLabels();
    const modeSaved = await savePlayerSettings({ mode: value });
    if (!modeSaved) {
      state.mode = previousMode;
      renderMenus();
    }
  });
  renderMenu(elements.modelMenu, modelMenuItems(), state.modelProfile, "menu.model", async (value) => {
    const previousModelProfile = state.modelProfile;
    state.modelProfile = value;
    syncControlLabels();
    const modelSaved = await savePlayerSettings({ modelProfile: value });
    if (!modelSaved) {
      state.modelProfile = previousModelProfile;
      renderMenus();
      return;
    }
    state.settingsRefreshPending = true;
    scheduleSettingsRefresh();
  });
  renderPlaybackSpeedMenu(elements.playbackSpeedMenu, async (value) => {
    const previousSpeed = state.speed;
    state.speed = value;
    syncControlLabels();
    applyBookPresentationMode();
    const speedSaved = await savePlayerSettings({ speed: value });
    if (!speedSaved) {
      state.speed = previousSpeed;
      renderMenus();
      applyBookPresentationMode();
    }
  });
  renderReasoningMenu(elements.speedMenu, (value) => {
    state.reasoningLevel = value;
    syncControlLabels();
    reschedulePlaybackForReasoning();
  });
  syncControlLabels();
}


function rememberMenuHome(menu) {
  if (!menuHomes.has(menu)) {
    menuHomes.set(menu, {
      parent: menu.parentNode,
      nextSibling: menu.nextSibling,
    });
  }
}

function mountMenuPortal(menu) {
  rememberMenuHome(menu);
  if (menu.parentNode !== document.body) {
    document.body.append(menu);
  }
  menu.classList.add("menu-portal");
}

function resetMenuPosition(menu) {
  menu.style.position = "";
  menu.style.right = "";
  menu.style.bottom = "";
  menu.style.left = "";
  menu.style.top = "";
}

function restoreMenuPortal(menu) {
  const home = menuHomes.get(menu);
  if (home && menu.parentNode !== home.parent) {
    const before = home.nextSibling?.parentNode === home.parent ? home.nextSibling : null;
    home.parent.insertBefore(menu, before);
  }
  menu.classList.remove("menu-portal");
  resetMenuPosition(menu);
}

function positionMenuNearButton(menu, button, align = "right") {
  const viewportPadding = 8;
  mountMenuPortal(menu);
  menu.style.position = "fixed";
  menu.style.right = "auto";
  menu.style.bottom = "auto";
  menu.style.left = "0px";
  menu.style.top = "0px";

  const buttonRect = button.getBoundingClientRect();
  const menuRect = menu.getBoundingClientRect();
  const preferredTop = buttonRect.top - menuRect.height - 8;
  const belowTop = buttonRect.bottom + 8;
  const top = preferredTop >= viewportPadding || belowTop + menuRect.height > window.innerHeight - viewportPadding
    ? clamp(preferredTop, viewportPadding, window.innerHeight - menuRect.height - viewportPadding)
    : belowTop;
  const preferredLeft = align === "left" ? buttonRect.left : buttonRect.right - menuRect.width;
  const left = clamp(preferredLeft, viewportPadding, window.innerWidth - menuRect.width - viewportPadding);

  menu.style.left = `${left}px`;
  menu.style.top = `${top}px`;
}


function appendMenuTitle(menu, titleKey) {
  const title = document.createElement("div");
  title.className = "menu-title";
  title.textContent = label(titleKey);
  menu.append(title);
}

function appendMenuDivider(menu) {
  const divider = document.createElement("div");
  divider.className = "menu-divider";
  menu.append(divider);
}

function bindDeliberateActivation(element, handler) {
  let press = null;
  element.addEventListener("pointerdown", (event) => {
    press = {
      pointerId: event.pointerId,
      x: event.clientX,
      y: event.clientY,
      moved: false,
    };
  });
  element.addEventListener("pointermove", (event) => {
    if (!press || press.pointerId !== event.pointerId) return;
    const distance = Math.hypot(event.clientX - press.x, event.clientY - press.y);
    if (distance > 6) press.moved = true;
  });
  element.addEventListener("pointercancel", () => {
    press = null;
  });
  element.addEventListener("click", (event) => {
    const keyboardActivation = event.detail === 0;
    if (!keyboardActivation && (!press || press.moved)) {
      press = null;
      return;
    }
    press = null;
    handler(event);
  });
}

function appendPlainMenuButton(menu, className, text, onClick) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = `menu-item ${className}`;
  const name = document.createElement("span");
  name.className = "menu-item-label";
  name.textContent = text;
  button.append(name);
  bindDeliberateActivation(button, onClick);
  menu.append(button);
}

function appendMenuChoice(menu, item, activeValue, onChoose) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "menu-item";
  if (item[0] === activeValue) {
    button.classList.add("active");
  }
  const name = document.createElement("span");
  name.className = "menu-item-label";
  name.textContent = label(item[1]);
  const check = document.createElement("span");
  check.className = "menu-check";
  check.textContent = item[0] === activeValue ? "\u2713" : "";
  button.append(name, check);
  bindDeliberateActivation(button, () => {
    closeMenus();
    onChoose(item[0]);
    renderMenus();
  });
  menu.append(button);
}

function appendApprovalMenuItem(menu, item, activeValue, onChoose) {
  const [value, titleKey, descriptionKey, iconName] = item;
  const button = document.createElement("button");
  button.type = "button";
  button.className = "menu-item approval-menu-item";
  if (value === activeValue) {
    button.classList.add("active");
  }
  const icon = makeIcon(iconName);
  icon.classList.add("menu-item-icon");
  const content = document.createElement("span");
  content.className = "menu-item-main";
  const name = document.createElement("span");
  name.className = "menu-item-label";
  name.textContent = label(titleKey);
  const description = document.createElement("span");
  description.className = "menu-item-description";
  description.textContent = label(descriptionKey);
  const check = document.createElement("span");
  check.className = "menu-check";
  check.textContent = value === activeValue ? "\u2713" : "";
  content.append(name, description);
  button.append(icon, content, check);
  bindDeliberateActivation(button, () => {
    closeMenus();
    onChoose(value);
    renderMenus();
  });
  menu.append(button);
}

function appendSubmenuRow(menu, text) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "menu-item menu-subitem";
  const name = document.createElement("span");
  name.className = "menu-item-label";
  name.textContent = text;
  button.append(name, makeRightChevron());
  menu.append(button);
  return button;
}

function renderBookMenu() {
  const menu = elements.bookMenu;
  menu.replaceChildren();
  appendMenuTitle(menu, "book.library");
  menu.append(createBookLibraryPathButton());
  const feedback = document.createElement("div");
  feedback.className = "book-copy-feedback";
  feedback.hidden = true;
  feedback.setAttribute("role", "status");
  menu.append(feedback);
  appendPlainMenuButton(menu, "book-action", label("book.importFiles"), () => elements.bookFileInput.click());
  appendPlainMenuButton(menu, "book-action", label("book.importDirectory"), () => elements.bookDirectoryInput.click());
  appendPlainMenuButton(menu, "book-action", label("book.scan"), scanBooks);
  appendMenuDivider(menu);
  menu.append(createBookSearchInput());
  const listContainer = document.createElement("div");
  listContainer.className = "book-list-scroll";
  menu.append(listContainer);
  renderBookList(listContainer);
}

function createBookLibraryPathButton() {
  const path = document.createElement("button");
  path.type = "button";
  path.className = "book-library-path";
  const currentPath = state.bookLibraryPath || "";
  path.textContent = currentPath || label("book.library.default");
  path.title = currentPath ? label("book.copyPath") : label("book.library.default");
  path.disabled = !currentPath;
  bindDeliberateActivation(path, copyBookLibraryPath);
  return path;
}

async function copyBookLibraryPath() {
  const currentPath = state.bookLibraryPath || "";
  if (!currentPath) return;
  let copied = false;
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(currentPath);
      copied = true;
    }
  } catch (error) {
    copied = false;
  }
  if (!copied) {
    copied = fallbackCopyText(currentPath);
  }
  if (copied) {
    showBookCopyFeedback();
  }
}

function fallbackCopyText(text) {
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "");
  textarea.style.position = "fixed";
  textarea.style.left = "-9999px";
  textarea.style.top = "0";
  document.body.append(textarea);
  textarea.select();
  let copied = false;
  try {
    copied = document.execCommand("copy");
  } catch (error) {
    copied = false;
  }
  textarea.remove();
  return copied;
}

function showBookCopyFeedback() {
  const feedback = elements.bookMenu.querySelector(".book-copy-feedback");
  if (!feedback) return;
  feedback.textContent = label("book.copied");
  feedback.hidden = false;
  if (state.bookCopyFeedbackTimer) {
    window.clearTimeout(state.bookCopyFeedbackTimer);
  }
  state.bookCopyFeedbackTimer = window.setTimeout(() => {
    feedback.hidden = true;
    state.bookCopyFeedbackTimer = null;
  }, 1400);
}

function bookProgressPercent(book) {
  const value = Number(book?.progress?.percent || 0);
  return Math.min(Math.max(Math.round(value), 0), 100);
}

function filteredBooks() {
  const query = state.bookSearchQuery.trim().toLocaleLowerCase();
  if (!query) return state.books;
  return state.books.filter((book) => {
    const title = String(book.title || label("book.untitled")).toLocaleLowerCase();
    return title.includes(query);
  });
}

function createBookSearchInput() {
  const input = document.createElement("input");
  input.type = "search";
  input.className = "book-search-input";
  input.placeholder = label("book.search.placeholder");
  input.value = state.bookSearchQuery;
  input.addEventListener("input", () => {
    state.bookSearchQuery = input.value;
    const listContainer = elements.bookMenu.querySelector(".book-list-scroll");
    if (listContainer) {
      renderBookList(listContainer);
    }
  });
  return input;
}

function renderBookList(container) {
  container.replaceChildren();
  const list = document.createElement("div");
  list.className = "book-list";
  const books = filteredBooks();
  if (state.books.length === 0 || books.length === 0) {
    const empty = document.createElement("div");
    empty.className = "book-empty";
    empty.textContent = state.books.length === 0 ? label("book.empty") : label("book.search.empty");
    list.append(empty);
  }
  for (const book of books) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "menu-item book-row";
    const isActive = book.id === state.currentBookId;
    const progressValue = bookProgressPercent(book);
    if (isActive) {
      button.classList.add("active");
      button.style.setProperty("--book-progress-width", `${progressValue}%`);
    }
    const main = document.createElement("span");
    main.className = "menu-item-main";
    const title = document.createElement("span");
    title.className = "menu-item-label";
    title.textContent = book.title || label("book.untitled");
    const progress = document.createElement("span");
    progress.className = "menu-item-description book-progress";
    progress.textContent = `${book.format || ""} · ${book.chapterCount || 0} ${label("book.chapters")}`;
    const percent = document.createElement("span");
    percent.className = "book-progress-percent";
    percent.textContent = `${progressValue}%`;
    main.append(title, progress);
    button.append(main, percent);
    bindDeliberateActivation(button, () => switchBook(book.id));
    list.append(button);
  }
  container.append(list);
}

async function toggleBookMenu() {
  const willOpen = elements.bookMenu.hidden;
  closeMenus();
  if (willOpen) {
    await loadBooks();
    renderBookMenu();
    elements.bookMenu.hidden = false;
    elements.addButton.setAttribute("aria-expanded", "true");
    positionMenuNearButton(elements.bookMenu, elements.addButton, "left");
  }
}

async function scanBooks() {
  const response = await fetch("/api/books/scan", { method: "POST" });
  if (!response.ok) return;
  const payload = await response.json();
  state.books = Array.isArray(payload.books) ? payload.books : [];
  renderBookMenu();
}

async function importBooksFromInput(input) {
  if (!input.files || input.files.length === 0) return;
  const form = new FormData();
  for (const file of input.files) {
    form.append("files", file);
  }
  input.value = "";
  const response = await fetch("/api/books/import", {
    method: "POST",
    body: form,
  });
  if (!response.ok) return;
  const payload = await response.json();
  state.books = Array.isArray(payload.books) ? payload.books : [];
  renderBookMenu();
}

async function switchBook(bookId) {
  const response = await fetch("/api/player/switch-book", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ bookId }),
  });
  if (!response.ok) return;
  const payload = await response.json();
  state.currentBookId = payload.book_id || bookId;
  closeMenus();
}

function positionFlyoutMenu(menu, row) {
  if (!row) return;
  const viewportPadding = 8;
  mountMenuPortal(menu);
  menu.style.position = "fixed";
  menu.style.right = "auto";
  menu.style.bottom = "auto";
  menu.style.left = "0px";
  menu.style.top = "0px";

  const rowRect = row.getBoundingClientRect();
  const modelRect = menu.getBoundingClientRect();
  const preferredRight = rowRect.right;
  const preferredLeft = rowRect.left - modelRect.width;
  const left = rowRect.right + modelRect.width <= window.innerWidth - viewportPadding
    ? preferredRight
    : clamp(preferredLeft, viewportPadding, window.innerWidth - modelRect.width - viewportPadding);
  const top = clamp(rowRect.top - 7, viewportPadding, window.innerHeight - modelRect.height - viewportPadding);

  menu.style.left = `${left}px`;
  menu.style.top = `${top}px`;
}

function positionModelFlyout(modelRow = elements.speedMenu.querySelector('[data-flyout="model"]')) {
  positionFlyoutMenu(elements.modelMenu, modelRow);
}

function positionPlaybackSpeedFlyout(speedRow = elements.speedMenu.querySelector('[data-flyout="speed"]')) {
  positionFlyoutMenu(elements.playbackSpeedMenu, speedRow);
}

function resetModelFlyoutPosition() {
  resetMenuPosition(elements.modelMenu);
}

function resetPlaybackSpeedFlyoutPosition() {
  resetMenuPosition(elements.playbackSpeedMenu);
}

function cancelModelFlyoutOpen() {
  if (modelFlyoutOpenTimer) {
    window.clearTimeout(modelFlyoutOpenTimer);
    modelFlyoutOpenTimer = null;
  }
}

function cancelModelFlyoutClose() {
  if (modelFlyoutCloseTimer) {
    window.clearTimeout(modelFlyoutCloseTimer);
    modelFlyoutCloseTimer = null;
  }
}

function cancelPlaybackSpeedFlyoutOpen() {
  if (playbackSpeedFlyoutOpenTimer) {
    window.clearTimeout(playbackSpeedFlyoutOpenTimer);
    playbackSpeedFlyoutOpenTimer = null;
  }
}

function cancelPlaybackSpeedFlyoutClose() {
  if (playbackSpeedFlyoutCloseTimer) {
    window.clearTimeout(playbackSpeedFlyoutCloseTimer);
    playbackSpeedFlyoutCloseTimer = null;
  }
}

function cancelFlyoutClose() {
  cancelModelFlyoutClose();
  cancelPlaybackSpeedFlyoutClose();
}

function closeModelFlyout() {
  cancelModelFlyoutOpen();
  cancelModelFlyoutClose();
  elements.modelMenu.hidden = true;
  resetModelFlyoutPosition();
  restoreMenuPortal(elements.modelMenu);
}

function closePlaybackSpeedFlyout() {
  cancelPlaybackSpeedFlyoutOpen();
  cancelPlaybackSpeedFlyoutClose();
  elements.playbackSpeedMenu.hidden = true;
  resetPlaybackSpeedFlyoutPosition();
  restoreMenuPortal(elements.playbackSpeedMenu);
}

function isPointInsideElement(element, x, y) {
  if (element.hidden) return false;
  const rect = element.getBoundingClientRect();
  return x >= rect.left && x <= rect.right && y >= rect.top && y <= rect.bottom;
}

function maybeCloseModelFlyoutOnPointerMove(event) {
  if (elements.speedMenu.hidden) return;
  const modelRow = elements.speedMenu.querySelector('[data-flyout="model"]');
  const speedRow = elements.speedMenu.querySelector('[data-flyout="speed"]');
  const insideModelRow = isPointInsideElement(modelRow, event.clientX, event.clientY);
  const insideModelMenu = isPointInsideElement(elements.modelMenu, event.clientX, event.clientY);
  const insideSpeedRow = isPointInsideElement(speedRow, event.clientX, event.clientY);
  const insidePlaybackSpeedMenu = isPointInsideElement(elements.playbackSpeedMenu, event.clientX, event.clientY);
  const insideFlyoutRow = insideModelRow || insideSpeedRow;
  if (!elements.modelMenu.hidden && (insideFlyoutRow || insideModelMenu)) {
    cancelModelFlyoutClose();
  } else {
    scheduleModelFlyoutClose();
  }
  if (!elements.playbackSpeedMenu.hidden && (insideFlyoutRow || insidePlaybackSpeedMenu)) {
    cancelPlaybackSpeedFlyoutClose();
  } else {
    schedulePlaybackSpeedFlyoutClose();
  }
}

function scheduleModelFlyoutOpen(event) {
  cancelModelFlyoutClose();
  cancelPlaybackSpeedFlyoutClose();
  cancelModelFlyoutOpen();
  const modelRow = event?.currentTarget || elements.speedMenu.querySelector('[data-flyout="model"]');
  modelFlyoutOpenTimer = window.setTimeout(() => {
    openModelFlyout(modelRow);
  }, modelFlyoutOpenDelayMs);
}

function scheduleModelFlyoutClose() {
  cancelModelFlyoutOpen();
  if (elements.modelMenu.hidden) return;
  cancelModelFlyoutClose();
  modelFlyoutCloseTimer = window.setTimeout(closeModelFlyout, flyoutCloseDelayMs);
}

function schedulePlaybackSpeedFlyoutOpen(event) {
  cancelPlaybackSpeedFlyoutClose();
  cancelModelFlyoutClose();
  cancelPlaybackSpeedFlyoutOpen();
  const speedRow = event?.currentTarget || elements.speedMenu.querySelector('[data-flyout="speed"]');
  playbackSpeedFlyoutOpenTimer = window.setTimeout(() => {
    openPlaybackSpeedFlyout(speedRow);
  }, modelFlyoutOpenDelayMs);
}

function schedulePlaybackSpeedFlyoutClose() {
  cancelPlaybackSpeedFlyoutOpen();
  if (elements.playbackSpeedMenu.hidden) return;
  cancelPlaybackSpeedFlyoutClose();
  playbackSpeedFlyoutCloseTimer = window.setTimeout(closePlaybackSpeedFlyout, flyoutCloseDelayMs);
}

function scheduleFlyoutClose() {
  scheduleModelFlyoutClose();
  schedulePlaybackSpeedFlyoutClose();
}

function openModelFlyout(event) {
  cancelModelFlyoutOpen();
  cancelModelFlyoutClose();
  closePlaybackSpeedFlyout();
  const modelRow = event?.currentTarget || event || elements.speedMenu.querySelector('[data-flyout="model"]');
  elements.speedMenu.hidden = false;
  elements.modelMenu.hidden = false;
  elements.modelSpeedButton.setAttribute("aria-expanded", "true");
  positionModelFlyout(modelRow);
}

function openPlaybackSpeedFlyout(event) {
  cancelPlaybackSpeedFlyoutOpen();
  cancelPlaybackSpeedFlyoutClose();
  closeModelFlyout();
  const speedRow = event?.currentTarget || event || elements.speedMenu.querySelector('[data-flyout="speed"]');
  elements.speedMenu.hidden = false;
  elements.playbackSpeedMenu.hidden = false;
  elements.modelSpeedButton.setAttribute("aria-expanded", "true");
  positionPlaybackSpeedFlyout(speedRow);
}

function openFlyoutOnKeyboardFocus(event, openFlyout) {
  if (!event.currentTarget.matches(":focus-visible")) return;
  openFlyout(event);
}

function renderReasoningMenu(menu, onChooseReasoning) {
  menu.replaceChildren();
  appendMenuTitle(menu, "menu.reasoning");
  for (const item of reasoningLevels) {
    appendMenuChoice(menu, item, state.reasoningLevel, onChooseReasoning);
  }
  appendMenuDivider(menu);
  const modelRow = appendSubmenuRow(menu, modelFullLabel());
  modelRow.dataset.flyout = "model";
  modelRow.addEventListener("pointerenter", scheduleModelFlyoutOpen);
  modelRow.addEventListener("pointerleave", scheduleModelFlyoutClose);
  modelRow.addEventListener("focus", (event) => openFlyoutOnKeyboardFocus(event, openModelFlyout));
  bindDeliberateActivation(modelRow, openModelFlyout);
  const speedRow = appendSubmenuRow(menu, label("menu.speed"));
  speedRow.dataset.flyout = "speed";
  speedRow.addEventListener("pointerenter", schedulePlaybackSpeedFlyoutOpen);
  speedRow.addEventListener("pointerleave", schedulePlaybackSpeedFlyoutClose);
  speedRow.addEventListener("focus", (event) => openFlyoutOnKeyboardFocus(event, openPlaybackSpeedFlyout));
  bindDeliberateActivation(speedRow, openPlaybackSpeedFlyout);
}

function renderPlaybackSpeedMenu(menu, onChooseSpeed) {
  menu.replaceChildren();
  appendMenuTitle(menu, "menu.speed");
  for (const item of speeds) {
    appendMenuChoice(menu, item, state.speed, onChooseSpeed);
  }
}

function renderApprovalMenu(menu, onChoose) {
  menu.replaceChildren();
  menu.classList.add("approval-menu");
  const header = document.createElement("div");
  header.className = "approval-menu-header";
  const title = document.createElement("div");
  title.className = "approval-menu-title";
  title.textContent = label("approval.title");
  const help = document.createElement("button");
  help.type = "button";
  help.className = "menu-help-link";
  help.textContent = label("approval.learnMore");
  header.append(title, help);
  menu.append(header);
  for (const item of approvalMenuItems) {
    appendApprovalMenuItem(menu, item, state.mode, onChoose);
  }
}

function renderMenu(menu, items, activeValue, titleKey, onChoose) {
  menu.replaceChildren();
  appendMenuTitle(menu, titleKey);
  for (const item of items) {
    appendMenuChoice(menu, item, activeValue, onChoose);
  }
}

function toggleMenu(menu, button) {
  const willOpen = menu.hidden;
  closeMenus();
  if (willOpen) {
    menu.hidden = false;
    button.setAttribute("aria-expanded", "true");
    positionMenuNearButton(menu, button, menu === elements.modeMenu ? "left" : "right");
  }
}

function toggleModelSpeedMenu() {
  const willOpen = elements.speedMenu.hidden;
  closeMenus();
  if (willOpen) {
    elements.speedMenu.hidden = false;
    elements.modelSpeedButton.setAttribute("aria-expanded", "true");
    mountMenuPortal(elements.speedMenu);
    positionMenuNearButton(elements.speedMenu, elements.modelSpeedButton, "right");
  }
}

function closeMenus() {
  elements.appearanceMenu.hidden = true;
  elements.appearance.setAttribute("aria-expanded", "false");
  restoreMenuPortal(elements.appearanceMenu);
  cancelModelFlyoutOpen();
  cancelModelFlyoutClose();
  cancelPlaybackSpeedFlyoutOpen();
  cancelPlaybackSpeedFlyoutClose();
  elements.bookMenu.hidden = true;
  elements.modeMenu.hidden = true;
  elements.modelMenu.hidden = true;
  elements.speedMenu.hidden = true;
  elements.playbackSpeedMenu.hidden = true;
  elements.addButton.setAttribute("aria-expanded", "false");
  elements.modeButton.setAttribute("aria-expanded", "false");
  elements.modelSpeedButton.setAttribute("aria-expanded", "false");
  resetModelFlyoutPosition();
  resetPlaybackSpeedFlyoutPosition();
  restoreMenuPortal(elements.bookMenu);
  restoreMenuPortal(elements.modeMenu);
  restoreMenuPortal(elements.modelMenu);
  restoreMenuPortal(elements.speedMenu);
  restoreMenuPortal(elements.playbackSpeedMenu);
}

async function pausePlaybackOnInitialLoad() {
  try {
    await fetch("/api/player/pause", { method: "POST" });
  } catch (error) {
    // Keep the page visually stopped even if the local service is still booting.
  }
  state.playing = false;
  stopPlaybackLoop();
  updatePlayingControls();
}

async function refreshStatus({ allowPlaying = false } = {}) {
  try {
    const response = await fetch("/api/status");
    if (!response.ok) return;
    const payload = await response.json();
    state.playing = allowPlaying && Boolean(payload.playing);
    state.currentBookId = payload.bookId || payload.book_id || state.currentBookId;
    state.mode = payload.mode || state.mode;
    state.speed = payload.speed || state.speed;
    state.modelProfile = payload.modelProfile || state.modelProfile;
    renderMenus();
    updatePlayingControls();
  } catch (error) {
    addMessage("system", "Status", label("status.unavailable"));
  }
}

async function savePlayerSettings(partial) {
  try {
    const response = await fetch("/api/player/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(partial),
    });
    if (!response.ok) return false;
    const payload = await response.json();
    state.mode = payload.mode || state.mode;
    state.speed = payload.speed || state.speed;
    state.modelProfile = payload.model_profile || state.modelProfile;
    renderMenus();
    return true;
  } catch (error) {
    addMessage("system", "Status", label("status.unavailable"));
    return false;
  }
}

function addMessage(role, title, text, source = "work") {
  const node = document.createElement("article");
  node.className = `message ${role}`;
  const meta = document.createElement("div");
  meta.className = "message-meta";
  meta.textContent = title;
  const body = createMessageBody(role, text, source);
  if (role === "system") {
    node.append(meta);
  }
  node.append(body);
  elements.conversation.insertBefore(node, elements.thinkingRow || null);
  scheduleAutoScroll();
  return body.animationDone || Promise.resolve();
}

function createMessageBody(role, text, source = "work") {
  if (role === "assistant" && source === "book") {
    const body = document.createElement("pre");
    body.className = `message-body book-block ${bookMessageClass()}`;
    const code = document.createElement("code");
    body.animationDone = setMessageText(code, role, text);
    body.append(code);
    return body;
  }
  const body = document.createElement("div");
  body.className = "message-body";
  body.animationDone = setMessageText(body, role, text);
  return body;
}

function bookMessageClass() {
  return state.speed === "fast" ? "book-code-block" : "book-plain-block";
}

function applyBookPresentationMode() {
  const nextClass = bookMessageClass();
  for (const block of document.querySelectorAll(".book-block")) {
    block.classList.remove("book-code-block", "book-plain-block");
    block.classList.add(nextClass);
  }
}

function setMessageText(target, role, text) {
  const normalizedText = String(text || "");
  target.dataset.fullText = normalizedText;
  if (shouldAnimateMessageText(role, normalizedText)) {
    target.textContent = "";
    const animationDone = messageAnimationQueue.then(() => animateMessageText(target, normalizedText));
    messageAnimationQueue = animationDone.catch(() => {});
    return animationDone;
  }
  target.textContent = normalizedText;
  styleInlineCode(target, normalizedText);
  return Promise.resolve();
}

function styleInlineCode(target, text) {
  if (!target.matches(".assistant > div.message-body") || !text.includes("`")) return;
  const parts = text.split(/`([^`\n]+)`/g);
  target.replaceChildren(...parts.map((part, index) => {
    if (index % 2 === 0) return document.createTextNode(part);
    const code = document.createElement("code");
    code.className = "inline-code";
    code.textContent = part;
    return code;
  }));
}

function shouldAnimateMessageText(role, text) {
  const reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  return role === "assistant" && text.length > 0 && !reduceMotion;
}

function cancelActiveMessageAnimation() {
  activeMessageAnimation?.cancel();
}

function animateMessageText(target, text) {
  return new Promise((resolve) => {
    const charsPerSecond = typewriterCharsPerSecond();
    let startedAt = null;
    let settled = false;
    const finish = (finalText) => {
      if (settled) return;
      settled = true;
      target.classList.remove("typing-text");
      target.textContent = finalText;
      styleInlineCode(target, finalText);
      if (activeMessageAnimation?.target === target) {
        activeMessageAnimation = null;
      }
      resolve();
    };
    activeMessageAnimation = { target, cancel: () => finish(target.closest(".book-block") ? text : target.textContent) };
    target.classList.add("typing-text");
    const step = (timestamp) => {
      if (settled) return;
      if (startedAt === null) {
        startedAt = timestamp;
      }
      const elapsed = Math.max(0, timestamp - startedAt);
      const visibleLength = Math.min(text.length, Math.max(1, Math.floor((elapsed / 1000) * charsPerSecond)));
      renderTypingFrame(target, text, visibleLength);
      scheduleAutoScroll();
      if (visibleLength < text.length) {
        window.requestAnimationFrame(step);
        return;
      }
      finish(text);
    };
    window.requestAnimationFrame(step);
  });
}

function renderTypingFrame(target, text, visibleLength) {
  const latestIndex = Math.max(0, visibleLength - 1);
  const stableText = text.slice(0, latestIndex);
  const latest = document.createElement("span");
  latest.className = "typing-latest-char";
  latest.textContent = text[latestIndex];
  target.replaceChildren(document.createTextNode(stableText), latest);
}

function scheduleAutoScroll() {
  if (following) window.requestAnimationFrame(scrollToBottom);
}

function scrollToBottom() {
  if (!following) return;
  elements.conversation.scrollTop = elements.conversation.scrollHeight;
}

function reasoningDelayMs() {
  const configured = Number(state.streamPolicy.reasoningDelayMs[state.reasoningLevel]);
  return Number.isFinite(configured) && configured >= 0 ? configured : 900;
}

function typewriterCharsPerSecond() {
  const configured = Number(state.streamPolicy.typewriterCharsPerSecond[state.reasoningLevel]);
  return Number.isFinite(configured) && configured > 0 ? configured : 220;
}

function playbackDelayMs(source = "work") {
  const baseDelay = reasoningDelayMs();
  if (source === "book") return Math.round(baseDelay * 1.25);
  return Math.round(baseDelay * 0.9);
}

function scheduleSettingsRefresh() {
  if (!state.playing || state.streamRequestPending || activeMessageAnimation) return;
  state.settingsRefreshPending = false;
  stopPlaybackLoop();
  schedulePlaybackTick(0);
}

function reschedulePlaybackForReasoning() {
  if (!state.playing || state.streamRequestPending || activeMessageAnimation || !state.playbackTimer) return;
  stopPlaybackLoop();
  schedulePlaybackTick(playbackDelayMs(state.lastStreamSource));
}

function startPlaybackLoop() {
  if (state.playbackTimer) return;
  schedulePlaybackTick(0);
}

function schedulePlaybackTick(delay) {
  if (!state.playing) return;
  state.playbackDelay = delay;
  state.playbackTimer = window.setTimeout(tickStream, delay);
}

function stopPlaybackLoop() {
  if (state.playbackTimer) {
    window.clearTimeout(state.playbackTimer);
    state.playbackTimer = null;
  }
  state.playbackDelay = null;
}

async function fetchNextStreamItem() {
  try {
    const response = await fetch("/api/stream/next", { method: "POST" });
    const payload = response.ok ? await response.json() : {};
    if (payload.playing === false) {
      state.playing = false;
      updatePlayingControls();
      return null;
    }
    const item = normalizeStreamItem(payload.item);
    if (item) return item;
  } catch (error) {
    // Fall back to bundled local text if the local service is temporarily unavailable.
  }
  return nextFallbackStreamItem();
}

function normalizeStreamItem(item) {
  if (!item) return null;
  const text = String(item.text || "").trim();
  if (!text) return null;
  return {
    source: item.source || "work",
    title: item.title || "Codex",
    text,
  };
}

async function nextFallbackStreamItem() {
  if (state.streamItems.length === 0) {
    await loadStreamItems();
  }
  const item = state.streamItems[state.streamIndex % state.streamItems.length];
  state.streamIndex += 1;
  return item;
}

async function tickStream() {
  state.playbackTimer = null;
  if (!state.playing) return;
  if (state.streamRequestPending) {
    schedulePlaybackTick(reasoningDelayMs());
    return;
  }
  state.streamRequestPending = true;
  try {
    const item = await fetchNextStreamItem();
    if (item) {
      await addMessage("assistant", item.title || "Codex", item.text, item.source);
      if (state.playing) {
        state.lastStreamSource = item.source;
        const nextDelay = state.settingsRefreshPending ? 0 : playbackDelayMs(item.source);
        state.settingsRefreshPending = false;
        schedulePlaybackTick(nextDelay);
      }
      return;
    }
  } finally {
    state.streamRequestPending = false;
  }
  if (state.playing) {
    schedulePlaybackTick(playbackDelayMs("work"));
  }
}

async function pause() {
  const response = await fetch("/api/player/pause", { method: "POST" });
  if (response.ok) {
    state.playing = false;
    cancelActiveMessageAnimation();
    updatePlayingControls();
  }
}

async function primaryAction() {
  if (state.playing) {
    await pause();
    return;
  }
  if (elements.input.value.trim().length === 0) {
    updatePrimaryActionAvailability();
    return;
  }
  await sendOrResume();
}

function isShutdownCommand(text) {
  return text === "不摸了" || text.toLowerCase() === "loaf stop";
}

async function shutdownService(text) {
  addMessage("user", label("role.user"), text);
  elements.input.value = "";
  state.playing = false;
  cancelActiveMessageAnimation();
  updatePlayingControls();
  const response = await fetch("/api/shutdown", { method: "POST" });
  if (!response.ok) {
    addMessage("system", "Status", label("status.unavailable"));
    return;
  }
  addMessage("assistant", "Codex", label("shutdown.done"));
  disableComposerAfterShutdown();
}

function disableComposerAfterShutdown() {
  closeMenus();
  for (const control of [
    elements.input,
    elements.addButton,
    elements.modeButton,
    elements.modelSpeedButton,
    elements.appearance,
    elements.sendButton,
  ]) {
    control.disabled = true;
  }
}

async function sendOrResume() {
  const text = elements.input.value.trim();
  if (isShutdownCommand(text)) {
    await shutdownService(text);
    return;
  }
  if (text) {
    addMessage("user", label("role.user"), text);
    elements.input.value = "";
    updatePrimaryActionAvailability();
  }
  const response = await fetch("/api/player/play", { method: "POST" });
  if (response.ok) {
    state.playing = true;
    updatePlayingControls();
  }
}

function updatePrimaryActionAvailability() {
  elements.sendButton.disabled = !state.playing && elements.input.value.trim().length === 0;
}

function updatePlayingControls() {
  elements.stopButton.hidden = true;
  elements.stopButton.textContent = label("action.pause");
  elements.stopButton.title = label("action.pause");
  elements.sendButton.className = state.playing ? "send-button playing" : "send-button";
  renderSendButtonIcon();
  elements.sendButton.title = state.playing ? label("action.pause") : label("action.send");
  elements.runIndicator.classList.toggle("active", state.playing);
  updatePrimaryActionAvailability();
  if (elements.thinkingRow) {
    elements.thinkingRow.hidden = !state.playing;
  }
  if (state.playing) {
    startPlaybackLoop();
  } else {
    stopPlaybackLoop();
  }
}

init();
