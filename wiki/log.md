# Журнал вики (log)

Append-only журнал **операций вики** (ingest / query / lint), не история кода.
История разработки проекта — [pages/changelog.md](pages/changelog.md).
Формат: `## [ГГГГ-ММ-ДД] <ingest|query|lint> | <тема>` + пункты; парсится
`grep "^## \[" log.md | tail -5`. Только дописывать, прошлые записи не править.

## [2026-09-17] ingest | Bootstrap вики

- Восстановлен changelog по `git` (267 коммитов) → [pages/changelog.md](pages/changelog.md).
- Созданы страницы: overview, state, api, scheduler, data-sources, monitoring,
  frontend, rating, checks, proxy-server, routing, infra, quality, sources-docs.
- Схема ведения вики перенесена в `AGENTS.md`; `index.md` оставлен чистым
  каталогом; `log.md` отведён под журнал операций — устранено дублирование
  истории (`log.md` ↔ `changelog.md` ↔ `git`).
- Зафиксирован незакоммиченный MITM-reconnect fix и список открытых дефектов →
  [pages/wip.md](pages/wip.md).

## [2026-09-17] ingest | MITM-reconnect fix и синхронизация ревизии

- Коммит `f18b8b5` (свежее соединение на каждую MITM-цель) влит в вики →
  [checks](pages/checks.md), [changelog](pages/changelog.md); из
  [wip](pages/wip.md) убран как закрытый.
- `.gitignore` поглотил `dataN/` (коммит `b028d67`); `data0/` больше не
  числится незакоммиченным.
- `commit` во frontmatter всех страниц поднят до `b028d67`; исправлены
  расхождения (источников 23, тест-модулей 38) и stale-утверждения в `AGENTS.md`
  (66 модулей, ~30 миксинов, 11 handler-модулей, no-op pre-commit).

## [2026-09-17] ingest | Разбиение модулей по arch-тестам + security

- Устранены нарушения arch-тестов: разбиты `handlers/traffic.py` (808→240, на
  `traffic_common/_detail/_report/_summary.py`), `handlers/proxy.py` (groups),
  `check_validation.py` (helpers), `check_rating.py` (apply), `state_persistence.py`
  (working), `db.py` (writer), `proxy_runner.py` (http), `switch_history.py`
  (stats); новые миксины внесены в [state](pages/state.md).
- `_summary_payload` разбит на хелперы — CC в норме; writer-классы — в `db_writer.py`.
- Security: добавлены `# nosec` с обоснованиями (B608/B104); `bandit`/`pip-audit`
  скипаются при отсутствии. `--coverage` теперь enforced (`--cov-fail-under=58`),
  coverage-arch-тест помечен `slow` (устранено «зависание»). Детали —
  [quality](pages/quality.md).
- `MODULES.md` пересобран: **78 модулей** (`./test.sh --map`).
- Прогоны: `./test.sh` 620/620, `--quality` 90/90, `--security` 16/16,
  покрытие 62% (baseline 58); сервис перезапущен `systemctl restart huntproxy`,
  все эндпоинты живы.
- Ревизии кода: `dda115f` (тест-инфра), `06630a5` (рефакторинг); frontmatter
  страниц поднят до `06630a5`.

## [2026-09-17] ingest | Пинг: итоговый маршрут vs пинг канала

- Основной пинг в шапке больше не переключается на канал: `_ping_source`
  (`hunt/proxy_ping.py:75`) отдаёт приоритет активному прокси клиентского
  трафика, канал исключён из основного источника.
- Пинг канала измеряется параллельно (`_ping_channel_once`, `:179`) и отдаётся
  в `proxy/ping.channel` (`_channel_ping_status`, `:214`) и в
  `GET /api/channel/status.ping` (`hunt/channel.py:201`); фронт показывает его
  в чипе канала «Канал: host:port · Nms» (`web/js/app.js:269`).
