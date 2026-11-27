"use strict";

/* crosseedarr — client-side i18n (uk/en) */

const I18N = {
  uk: {
    "nav.subtitle": "крос-сід торрентів",
    "nav.syncing": "синхронізація…",
    "nav.lang": "Мова",

    "tab.dashboard": "Огляд",
    "tab.pairs": "Зв'язки",
    "tab.search": "Пошук",
    "tab.logs": "Логи",
    "tab.settings": "Налаштування",

    "dash.sync": "Синхронізація",
    "dash.auto": "авто",
    "dash.autoTitle": "Автоматично запускати синхронізацію за розкладом",
    "dash.run": "Запустити",
    "dash.stop": "Стоп",
    "dash.info": "Інформація",
    "dash.rulesTitle": "Напрямки",
    "dash.waiting": "очікування",
    "dash.eta": "залишилось ~{t}",
    "dash.stats": "додано {added} · матчів {matched} · без матчу {no_match} · помилок {error} · пропущено {skipped}",
    "dash.autoOff": "Автосинхронізація вимкнена",
    "dash.autoOn": "Автосинхронізація увімкнена",
    "dash.autoEvery": " · кожні {hours} год",
    "dash.autoSoon": " · наступний запуск ось-ось",
    "dash.autoNext": " · наступний через {t}",

    "dash.card.total": "Всього",
    "dash.card.totalTitle": "Оброблені джерельні торренти (записи в базі стану)",
    "dash.card.added": "Додано",
    "dash.card.matched": "Матч (dry-run)",
    "dash.card.no_match": "Без матчу",
    "dash.card.error": "Помилки",
    "dash.configWarn.title": "Конфіг неповний — завершіть налаштування:",
    "dash.configWarn.link": "Перейти до налаштувань",

    "dash.info.version": "Версія",
    "dash.info.config": "Конфіг",
    "dash.info.db": "База стану",
    "dash.info.log": "Лог-файл",
    "dash.info.lastUpdate": "Останнє оновлення",
    "dash.info.client": "Торрентів у клієнті",
    "dash.info.mode": "Режим",
    "dash.mode.dry": "dry-run",
    "dash.mode.real": "бойовий",

    "dash.rules.rule": "Напрямок",
    "dash.rules.source": "Джерело",
    "dash.rules.target": "Ціль (Prowlarr)",
    "dash.rules.added": "Додано",
    "dash.rules.no_match": "Без матчу",
    "dash.rules.error": "Помилки",
    "dash.rules.total": "Всього",
    "dash.rules.category": "категорія: {value}",
    "dash.rules.disabled": "вимк.",

    "status.added": "додано",
    "status.matched": "матч (dry-run)",
    "status.no_match": "без матчу",
    "status.error": "помилка",
    "status.skipped": "пропущено",

    "state.uploading": "роздається",
    "state.queued": "у черзі",
    "state.checking": "перевірка",
    "state.paused": "пауза",
    "state.stopped": "зупинено",
    "state.downloading": "завантаження",
    "state.metadata": "метадані",
    "state.error": "помилка",
    "state.missingFiles": "немає файлів",
    "state.moving": "переміщення",

    "pairs.status.any": "усі статуси",
    "pairs.status.added": "додано",
    "pairs.status.matched": "матч (dry-run)",
    "pairs.status.no_match": "без матчу",
    "pairs.status.error": "помилка",
    "pairs.rule.any": "усі напрямки",
    "pairs.searchPlaceholder": "пошук за назвою/hash…",
    "pairs.th.status": "Статус",
    "pairs.th.rule": "Напрямок",
    "pairs.th.source": "Джерело",
    "pairs.th.target": "Ціль",
    "pairs.th.targetState": "Стан цілі",
    "pairs.th.actions": "Дії",
    "pairs.empty": "Нічого не знайдено",
    "pairs.page": "стор. {page} / {pages}",
    "pairs.count": "усього: {n}",
    "pairs.findTitle": "Знайти на трекерах вручну",
    "pairs.deleteTitle": "Видалити запис зі стану",
    "pairs.deleteConfirm": "Видалити запис зі стану? Торренти в торрент-клієнті не зачіпаються.",
    "pairs.resetNoMatch": "Скинути «без матчу»",
    "pairs.resetNoMatchTitle": "Скинути записи «без матчу», щоб наступний прогін перешукав їх заново",
    "pairs.resetConfirm": "Скинути записи «без матчу» за вибраним фільтром? Наступний прогін перешукає їх заново.",

    "search.title": "Ручний пошук у Prowlarr",
    "search.placeholder": "назва релізу…",
    "search.normalize": "норм.",
    "search.normalizeTitle": "Нормалізувати запит (прибрати теги/рік)",
    "search.indexersAria": "Індексер(и)",
    "search.categoriesAria": "Категорії",
    "search.cat.movies": "Фільми",
    "search.cat.tv": "Серіали",
    "search.cat.audio": "Аудіо",
    "search.cat.books": "Книги",
    "search.useNormalized": "шукати нормалізованим запитом",
    "search.th.name": "Назва",
    "search.th.size": "Розмір",
    "search.th.tracker": "Трекер",
    "search.th.seeders": "Сідери",
    "search.th.date": "Дата",
    "search.th.action": "Дія",
    "search.prompt": "Введіть запит і натисніть «Пошук»",
    "search.searching": "пошук…",
    "search.none": "Немає результатів",
    "search.meta": "запит: «{query}» · знайдено: {count}",
    "search.metaNormalized": " · нормалізований: «{q}»",
    "search.disabled": " (вимк.)",

    "cs.title": "Крос-сід релізу",
    "cs.releaseLabel": "Реліз:",
    "cs.sourceLabel": "Джерельний торрент (у торрент-клієнті)",
    "cs.sourceSearchPlaceholder": "пошук джерела за назвою…",
    "cs.orHash": "або вставте info-hash",
    "cs.dryRun": "dry-run (без додавання)",
    "cs.close": "Закрити",
    "cs.go": "Крос-сідити",
    "cs.none": "нічого не знайдено",
    "cs.pickSource": "Оберіть джерельний торрент або введіть hash",
    "cs.running": "виконується…",
    "cs.runningLong": "виконується… (перевірка може тривати)",
    "cs.result": "Результат:",
    "cs.error": "Помилка:",

    "logs.level.any": "усі рівні",
    "logs.searchPlaceholder": "фільтр по рядку…",
    "logs.auto": "авто",

    "settings.nav.download_client": "Торрент-клієнт",
    "settings.nav.prowlarr": "Prowlarr",
    "settings.nav.rules": "Напрямки",
    "settings.nav.matching": "Матчинг",
    "settings.nav.runtime": "Виконання",
    "settings.nav.state": "Стан",
    "settings.nav.web": "Веб",

    "settings.dc.title": "Торрент-клієнт",
    "settings.dc.test": "Перевірити",
    "settings.dc.typeLabel": "Тип клієнта",
    "settings.dc.note": "Торрент-клієнт, у якому зберігаються і торренти-джерела, і крос-сіди. Напрямки (звідки → куди) задаються на сторінці «Напрямки».",
    "settings.prowlarr.title": "Prowlarr",
    "settings.prowlarr.test": "Перевірити",
    "settings.rules.title": "Напрямки крос-сіду",
    "settings.rules.add": "Додати напрямок",
    "settings.rules.note": "Кожен напрямок: звідки брати торренти-джерела (host трекера або категорія) → куди шукати реліз у Prowlarr (ID індексерів). Можна додавати скільки завгодно напрямків, напр. 1→2, 2→1, 3→1.",
    "settings.rules.empty": "Немає напрямків. Натисніть «Додати напрямок».",
    "settings.matching.title": "Матчинг",
    "settings.runtime.title": "Виконання",
    "settings.state.title": "Стан",
    "settings.web.title": "Веб-інтерфейс",
    "settings.save": "Зберегти",
    "settings.reset": "Скинути",
    "settings.saving": "збереження…",
    "settings.saved": "Збережено",
    "settings.testError": "Помилка",

    "settings.rule.name": "Назва",
    "settings.rule.namePlaceholder": "напр. TrackerA → TrackerB",
    "settings.rule.enabled": "Увімкнено",
    "settings.rule.remove": "Видалити",
    "settings.rule.sourceHost": "Host трекера-джерела",
    "settings.rule.sourceCategory": "Або категорія-джерело",
    "settings.rule.targetIndexers": "Цільові індексери",
    "settings.rule.indexersHelp": "Prowlarr, можна кілька (Ctrl/Cmd)",
    "settings.rule.categories": "Категорії",
    "settings.rule.categoriesPlaceholder": "2000, 5000",
    "settings.rule.targetCategory": "Цільова категорія в клієнті",
    "settings.rule.tag": "Мітка крос-сіду",
    "settings.rule.tagPlaceholder": "cross-seed",
    "settings.rule.unnamed": "(без назви)",

    "field.url": "URL",
    "field.apiKey": "API-ключ",
    "field.searchLimit": "Ліміт результатів",
    "field.requestDelay": "Пауза між запитами (с)",
    "field.searchRetries": "Спроби пошуку",
    "field.compareSizes": "Звіряти розміри",
    "field.ignoreRootFolder": "Ігнорувати кореневу папку",
    "field.sizeTolerance": "Допуск розміру (байт)",
    "field.sizeProbeTolerance": "Допуск метаданих Prowlarr (байт)",
    "field.dryRun": "Dry-run",
    "field.removeOnFailedCheck": "Видаляти при невдалій перевірці",
    "field.autoSync": "Автосинхронізація",
    "field.autoSyncInterval": "Інтервал автосинхр. (год)",
    "field.recheckTimeout": "Таймаут перевірки (с)",
    "field.registerTimeout": "Таймаут реєстрації (с)",
    "field.logFile": "Лог-файл",
    "field.dbPath": "Шлях до бази стану",
    "field.retryNoMatch": "Повторювати пошук без матчу",
    "field.noMatchRetryDays": "Не перешукувати без матчу раніше ніж через (днів)",
    "field.retrySearchErrors": "Повторювати помилки пошуку Prowlarr",
    "field.host": "Host",
    "field.port": "Порт",
    "field.username": "Логін",
    "field.usernameOpt": "Логін (опц.)",
    "field.password": "Пароль",
    "field.passwordOpt": "Пароль (опц.)",
    "field.verifySsl": "Перевіряти SSL",
    "field.urlBase": "URL base",
    "field.useSsl": "Використовувати SSL",
    "field.rpcPath": "RPC-шлях",
    "field.secretToken": "Секретний токен",
    "field.folder": "Папка завантажень",
    "field.appId": "App ID",
    "field.appToken": "App token",
    "field.apiUrl": "API URL",
    "field.torrentFolder": "Тека для .torrent",
    "field.magnetFolder": "Тека для .magnet",
    "field.magnetExtension": "Розширення .magnet",
    "field.saveMagnetFiles": "Зберігати .magnet-файли",
    "field.readOnly": "Лише читання",
    "field.savePath": "Шлях збереження",

    "unit.speed.bps": "B/s",
    "unit.speed.kib": "KiB/s",
    "unit.speed.mib": "MiB/s",
    "unit.speed.gib": "GiB/s",
    "unit.speed.pib": "PiB/s",
    "unit.dur.sec": "с",
    "unit.dur.min": "хв",
    "unit.dur.hour": "год",
  },

  en: {
    "nav.subtitle": "torrent cross-seeding",
    "nav.syncing": "syncing…",
    "nav.lang": "Language",

    "tab.dashboard": "Dashboard",
    "tab.pairs": "Pairs",
    "tab.search": "Search",
    "tab.logs": "Logs",
    "tab.settings": "Settings",

    "dash.sync": "Sync",
    "dash.auto": "auto",
    "dash.autoTitle": "Run synchronization automatically on schedule",
    "dash.run": "Start",
    "dash.stop": "Stop",
    "dash.info": "Info",
    "dash.rulesTitle": "Directions",
    "dash.waiting": "idle",
    "dash.eta": "~{t} left",
    "dash.stats": "added {added} · matched {matched} · no match {no_match} · errors {error} · skipped {skipped}",
    "dash.autoOff": "Auto-sync is off",
    "dash.autoOn": "Auto-sync is on",
    "dash.autoEvery": " · every {hours} h",
    "dash.autoSoon": " · next run imminent",
    "dash.autoNext": " · next in {t}",

    "dash.card.total": "Total",
    "dash.card.totalTitle": "Processed source torrents (state DB records)",
    "dash.card.added": "Added",
    "dash.card.matched": "Match (dry-run)",
    "dash.card.no_match": "No match",
    "dash.card.error": "Errors",
    "dash.configWarn.title": "Config is incomplete — finish setup:",
    "dash.configWarn.link": "Go to settings",

    "dash.info.version": "Version",
    "dash.info.config": "Config",
    "dash.info.db": "State DB",
    "dash.info.log": "Log file",
    "dash.info.lastUpdate": "Last update",
    "dash.info.client": "Torrents in client",
    "dash.info.mode": "Mode",
    "dash.mode.dry": "dry-run",
    "dash.mode.real": "live",

    "dash.rules.rule": "Direction",
    "dash.rules.source": "Source",
    "dash.rules.target": "Target (Prowlarr)",
    "dash.rules.added": "Added",
    "dash.rules.no_match": "No match",
    "dash.rules.error": "Errors",
    "dash.rules.total": "Total",
    "dash.rules.category": "category: {value}",
    "dash.rules.disabled": "off",

    "status.added": "added",
    "status.matched": "match (dry-run)",
    "status.no_match": "no match",
    "status.error": "error",
    "status.skipped": "skipped",

    "state.uploading": "seeding",
    "state.queued": "queued",
    "state.checking": "checking",
    "state.paused": "paused",
    "state.stopped": "stopped",
    "state.downloading": "downloading",
    "state.metadata": "metadata",
    "state.error": "error",
    "state.missingFiles": "missing files",
    "state.moving": "moving",

    "pairs.status.any": "all statuses",
    "pairs.status.added": "added",
    "pairs.status.matched": "match (dry-run)",
    "pairs.status.no_match": "no match",
    "pairs.status.error": "error",
    "pairs.rule.any": "all directions",
    "pairs.searchPlaceholder": "search by name/hash…",
    "pairs.th.status": "Status",
    "pairs.th.rule": "Direction",
    "pairs.th.source": "Source",
    "pairs.th.target": "Target",
    "pairs.th.targetState": "Target state",
    "pairs.th.actions": "Actions",
    "pairs.empty": "Nothing found",
    "pairs.page": "page {page} / {pages}",
    "pairs.count": "total: {n}",
    "pairs.findTitle": "Search trackers manually",
    "pairs.deleteTitle": "Remove record from state",
    "pairs.deleteConfirm": "Remove the record from state? Torrents in the client are not affected.",
    "pairs.resetNoMatch": "Reset no-match",
    "pairs.resetNoMatchTitle": "Reset no-match records so the next run searches them again",
    "pairs.resetConfirm": "Reset no-match records for the current filter? The next run will search them again.",

    "search.title": "Manual search in Prowlarr",
    "search.placeholder": "release name…",
    "search.normalize": "norm.",
    "search.normalizeTitle": "Normalize query (strip tags/year)",
    "search.indexersAria": "Indexer(s)",
    "search.categoriesAria": "Categories",
    "search.cat.movies": "Movies",
    "search.cat.tv": "TV",
    "search.cat.audio": "Audio",
    "search.cat.books": "Books",
    "search.useNormalized": "search with normalized query",
    "search.th.name": "Name",
    "search.th.size": "Size",
    "search.th.tracker": "Tracker",
    "search.th.seeders": "Seeders",
    "search.th.date": "Date",
    "search.th.action": "Action",
    "search.prompt": "Enter a query and press “Search”",
    "search.searching": "searching…",
    "search.none": "No results",
    "search.meta": "query: “{query}” · found: {count}",
    "search.metaNormalized": " · normalized: “{q}”",
    "search.disabled": " (off)",

    "cs.title": "Cross-seed release",
    "cs.releaseLabel": "Release:",
    "cs.sourceLabel": "Source torrent (in the torrent client)",
    "cs.sourceSearchPlaceholder": "search source by name…",
    "cs.orHash": "or paste info-hash",
    "cs.dryRun": "dry-run (do not add)",
    "cs.close": "Close",
    "cs.go": "Cross-seed",
    "cs.none": "nothing found",
    "cs.pickSource": "Select a source torrent or enter a hash",
    "cs.running": "running…",
    "cs.runningLong": "running… (check may take a while)",
    "cs.result": "Result:",
    "cs.error": "Error:",

    "logs.level.any": "all levels",
    "logs.searchPlaceholder": "filter by line…",
    "logs.auto": "auto",

    "settings.nav.download_client": "Torrent client",
    "settings.nav.prowlarr": "Prowlarr",
    "settings.nav.rules": "Directions",
    "settings.nav.matching": "Matching",
    "settings.nav.runtime": "Runtime",
    "settings.nav.state": "State",
    "settings.nav.web": "Web",

    "settings.dc.title": "Torrent client",
    "settings.dc.test": "Test",
    "settings.dc.typeLabel": "Client type",
    "settings.dc.note": "The torrent client that holds both source torrents and cross-seeds. Directions (from → to) are defined on the “Directions” page.",
    "settings.prowlarr.title": "Prowlarr",
    "settings.prowlarr.test": "Test",
    "settings.rules.title": "Cross-seed directions",
    "settings.rules.add": "Add direction",
    "settings.rules.note": "Each direction: where to take source torrents from (tracker host or category) → where to look for the release in Prowlarr (indexer IDs). You can add as many directions as you like, e.g. 1→2, 2→1, 3→1.",
    "settings.rules.empty": "No directions. Click “Add direction”.",
    "settings.matching.title": "Matching",
    "settings.runtime.title": "Runtime",
    "settings.state.title": "State",
    "settings.web.title": "Web interface",
    "settings.save": "Save",
    "settings.reset": "Reset",
    "settings.saving": "saving…",
    "settings.saved": "Saved",
    "settings.testError": "Error",

    "settings.rule.name": "Name",
    "settings.rule.namePlaceholder": "e.g. TrackerA → TrackerB",
    "settings.rule.enabled": "Enabled",
    "settings.rule.remove": "Remove",
    "settings.rule.sourceHost": "Source tracker host",
    "settings.rule.sourceCategory": "Or source category",
    "settings.rule.targetIndexers": "Target indexers",
    "settings.rule.indexersHelp": "Prowlarr, multiple allowed (Ctrl/Cmd)",
    "settings.rule.categories": "Categories",
    "settings.rule.categoriesPlaceholder": "2000, 5000",
    "settings.rule.targetCategory": "Target category in client",
    "settings.rule.tag": "Cross-seed tag",
    "settings.rule.tagPlaceholder": "cross-seed",
    "settings.rule.unnamed": "(unnamed)",

    "field.url": "URL",
    "field.apiKey": "API key",
    "field.searchLimit": "Result limit",
    "field.requestDelay": "Delay between requests (s)",
    "field.searchRetries": "Search retries",
    "field.compareSizes": "Compare sizes",
    "field.ignoreRootFolder": "Ignore root folder",
    "field.sizeTolerance": "Size tolerance (bytes)",
    "field.sizeProbeTolerance": "Prowlarr metadata tolerance (bytes)",
    "field.dryRun": "Dry-run",
    "field.removeOnFailedCheck": "Remove on failed check",
    "field.autoSync": "Auto-sync",
    "field.autoSyncInterval": "Auto-sync interval (h)",
    "field.recheckTimeout": "Check timeout (s)",
    "field.registerTimeout": "Register timeout (s)",
    "field.logFile": "Log file",
    "field.dbPath": "State DB path",
    "field.retryNoMatch": "Retry no-match search",
    "field.noMatchRetryDays": "Do not re-search no-match sooner than (days)",
    "field.retrySearchErrors": "Retry transient Prowlarr search errors",
    "field.host": "Host",
    "field.port": "Port",
    "field.username": "Username",
    "field.usernameOpt": "Username (optional)",
    "field.password": "Password",
    "field.passwordOpt": "Password (optional)",
    "field.verifySsl": "Verify SSL",
    "field.urlBase": "URL base",
    "field.useSsl": "Use SSL",
    "field.rpcPath": "RPC path",
    "field.secretToken": "Secret token",
    "field.folder": "Download folder",
    "field.appId": "App ID",
    "field.appToken": "App token",
    "field.apiUrl": "API URL",
    "field.torrentFolder": ".torrent folder",
    "field.magnetFolder": ".magnet folder",
    "field.magnetExtension": ".magnet extension",
    "field.saveMagnetFiles": "Save .magnet files",
    "field.readOnly": "Read only",
    "field.savePath": "Save path",

    "unit.speed.bps": "B/s",
    "unit.speed.kib": "KiB/s",
    "unit.speed.mib": "MiB/s",
    "unit.speed.gib": "GiB/s",
    "unit.speed.pib": "PiB/s",
    "unit.dur.sec": "s",
    "unit.dur.min": "min",
    "unit.dur.hour": "h",
  },
};

