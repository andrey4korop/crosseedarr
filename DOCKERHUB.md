# crosseedarr

**Крос-сід торрентів між приватними трекерами: Prowlarr + qBittorrent, з веб-інтерфейсом.**

`crosseedarr` бере торрент із одного трекера (напр. UDP-трекера), знаходить той самий
контент на іншому трекері через Prowlarr і додає крос-сід у твій торрент-клієнт.
Керується через веб-інтерфейс у браузері — без SSH у контейнер і без ручного
редагування YAML.

---

## Можливості

- **Джерело — твій торрент-клієнт.** Торренти беруться з qBittorrent (підтримується й Transmission), фільтр — за трекером, тегом та текстом.
- **Пошук — Prowlarr.** Матч підбирається за іменем + розміром (плюс запас на неоднозначні назви); підтримано `tv`/`movie`-категорії та індексери з `TorrentPotato` та `*.torrent` URL.
- **Крос-сід одним кліком.** Від джерела до цілі — вручну (кнопка «Крос-сідити») або масово за правилами-напрямками.
- **Правила-напрямки.** Напр. `toloka → utp`: для кожного торрента з трекера A шукається відповідник на трекері B, збережений стан не дублюється.
- **Стан і статистика.** БД SQLite: що додано, що без матчу, що пропущено; підсумки по правилах і по трекерах.
- **Захист від повторних пошуків.** `state.no_match_retry_days` — не перешуковувати «без матчу» раніше ніж через N днів (економія часу Prowlarr).
- **Dry-run.** `--dry-run` або перемикач у модалці: знайти й показати матч, нічого не додаючи в клієнт.
- **Автосинхронізація.** Раз на N годин (за замовчуванням — вимкнено), з журналом і кнопкою «Запустити зараз».
- **Опційний HTTP Basic** на веб-інтерфейсі.
- **Без зовнішніх залежностей у браузері.** Bootstrap та іконки вбудовані в образ — працює в ізольованій мережі.

## Швидкий старт

```bash
docker run -d --name crosseedarr --restart unless-stopped \
  -p 8085:8085 \
  -v "$PWD/data:/data" \
  andrey4korop/crosseedarr:latest
```

Відкрий <http://localhost:8085> — на першому запуску `config.yaml` створюється з
прикладу, ключ Prowlarr і підключення торрент-клієнта задаються прямо у веб-UI
(сторінки **«Підключення»** та **«Напрямки»**).

### docker compose

```yaml
services:
  crosseedarr:
    image: andrey4korop/crosseedarr:latest
    container_name: crosseedarr
    restart: unless-stopped
    ports:
      - "8085:8085"
    volumes:
      - ./data:/data
```

```bash
mkdir -p data && docker compose up -d
```

## Налаштування

Усе живе у `/data/config.yaml` (том `data/` на хості). Мінімум, який треба заповнити:

```yaml
prowlarr:
  url: "http://10.0.0.10:9696"
  api_key: "<ключ Prowlarr>"      # Settings → General → API Key

download_client:
  type: "qbittorrent"
  url: "http://10.0.0.20:8080"
  username: "<користувач>"
  password: "<пароль>"
  verify_ssl: false

rules:
  - name: "toloka → utp"
    source_trackers: ["tracker.toloka.to"]
    target_trackers: ["tracker.utorrent.com"]
```

Ключ Prowlarr і пароль зберігаються лише у вашому `config.yaml` — у змінних
середовища образ не читає жодних секретів.

Корисні параметри:

| Параметр | Тип | Опис |
|---|---|---|
| `state.no_match_retry_days` | int | Не перешуковувати «без матчу» раніше ніж через N днів (0 — вимкнено) |
| `state.retry_no_match` | bool | Дозволити повторний пошук джерел без матчу |
| `prowlarr.request_delay` | int | Пауза між запитами до Prowlarr, с |
| `runtime.auto_sync` | bool | Автосинхронізація за розкладом |
| `runtime.auto_sync_interval_hours` | int | Інтервал автосинхронізації, год |
| `web.username` / `web.password` | str | HTTP Basic для UI (якщо обидва порожні — доступ відкритий) |

## CLI (без веб-UI)

```bash
# разовий прогін у dry-run: нічого не додає в клієнт
docker run --rm -v "$PWD/data:/data" andrey4korop/crosseedarr:latest \
  --config /data/config.yaml --dry-run

# бойовий прогін
docker run --rm -v "$PWD/data:/data" andrey4korop/crosseedarr:latest \
  --config /data/config.yaml
```

## Теги образу

| Тег | Що це |
|---|---|
| `latest` | останній реліз із гілки `main` |
| `0.1.3` | конкретний реліз (семвер) |

Архітектури: `linux/amd64`, `linux/arm64` (NAS на ARM).

## Корисні посилання

- Репозиторій: <https://github.com/andrey4korop/crosseedarr>
- Баг-репорти: <https://github.com/andrey4korop/crosseedarr/issues>

---

## Для супровідника: публікація

### Короткий опис (поле «Short description», ≤125 символів)

```
Крос-сід торрентів між приватними трекерами: Prowlarr + qBittorrent, веб-UI, готовий Docker-образ
```

### Поля на сторінці репозиторію Docker Hub

| Поле | Значення |
|---|---|
| Назва репозиторію | `crosseedarr` (namespace — ваш Hub-логін) |
| Опис | файл `DOCKERHUB.md` цілком (Markdown) |
| Ліцензія | оберіть у списку Hub (у репозиторії ще немає файлу `LICENSE` — варто додати) |
| Категорії | `utilities` |
| Автоматичний білд | можна ввімкнути з `Dockerfile` у гілці `main` |

### Команда релізу

```bash
docker login                                   # токен Hub з правом write
./scripts/release-docker.sh 0.1.3             # тести → збірка amd64+arm64 → push → smoke-тест
```

Скрипт створює builder `crosseedarr-builder` (driver `docker-container`), якщо його ще немає.
Для ARM-систем на хості потрібен QEMU: `docker run --rm --privileged tonistiigi/binfmt --install arm64`.

Ручна збірка без скрипта:

```bash
docker buildx build --platform linux/amd64,linux/arm64 \
  -t andrey4korop/crosseedarr:0.1.3 \
  -t andrey4korop/crosseedarr:latest --push .
```