- Обновлены [monitoring](pages/monitoring.md), [data-sources](pages/data-sources.md),
  [state](pages/state.md), [frontend](pages/frontend.md), [api](pages/api.md).
- Проверка на живом сервисе: `proxy/ping.source=pool` (107.167.18.122:443) при
  канале `custom:tor` (192.168.237.2:9050), `channel.latency=336ms`;
  `./test.sh` 623/623. Незакоммичено; `commit` frontmatter — при коммите.

## [2026-09-17] ingest | Достроены arch-тесты: God Object и границы импортов

- `TestMixinCount` (`tests/test_architecture.py`) — бюджет числа прямых баз
  `HuntState` (`MAX_MIXIN_COUNT`, стало 31; константа раньше не использовалась).
- `TestImportBoundaries` — `test_no_circular_imports` (ацикличность графа
  `hunt/`, включая lazy-импорты) и `test_leaf_modules_have_no_hunt_dependencies`
  (`LEAF_MODULES`: conn/models/router/constants/geo/domain_parser).
- Найден и устранён реальный цикл `hunt.scheduler → hunt.task_executor →
  hunt.scheduler`: `task_executor` импортирует `ScheduleEntry` из
  `hunt/schedule_entry.py`, а не из `hunt/scheduler.py`.
- [quality](pages/quality.md): список arch-проверок и пороги приведены к факту;
  снят устаревший тезис «arch блокировали бы всё» (в `AGENTS.md` тоже);
  зафиксировано, что F401/F841/E722 пока не enforced (2× F401 backlog).
- Прогоны: `./test.sh --arch` 9/9, `./test.sh` 623/623. Незакоммичено.

## [2026-09-17] ingest | Мёртвый код и монолиты закрыты тестами

- Мёртвый код: убраны 10 неиспользуемых импортов (`handlers/interception.py`,
  `handlers/proxy.py`, `state.py`, `state_persistence.py`); ruff F401/F841/E722
  теперь 0 и enforced тестом `TestNoDeadCode`.
- Монолиты: `MAX_FILE_LINES = 500` — глобальный потолок **для любого** файла
  `hunt/` (`test_no_file_exceeds_global_limit`), а не только зарегистрированных;
  `MAX_LINES` остаётся персональными лимитами без «гниющих» цифр в комментариях.
- Прогоны: `./test.sh --arch` 10/10, `./test.sh` 623/623. Незакоммичено.

## [2026-09-17] ingest | Пропущенные тесты стали видимыми

- `_LiveReporter` (`tests/conftest.py`) теперь печатает блок «Skipped» с причиной
  каждого пропуска (включая команду установки: `pip install bandit` и т.п.),
  а не только счётчик. Молчаливый «зелёный» прогон при отсутствии инструмента
  исключён.
- Учитываются скипы на фазе `setup` (`skipif`/`importorskip`) и падения setup —
  раньше они не попадали в отчёт вовсе.
- Проверено: синтетический прогон репортёра выводит причины; `./test.sh`
  623/623. [quality](pages/quality.md) дополнена. Незакоммичено.
## [2026-09-18] ingest | Прогресс >100%: двойной запуск, ручной Hunt, интернет-гейт

- Диагностика по боевым `stats.db` (`/opt/huntproxy/data`): `checked` 162336
  при `checking_total` 81351 = ровно 2×; в событиях два запуска
  `proxy_check` с интервалом 1с (08:08:09/08:08:10), а также наложение
  scheduler `proxy_check` и ручного Hunt (`hunt.start` 19:37:00 при
  активном proxy_check с 19:31:11). Причина — неатомарный `_try_launch`
  (await `is_internet_alive` между проверкой и регистрацией в
  `_running_tasks`) и общие счётчики `_validate_all`.