const STATE_KEY = {
  uploading: "state.uploading",
  stalledUP: "state.uploading",
  forcedUP: "state.uploading",
  queuedUP: "state.queued",
  checkingUP: "state.checking",
  pausedUP: "state.paused",
  stoppedUP: "state.stopped",
  downloading: "state.downloading",
  stalledDL: "state.downloading",
  metaDL: "state.metadata",
  queuedDL: "state.queued",
  checkingDL: "state.checking",
  pausedDL: "state.paused",
  stoppedDL: "state.stopped",
  error: "state.error",
  missingFiles: "state.missingFiles",
  moving: "state.moving",
};

const LANG_NAMES = { uk: "Українська", en: "English" };
const DEFAULT_LANG = "en";
const LS_KEY = "crosseedarr.lang";

function detectLang() {
  const saved = localStorage.getItem(LS_KEY);
  if (saved && I18N[saved]) return saved;
  const nav = (navigator.language || "").toLowerCase();
  if (nav.startsWith("en")) return "en";
  return DEFAULT_LANG;
}

let LANG = DEFAULT_LANG;

function t(key, vars) {
  const dict = I18N[LANG] || I18N[DEFAULT_LANG];
  let s = dict[key];
  if (s == null) s = I18N[DEFAULT_LANG][key];
  if (s == null) return key;
  if (vars) {
    for (const [k, v] of Object.entries(vars)) {
      s = s.split("{" + k + "}").join(String(v));
    }
  }
  return s;
}

