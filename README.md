# crosseedarr

[![Docker Hub](https://img.shields.io/badge/docker%20hub-andrey4korop%2Fcrosseedarr-2496ed?logo=docker&logoColor=white)](https://hub.docker.com/r/andrey4korop/crosseedarr)
[![GitHub](https://img.shields.io/badge/github-andrey4korop%2Fcrosseedarr-24292f?logo=github)](https://github.com/andrey4korop/crosseedarr)

Утиліта крос-сідингу (cross-seeding) на Python 3: бере торренти з трекера **A**
в активному торрент-клієнті, шукає ті самі релізи на трекері **B** через Prowlarr,
звіряє списки файлів (імена + розміри) і при збігу додає цільовий торрент у
той самий клієнт із тим самим `savepath`, робить `recheck` і ставить на роздачу —
без повторного завантаження.

Підтримувані клієнти (селектор у секції `download_client`): qBittorrent,
Transmission, Vuze, rTorrent, Deluge, Hadouken, Flood, RQBit, uTorrent, Aria2,
Synology Download Station, Freebox Download і Blackhole (тека для `.torrent`).
Веб-інтерфейс двомовний — українська (типова) та англійська.

## Як це працює

1. Логін у торрент-клієнт (через абстракцію `torrent_client`).
2. Згідно з **напрямками (rules)**: для кожного правила вибираються торренти-джерела,
   що належать трекеру-джерелу (по `source_tracker_host` або `source_category`),
   які вже повністю на диску.
3. Пошук по назві релізу в Prowlarr, обмежено цільовими `target_indexer_ids` (і `target_categories`),
   якщо задані. Запит нормалізується для кращого співпадіння.
4. Завантаження `.torrent` кандидатів і локальний розбір → порівняння списків файлів.
5. При збігу — додавання цільового торрента з тим самим `savepath`, категорією/мітками
   з правила (`target_category`, `target_tag`), з копіюванням міток джерела, потім recheck + start.
6. Стан (по кожному напрямку окремо, складний ключ `source_hash, rule_id`) зберігається в SQLite.

## Встановлення

Потрібен **Python 3.10+**.

```bash
git clone https://github.com/andrey4korop/crosseedarr.git crosseedarr
cd crosseedarr
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp config.example.yaml config.yaml
# відредагуйте config.yaml: ключ Prowlarr та підключення торрент-клієнта
```

## Запуск

```bash
# перевірка без змін у торрент-клієнті
python -m crosseedarr --config config.yaml --dry-run

# бойовий запуск
python -m crosseedarr --config config.yaml
```

Cron (кожні 30 хв):

```cron
*/30 * * * * cd /path/to/crosseedarr && .venv/bin/python -m crosseedarr --config config.yaml >> sync.log 2>&1
```

Вбудована автосинхронізація: увімкніть `runtime.auto_sync: true` і задайте
`runtime.auto_sync_interval_hours` (години, мінімум 1, типово 24). Поки запущено `web`,
сервер сам періодично запускає прогони; інтервал і перемикач можна змінювати з
веб-UI без перезапуску. Час останнього прогону зберігається в БД стану, тому
перезапуск `web`/контейнера не скидає відлік до наступного запуску. Після оновлення
зі старої версії відлік береться з останнього запису в БД стану, тож не потрібно
чекати ще один повний інтервал. Для одноразових запусків без веб-сервера — CLI або cron.

## Веб-інтерфейс

```bash
python -m crosseedarr web --config config.yaml
# за замовчуванням http://<web.host>:<web.port> (0.0.0.0:8085)
# перевизначити: --host 127.0.0.1 --port 8090 [--debug]
```

Вкладки:

- **Огляд** — підсумкові лічильники (зв'язано / у черзі / без збігу / усього) і статус підключень.
  Кнопки «Запустити»/«Стоп», перемикач **«авто»** (швидко вмикає/вимикає автосинхронізацію,
  що зберігається в `runtime.auto_sync`) та рядок стану з інтервалом і часом до наступного запуску.
- **Зв'язки** — таблиця оброблених джерел зі станом цільового торрента в торрент-клієнті
  (роздається/завантажується, сид/пір, ratio, швидкість), пошуком, фільтром по статусу
  та напрямку (`rule_id`/`rule_name`), з пагінацією.
  Для записів зі статусом `no_match` чи `error` додається кнопка «Знайти на трекерах» — переходить
  на вкладку **Пошук** з автоматичним заповненням назви релізу, нормалізованим пошуком та
  попереднім вибором цільових індексерів/категорій відповідного напрямку.
- **Пошук** — ручний пошук у Prowlarr по вибраних індексерах/категоріях, з опцією
  нормалізації запиту, результати з розміром/сідерами/датою та кнопкою крос-сіду.
  Можна також перейти напряму за посиланням `#/search?q=назва&rule=rule_id`.
- **Логи** — останні записи логу з фільтром по рівню та авто-оновленням.
- **Налаштування** — редагування ключових полів `config.yaml` (секрети маскуються і не
  перезаписуються порожніми) та кнопки перевірки з'єднань з торрент-клієнтом і Prowlarr.

Кожна вкладка має адресу в hash-роутері (`#/`, `#/pairs`, `#/search`, `#/logs`,
`#/settings`), тож сторінки можна закладати й перезавантажувати.

Інтерфейс двомовний: перемикач мови (**uk** / **en**) у шапці; вибір зберігається
в `localStorage` і застосовується при наступних відкриттях. Числові одиниці розміру
показуються латиницею (`KiB`, `MiB`, …), часові — локалізуються.

### Сторінки налаштувань

«Налаштування» розбиті на **окремі сторінки — по одній на секцію `config.yaml`**
(ліворуч бічна навігація, URL змінюється, незбережені правки не зникають при переходах):

| URL | Секція |
|---|---|
| `#/settings/download_client` | вибір активного торрент-клієнта та його підключення |
| `#/settings/prowlarr` | підключення Prowlarr, індексери, категорії, ретраї |
| `#/settings/rules` | **напрямки** крос-сіду (список правил з відки → куди) |
| `#/settings/matching` | правила звірки файлів |
| `#/settings/runtime` | dry-run, таймаути, лог-файл |
| `#/settings/state` | база стану, повтори |
| `#/settings/web` | хост/порт/авторизація веб-інтерфейсу |

Сторінка `download_client` має селектор **типу клієнта**, під який динамічно показуються
лише релевантні поля (host/port/url_base/use_ssl/username/password тощо). Фільтрація «звідки/куди»
тепер задається на сторінці **Напрямки** (окремо для кожного правила).

**Збереження працює лише для поточної сторінки**: кнопка «Зберегти» надсилає
`PUT /api/config` тільки з секцією, яку зараз відкрито — решта `config.yaml` не чіпається.
Сторінки свідомо статичні (не генеруються зі схеми), тож кожну можна розширювати
окремо: додати картку, таблицю чи кнопку в `web/templates/index.html`.

Кнопка **Крос-сідити** на рядку результату відкриває модалку: вибір джерельного торрента
(або вставлення info-hash) і перемикач dry-run; завдання виконується у фоні,
результат показується по завершенню. Авторизація — опційна HTTP Basic
(`web.username` / `web.password`); якщо не задані, доступ відкритий (у лог пишеться попередження).

## Docker

Готовий образ у Docker Hub (`linux/amd64` + `linux/arm64`):

```bash
docker pull andrey4korop/crosseedarr:latest

docker run -d --name crosseedarr --restart unless-stopped \
  -p 8085:8085 \
  -v "$PWD/data:/data" \
  andrey4korop/crosseedarr:latest
# UI: http://localhost:8085
```

Запуск через `docker compose` (рекомендовано):

```bash
mkdir -p data
cp config.example.yaml data/config.yaml
# відредагуйте data/config.yaml: ключ Prowlarr та підключення торрент-клієнта
docker compose up -d
# UI: http://localhost:8085
```

Збірка образу локально (без Hub):

```bash
docker build -t crosseedarr .
```

`data/` монтується у `/data` — робочу теку контейнера (`config.yaml`, база стану, логи);
конфіг передається як `--config /data/config.yaml`.

Запуск без compose:

```bash
docker run -d --name crosseedarr --restart unless-stopped \
  -p 8085:8085 \
  -v "$PWD/data:/data" \
  andrey4korop/crosseedarr:latest web --config /data/config.yaml
```

CLI-синхронізація (разовий прогін):

```bash
docker run --rm -v "$PWD/data:/data" \
  andrey4korop/crosseedarr:latest --config /data/config.yaml
```

Опис для сторінки в Docker Hub — у [`DOCKERHUB.md`](DOCKERHUB.md);
релізний скрипт (збірка + push + smoke-тест) — [`scripts/release-docker.sh`](scripts/release-docker.sh).

Реліз на Docker Hub: `./scripts/release-docker.sh 0.1.4` (потрібні `docker login` і builder
`crosseedarr-builder`, створюється автоматично).

Дрібниці:

- Контейнер працює від непривілейованого користувача `app` (uid 1000); теку `data/`
  створюйте з правами цього uid (типово збігається з користувачем хоста).
- Усі підключення й ключі задаються прямо в `config.yaml`; сам `config.yaml` у репозиторій
  не додається (він у `.gitignore`).
- У браузері жодних зовнішніх запитів: Bootstrap та іконки вбудовані в образ.

## Торрент-клієнти

Джерелом істини для торрентів-джерел та куди додається крос-сід є один активний клієнт,
що задається секцією `download_client` (`type` + поля).

| `type` | Клієнт | Підключення | Force recheck |
|---|---|---|---|
| `qbittorrent` | qBittorrent | `url`, `username`, `password`, `verify_ssl` | так |
| `transmission` | Transmission | `host`, `port`, `url_base`, `use_ssl`, `username`, `password` | так (`torrent-verify`) |
| `aria2` | Aria2 | `host`, `port`, `rpc_path`, `use_ssl`, `secret_token` | ні (чекає завершення) |
| `flood` | Flood | `host`, `port`, `url_base`, `use_ssl`, `username`, `password` | так |
| `rqbit` | RQBit | `host`, `port`, `url_base`, `use_ssl`, `username`, `password`, `api_key` | так |
| `utorrent` | uTorrent | `host`, `port`, `url_base`, `use_ssl`, `username`, `password` | так |
| `downloadstation` | Synology Download Station | `host`, `port`, `url_base`, `use_ssl`, `username`, `password`, `folder` | ні (авто) |
| `vuze` | Vuze | `host`, `port`, `url_base`, `use_ssl`, `username`, `password` | так (`torrent-verify`) |
| `rtorrent` | rTorrent | `host`, `port`, `url_base`, `use_ssl`, `username`, `password` | так (`d.check_hash`) |
| `deluge` | Deluge | `host`, `port`, `url_base`, `use_ssl`, `username`, `password` | так (`core.force_recheck`) |
| `hadouken` | Hadouken | `host`, `port`, `url_base`, `use_ssl`, `username`, `password` | так (`webui.perform`) |
| `freebox` | Freebox Download | `host`, `port`, `api_url`, `use_ssl`, `app_id`, `app_token`, `verify_ssl` | ні (stop/start) |
| `blackhole` | Blackhole (тека) | `torrent_folder`, `magnet_file_folder`, `magnet_file_extension`, `save_magnet_files`, `read_only`, `save_path` | ні |

`vuze` використовує Transmission-сумісний JSON-RPC, тому потребує увімкненого
Transmission-плагіна Vuze. `rtorrent` працює через XML-RPC (шлях `/RPC2`).
`blackhole` не має живого клієнта: він лише кладе `.torrent` у `torrent_folder`
(решта операцій, окрім `delete`, є no-op; `recheck`/`start`/`is_complete` нічого не роблять).
`freebox` використовує Freebox OS API з підписом HMAC-SHA1 (`app_id` + `app_token`).

Фільтри джерела/цілі визначаються в кожному напрямку `rules[]`. Поля в
`download_client` не містять фільтрів — всі фільтри перенесено
до секції `rules`.

Абстракція живе у `crosseedarr/torrent_client.py` (`BaseTorrentClient`), реалізації — у
`crosseedarr/clients/`, вибір — у `crosseedarr/client_factory.py`. Стан торрента
нормалізується через `is_complete` / `is_checking` / `is_error`, а `recheck`/`start`/`delete`
кожен адаптер виконує своїм способом.

## Напрямки (rules)

Крос-сід задається списком **напрямків** — кожне правило описує, торренти якого
джерела брати і куди шукати відповідник. Можна мати скільки завгодно правил,
напр. `1 → 2`, `2 → 1`, `3 → 1`:

```yaml
rules:
  - id: "TrackerA-to-TrackerB"
    name: "TrackerA → TrackerB"
    enabled: true
    source_tracker_host: "TrackerA"    # або source_category
    target_indexer_ids: [5]          # id трекера-цілі в Prowlarr
    target_categories: [2000, 5000]  # опційно; [] — без фільтра
    target_category: ""              # куди класти крос-сід у клієнті
    target_tag: "cross-seed"
  - id: "TrackerB-to-TrackerA"
    name: "TrackerB → TrackerA"
    enabled: true
    source_tracker_host: "TrackerB"
    target_indexer_ids: [4]
    target_categories: [2000, 5000]
    target_category: ""
    target_tag: "cross-seed"
```

Для кожного правила потрібно задати **або** `source_tracker_host`, **або**
`source_category`, і непорожній `target_indexer_ids`. `id` має бути унікальним
(якщо порожній — згенерується з `name`). Стан зберігається окремо на пару
`(source_hash, rule_id)`, тож один джерельний торрент може брати участь у
кількох напрямках одночасно.

### Повторний пошук «без матчу»

Записи зі статусом `no_match` за замовчуванням перешукуються на кожному прогоні
(`state.retry_no_match: true`). Якщо джерел багато, це десятки зайвих запитів
до Prowlarr (із `prowlarr.request_delay` 5 с — хвилини на прогін).

`state.no_match_retry_days: 7` вводить затримку: записи `no_match`, новіші за
7 днів, не перешукуються. Щоб перевірити їх раніше — кнопка «Скинути «без
матчу»» на вкладці «Зв'язки» (або видалити запис вручну).

## Конфіг

Детально — у `config.example.yaml`. Ключове:

| Поле | Опис |
|------|------|
| `download_client.type` | активний торрент-клієнт (див. таблицю вище); відсутній — qBittorrent |
| `download_client.*` | підключення активного клієнта: `host` / `port` / `url_base` / `use_ssl` / `username` / `password` / `timeout`; для `freebox` — `api_url` / `app_id` / `app_token` / `verify_ssl`; для `blackhole` — `torrent_folder` / `magnet_file_folder` / `magnet_file_extension` / `save_magnet_files` / `read_only` / `save_path` |
| `rules[]` | список напрямків крос-сіду: `id`, `name`, `enabled`, `source_tracker_host` або `source_category`, `target_indexer_ids`, `target_categories`, `target_category`, `target_tag` |
| `prowlarr.url`, `prowlarr.api_key` | підключення Prowlarr |
| `prowlarr.request_delay` / `search_retries` | пауза між запитами / спроби при HTTP 400/429/5xx |
| `matching.ignore_root_folder`, `matching.compare_sizes` | правила звірки файлів |
| `matching.size_tolerance_bytes` | допуск до розміру з Prowlarr: якщо різниця менша — метадані вважаються точними |
| `matching.size_probe_tolerance_bytes` | якщо Prowlarr показує розмір з такою похибкою (типово 64 MiB), завантажуємо `.torrent` і звіряємо реальні файли; фінальна звірка завжди точна |
| `state.db_path`, `state.retry_no_match` | база стану та повтори пошуку |
| `state.no_match_retry_days` | не перешукувати «без матчу» раніше ніж через N днів (0 = перешукувати на кожному прогоні) |
| `state.retry_search_errors` | повторювати на наступному прогоні тимчасові помилки пошуку Prowlarr (`HTTP 400/429/5xx для пошуку`); інші `error` лишаються фінальними |
| `runtime.dry_run`, `runtime.recheck_timeout_sec`, `runtime.register_timeout_sec`, `runtime.remove_on_failed_check`, `runtime.log_file`, `runtime.auto_sync`, `runtime.auto_sync_interval_hours` | параметри запуску |
| `web.host` / `web.port` / `web.username` / `web.password` | веб-інтерфейс |

Значення `${VAR}` у конфізі підставляються зі змінних середовища (необов'язково — можна
вписати значення прямо в `config.yaml`).

## Залежності

`requests`, `PyYAML`, `ruamel.yaml` (збереження `config.yaml` зі збереженням коментарів),
`flask` (веб-інтерфейс). Встановлюються з `requirements.txt`.

## Тести

```bash
python -m unittest discover -s tests
```

Набір покриває нові адаптери (rTorrent, Deluge, Hadouken, Freebox, Blackhole,
Vuze) із замоканим HTTP — мережа не потрібна.

## Структура проєкту

```text
crosseedarr/
├── crosseedarr/
│   ├── __main__.py          # CLI: sync | web
│   ├── core.py              # логіка крос-сіду (пошук, звірка, додавання)
│   ├── runner.py            # менеджер запусків + автосинхронізація
│   ├── prowlarr.py          # клієнт Prowlarr
│   ├── matcher.py           # звірка списків файлів
│   ├── state.py             # стан у SQLite
│   ├── torrent.py           # bencode / розбір .torrent
│   ├── config.py            # читання/запис і валідація config.yaml
│   ├── torrent_client.py    # абстракція BaseTorrentClient
│   ├── client_factory.py    # вибір адаптера за типом
│   ├── clients/             # адаптери торрент-клієнтів
│   ├── logger.py            # налаштування логування
│   └── web/                 # Flask API + статичний UI (index.html, app.js, i18n.js)
│       └── static/vendor/   # локальні Bootstrap 5.3.3 та bootstrap-icons (без CDN)
├── tests/                   # unittest-набір
├── config.example.yaml      # шаблон конфігу
├── Dockerfile               # образ (python:3.12-slim-bookworm)
├── docker-compose.yml       # запуск веб-UI з томом ./data
├── docker-entrypoint.sh     # створення config.yaml з прикладу при першому запуску
├── scripts/release-docker.sh # збірка + push у Docker Hub + smoke-тест
├── DOCKERHUB.md             # опис образу для сторінки в Docker Hub
├── .dockerignore
├── requirements.txt
└── README.md
```

## Файли, які не додаються в репозиторій

Локальні та чутливі файли не комітяться — вони перелічені у `.gitignore`:

```gitignore
.venv/          # віртуальне середовище
config.yaml     # локальний конфіг із секретами
*.db            # база стану
*.log           # логи
data/           # дані контейнера (Docker)
__pycache__/    # байткод Python
```

`config.yaml` містить секрети, тож у репозиторій потрапляє лише `config.example.yaml`.

## Обмеження

- Лише v1 torrent (SHA1 infohash).
- Потрібен `.torrent`, а не лише magnet (magnet-результати пропускаються).
- Цільовий торрент має вказувати на ті самі дані через `savepath` джерела.
- Крос-сід вимагає, щоб клієнт умів перевірити локальні дані (recheck) і підтвердити
  `progress ≈ 1.0`. Recheck викликається явно для qBittorrent, Transmission, Vuze,
  rTorrent, Deluge, Hadouken, Flood, RQBit, uTorrent; для Aria2, Download Station і
  Freebox покладається на автоперевірку клієнта.
- `blackhole` не є живим клієнтом: він лише пише `.torrent` у теку, тому не може бути
  джерелом і не виконує recheck — самостійного крос-сіду не робить.