- Правки (в рабочем дереве, незакоммичено):
  - `_launch_lock` — атомарный запуск; `_drain_queue` не запускает при паузе;
  - `hunt/scheduler_guard.py` — `cancel_all`, `_cancel_check_tasks`,
    `_internet_gate` (пауза и остановка проверок без интернета);
  - `hunt/manual_hunt.py` — `manual_start_hunt` (кнопка Start прерывает все
    задачи, сбрасывает счётчики, держит планировщик на паузе на время Hunt);
  - `health_check` получил `busy_flag=_hunt_running`; ручной `/api/health/start`
    блокируется при активном Hunt;
  - `check_validation._check_one` пробрасывает `counted=True` на retry-пути
    fast_fail.
- Обновлены [scheduler](pages/scheduler.md), [wip](pages/wip.md); `MODULES.md`
  пересобран (**80 модулей**). Прогоны: `./test.sh` 630/630, `--quality` 90/90.
- Живой сервис не трогался (правки только в dev-копии); `commit` frontmatter
  страниц — при коммите.

## [2026-09-18] ingest | Тестовый деплой в прод

- Изменения проверялись в развёрнутой копии (`/opt/huntproxy`) через
  копирование runtime-файлов до коммита (см. манифест в `AGENTS.md`).
- Служба перезапущена, ошибок в журнале нет; snapshot phase=health, счётчики
  проверок растут линейно (без переполнения).
## [2026-09-22] ingest | Выборочный прозрачный перехват

- Вкладка «Выборочный»: ресурсы (домены/поддомены/IP) с режимом «авто»
  (перехват всего TCP + авто-определение транспорта) или явными портами;
  включение/выключение на уровне ресурса.
- `setup_iptables.sh`: режим `--selective`, per-policy ipset (`auto` / `p<port>`),
  `--iface`, `--drop-quic`; пересборка правил без дублей и хвостов, полная
  очистка при выключении.
- `hunt/transparent_runner.py`: авто-детект транспорта (HTTP → forward без
  CONNECT, TLS/иное → CONNECT) для авто-ресурсов, fallback direct, запись
  сработавшего правила в журнал.
- `hunt/interception_reconcile.py`: сверка с состоянием ядра при старте, снятие
  остатков; остановка прозрачного прокси снимает все правила и наборы.
- UI: общий однострочный контроль прозрачного прокси, вкладка «Журнал»
  (таблица + фильтры по ресурсу/статусу), форма ресурсов.
- `scripts/compare_env.py`: read-only сверка рабочей и развёрнутой копий.
- Страницы: [interception](pages/interception.md), [api](pages/api.md),
  [proxy-server](pages/proxy-server.md), [index](index.md).

## [2026-09-22] ingest | Режимы перехвата: взаимоисключение + «Активные правила»

- Режимы «Общий» и «Выборочный» сделаны строго взаимоисключающими: при активном
  «Общем» вкладка «Выборочный» скрывается, включение «Общего» автоматически
  выключает выборочный (ресурсы сохраняются); обратно — нельзя (409).
- Общий статус маскирует `active` при `mode == "selective"`, чтобы включение
  выборочного не зажигало «Общий»; `stop` общего сбрасывает `selective_enabled`.
- Новый эндпоинт `GET /api/interception/selective/rules` → `active_rules()`:
  список `[line, ours]`; `ours` — только строки, реально внесённые системой
  (цепочки/правила `HUNTPROXY_*` и адреса-члены наборов), метаданные ipset — нет.
- «Активные правила» вынесены в отдельную вкладку с подсветкой наших строк.
- Удалены PANIC (дублировал «Отключить») и кнопка ручной сверки.
- Поправлено в описании инструментов: `compare_env.py` умеет и `--sync`
  (тестовый деплой), не только read-only сверку.
- Страницы: [interception](pages/interception.md), [api](pages/api.md),
  [index](index.md).

## [2026-09-22] ingest | «Активные правила» = реальность ядра

- `active_rules()` теперь дампит реальность: все правила `nat`/`filter` в обоих
  бэкендах (`iptables-legacy` и `iptables`/nft) и все ipset-наборы; `ours`
  помечает только наши строки, остальное — как есть.