function stateLabel(code, human) {
  const key = STATE_KEY[code];
  if (key) return t(key);
  return human || code || "";
}

function applyStaticI18n(root) {
  root = root || document;
  root.querySelectorAll("[data-i18n]").forEach((el) => {
    el.textContent = t(el.dataset.i18n);
  });
  root.querySelectorAll("[data-i18n-title]").forEach((el) => {
    el.setAttribute("title", t(el.dataset.i18nTitle));
  });
  root.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    el.setAttribute("placeholder", t(el.dataset.i18nPlaceholder));
  });
  root.querySelectorAll("[data-i18n-aria-label]").forEach((el) => {
    el.setAttribute("aria-label", t(el.dataset.i18nAriaLabel));
  });
}

function updateLangUi() {
  const cur = document.getElementById("lang-current");
  if (cur) cur.textContent = LANG_NAMES[LANG] || LANG;
  document.querySelectorAll("[data-lang]").forEach((el) => {
    el.classList.toggle("active", el.dataset.lang === LANG);
  });
}

function setLang(lang) {
  if (!I18N[lang]) return;
  LANG = lang;
  localStorage.setItem(LS_KEY, lang);
  document.documentElement.lang = lang;
  applyStaticI18n();
  updateLangUi();
  window.dispatchEvent(new CustomEvent("langchange", { detail: { lang } }));
}

function initI18n() {
  LANG = detectLang();
  document.documentElement.lang = LANG;
  applyStaticI18n();
  updateLangUi();
  document.querySelectorAll("[data-lang]").forEach((el) => {
    el.addEventListener("click", (e) => { e.preventDefault(); setLang(el.dataset.lang); });
  });
}

window.t = t;
window.stateLabel = stateLabel;
window.setLang = setLang;
window.getLang = () => LANG;

initI18n();