- Вкладка «Активные правила» честно отражает состояние при включённом и
  выключенном перехвате; при выключенном — наших строк нет, «нет».
- Выключенный выборочный: список серый (неактивный вид), но редактирование
  доступно; в статусе не показывается «правил нет», чтобы не выглядело сломанным.
- Страницы: [interception](pages/interception.md).

## [2026-09-22] ingest | Перезапуск с включённым перехватом

- Дефект: правила перехвата переживают рестарт, а cgroup самоисключения хранила
  старый PID → новый процесс прокси перехватывал сам себя (петля, 100% CPU,
  пропадал интернет).
- `reenforce_on_startup()` (из `main.py`): при включённом режиме переприменяет
  правила с текущим PID; при ошибке или без прозрачного прокси снимает правила,
  чтобы не осталась «чёрная дыра».
- Журнал: колонка «Приложение» (локальный процесс по исходному порту, кэш ~2 c) и
  обратный DNS в «Назначении» (PTR в скобках, асинхронно, таймаут 2 c).
- Страницы: [interception](pages/interception.md).

## [2026-09-22] ingest | Приложение в журнале: netns и exe-имя

- Пробелы в колонке «Приложение» у Firefox: content-процессы живут в отдельном
  network namespace, а inode сокетов уникальны только внутри netns → чужой ns
  перетирал запись. Карта `inode→PID` теперь строится только по процессам в
  нашем netns.
- Имя процесса берётся по basename `exe` (для Firefox — `firefox-bin`), а не по
  служебному `comm` вроде «Socket Process».
- Страницы: [interception](pages/interception.md).

## [2026-09-23] ingest | Фильтр стран пула (авто-выбор и фолбэк)

- Новая политика `routing_config`: `pool_country_mode` (`off|only|exclude`) +
  `pool_countries` (JSON-список ISO-кодов). Логика — `RoutingMixin`
  (`hunt/routing.py`): `get_pool_country_policy` / `set_pool_country_policy` /
  `pool_country_allows`.
- Применяется в `_build_pool` (`hunt/proxy_routing.py`) — то есть к
  автоматическому выбору из пула и к переходу по отказу в пул; ручной выбор
  конкретного прокси не ограничен. Страна выхода —
  `egress_country_code or country_code`; в режиме `only` прокси без известной
  страны выхода отбрасывается, в `exclude` — остаётся.
- API: `GET|POST /api/pool/countries` (`hunt/handlers/pool.py`) возвращает
  `{mode, countries, available}`; `available` — страны пула с количеством
  (`get_pool_countries`, `hunt/snapshot.py`). Политика также видна в
  `GET /api/routing/status`.
- UI (`web/js/pages/proxy-pool.js`): кнопка в шапке карточки «Выбранный
  апстрим» открывает модалку с режимами «все / только эти / кроме этих»,
  поиском, чекбоксами стран (флаг, название, количество) и добавлением
  произвольного 2-буквенного кода. Ключи локалей добавлены в 6 языков.
- Страницы: [proxy-server](pages/proxy-server.md), [routing](pages/routing.md),
  [api](pages/api.md), [frontend](pages/frontend.md).

## [2026-09-23] ingest | Ревью: правки по фильтру стран пула и SOCKS-скорости

- SOCKS-замер скорости: `_speed_open` принимает `tunnel_host/tunnel_port` и
  открывает SOCKS-туннель на сам speed-сервер; запрос идёт origin-form
  (`_socks_speed_single`, `hunt/check_speed.py`). До этого туннель вёл на
  `httpbin.org:443`, скорость всегда 0 → `speed_fails` рос → `dead_by_speed`
  не пускал SOCKS в авто-пул.
- Политика стран хранится одним ключом `routing_config["pool_country_policy"]`
  (атомарно), читается через TTL-кеш `_pool_country_policy_cached` — убраны
  два SQLite-чтения с горячего пути `_build_pool`; setter возвращает
  `persisted`, handler отдаёт 500 при неудаче записи.
- Если `only` не пересекается с доступными странами, API отдаёт
  `warning=no_proxies_in_selected_countries` (иначе пустой пул = 502 на всем
  пул-трафике); UI показывает предупреждение.
- Тесты: ручной выбор (fallback off/on) не подпадает под фильтр, grace-ветка,
  пустой пул, target скорости; тавтологичный тест убран.
- Страницы: [checks](pages/checks.md), [proxy-server](pages/proxy-server.md),
  [routing](pages/routing.md), [wip](pages/wip.md).

## [2026-09-23] ingest | Фактический upstream: история переключений и топбар-пинг

- `state._effective_upstream` (адрес/тип/ts) заполняется в `_connect_upstream`
  по последнему токену цепочки (`effective_from_chain`) и пишется в
  `switch_history` (`record_effective_upstream`, `hunt/switch_history.py`).
  Раньше история и бейдж видели только ручной `select`, поэтому авто-выбор пула
  и фолбэк (основной трафик) в них отсутствовали.
- `_ping_source` (`hunt/proxy_ping.py`) пингует фактический carrier с откатом
  на `_proxy_active_addr`; в пейлоаде `upstream_kind`, в бейдже пометка
  «фолбэк». `/api/proxy/status` отдаёт `effective_upstream`.
- UI: чекбокс «Скрыть без трафика» (по умолчанию вкл.) и метки типа
  переключения в карточке «История переключений».
- Атрибуция байтов не менялась: совпадение по суффиксу `%:ADDR` уже указывает
  на последний (фактический) токен цепочки. Проверено на проде: за период
  сессии `pool:185.87.255.47:1080` — 682 МБ, `pool:5.42.111.165:10808` —
  29.6 МБ, `proxy:5.42.111.165:10808` — 3 МБ.
- Страницы: [proxy-server](pages/proxy-server.md), [frontend](pages/frontend.md).

## [2026-09-26] ingest | История переключений: тип маршрута — не смена прокси

- `record_effective_upstream` (`hunt/switch_history.py`) писал запись при смене
  пары (адрес+тип), поэтому один и тот же прокси, обслуживающий и дефолт
  (`pool_selected` → «выбрано»), и пул-список (ютуб → «авто»), давал по две
  записи на каждое переключение маршрута по домену и дробил периоды трафика
  (в проде — сотни строк по одному адресу `185.87.255.47:1080`).
- Теперь история пишется только при смене **адреса**; смена типа обновляет
  `_effective_upstream` и тип последней записи. Direct — маршрут, не прокси:
  состояние обновляется, запись не создаётся. `_merge_consecutive` схлопывает
  соседние записи по адресу (тип — метаданные), `_build_switch_history`
  отбрасывает записи без прокси, поэтому старый шум тоже схлопывается.
- Страница: [proxy-server](pages/proxy-server.md).

## [2026-09-26] ingest | История смен: только смены текущего апстрима

- В хронологию пишутся только смены **дефолтного** апстрима: `_connect_upstream`
  различает маршрут из списка и дефолтный (`_resolve_route_matched`,
  `hunt/routing.py`), и для list-matched трафика обновляет только
  `_effective_upstream` (бейдж), без записи в историю.
- Запись создаётся при смене адреса; смена типа на том же прокси — метаданные;
  `direct` не пишется. Разово вычищены записи старого багованного формата
  (миграция `switch_hist_v2`), поэтому список начинается с чистого листа и
  показывает только реальные смены прокси.

## [2026-09-26] ingest | Бейдж = фактически обслуженный прокси

- `_effective_upstream` (источник бейджа в шапке) обновляется из фаннела
  логирования трафика `_queue_traffic_log` (`hunt/db.py`) по последнему
  токену цепочки, только для записей со статусом `ok`. Раньше значение
  выставлялось в `_connect_upstream` в момент попытки соединения — бейдж мог
  показывать прокси, который ничего не отдал (на проде: бейдж `24.52.147.103`
  при трафике через `185.87.255.47`), и дёргался от доменных маршрутов.
- История (`record_upstream_switch`) пишет только смены адреса текущего
  (дефолтного) апстрима; list-matched трафик записей не создаёт.
- Страница: [proxy-server](pages/proxy-server.md).

## [2026-09-26] ingest | Бейдж и история — только про пул

- `ProxyRunner.current_pool_upstream()`: жёсткий выбор → `select`, иначе
  последний прокси, реально отвёзший пул-трафик (TTL 300 c), иначе пусто →
  бейдж скрыт; фолбэк → `fallback`. Маршрутизация по доменам не учитывается.
- `_effective_upstream` пишется из фаннела трафика (`_queue_traffic_log`) по
  ok-записям; история — из тика пинга по смене адреса (`record_upstream_switch`).
- Страницы: [proxy-server](pages/proxy-server.md), [frontend](pages/frontend.md).

## [2026-12-07] ingest | Инцидент: плановые проверки не проверяют на долгоживущем проде

- Симптом пользователя подтверждён прод-доказательствами: `proxy_checks`
  пуст с момента последнего рестарта; свипы `proxy_check` (183 тыс. адресов)
  завершаются ровно по `overall_timeout` (4.6 ч) с `0 ok, 0 failed`,
  `checked=0`; `health_check` — 151 кандидат за 14 с, тоже 0/0;
  `last_check` у `ok`-прокси протух на 21–53 суток.
- Установлено: в `_active_checks` ~177 воркеров висят в `connect` с самого
  старта службы (голый gather без таймаута внутри `async with sem`,
  `hunt/check_validation.py:160-169`), ещё ~200 не входят в gather;
  утечка разрешений семафора парализует каждый следующий свип.
  Кандидаты точек зависания: `wait_closed()` без таймаута (Python 3.10.12),
  отмена `start_tls`; утечка воркеров при отмене охоты (нет try/finally
  вокруг `asyncio.wait`, `hunt/check_validation.py:119`); коллизии `wid`
  между прогонами.
- Зафиксированы усилители: свип (4.6+ ч) >> интервала (1800 с) и health
  задраен мьютексом (паузы до 8.7 ч); флаппинг canary (до 242 DOWN/сут)
  отменяет свипы; пул 183 тыс. при 151 живом, `clear_dead` не в расписании;
  латентная мина `_auto_pause_if_internet_down` вне цикла охоты
  (`hunt/hunt_cycle.py:89-108` + `hunt/hunt_control.py:53`).
- Страница: [incident-checks-stall](pages/incident-checks-stall.md);
  пункт 7 в [wip](pages/wip.md). Правки кода не вносились.

## [2026-12-07] ingest | Исправление инцидента stalled-checks (4 правки, не коммитится без разрешения)

- `hunt/check_validation.py`: `wait_for` на gather пары проверок
  (`_check_pair_timeout`); `try/finally` c ограниченным `asyncio.wait`
  в `_validate_all` — воркеры умирают вместе с прогоном.
- `hunt/health_check.py`: `_revalidate_one` на ограниченный
  `_gather_health_results`.
- `hunt/hunt_cycle.py`: `_auto_pause_if_internet_down` — `_reset_internet_suspect`
  при отсутствии ханта и при отмене canary-проверки (заложник снят).
- `hunt/scheduler_guard.py`: ограниченные ожидания в `cancel_all` и
  `_cancel_check_tasks` — гейт больше не может остановить цикл планировщика.
- Проверка: ./test.sh 750 passed ×4; тестовый деплой в прод (compare_env
  --sync ×4). В бою последовательно вскрылись и закрыты: утечка семафора,
  отравление `_internet_suspect` вне ханта, зависание гейта на неубиваемом
  воркере. После финального деплоя: история без пропусков, свипы пишут
  результаты, возобновление после DOWN-флапов автоматическое.
- Страница: [incident-checks-stall](pages/incident-checks-stall.md),
  пункт 7 [wip](pages/wip.md).
