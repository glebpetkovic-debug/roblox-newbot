/* Roblox Friends Tracker - Mini App */

const tg = window.Telegram && window.Telegram.WebApp;

function haptic(kind) {
  try {
    if (tg && tg.HapticFeedback) {
      if (kind === "success") tg.HapticFeedback.notificationOccurred("success");
      else tg.HapticFeedback.impactOccurred(kind || "light");
    }
  } catch (err) {
    // Haptics are a bonus, not a requirement.
  }
}

if (tg) {
  tg.ready();
  tg.expand();
  if (tg.setHeaderColor) tg.setHeaderColor("#08080d");
  if (tg.setBackgroundColor) tg.setBackgroundColor("#08080d");
}

/* ---------- EN / RU dictionary ---------- */

const I18N = {
  en: {
    subtitle: "Friends and their statuses",
    tab_friends: "Friends",
    tab_games: "Games",
    tab_activity: "Activity",
    tab_radar: "Radar",
    tab_tools: "Tools",
    tab_admin: "Admin",
    search: "🔍 Search friends",
    find_title: "Find a friend on Roblox",
    find_desc: "Type the exact Roblox username or id. The player is added to your list.",
    find_placeholder: "Roblox username or ID",
    find_go: "Find",
    find_none: "Roblox has no player with this exact name.",
    find_hint: "Type a Roblox username or id first.",
    find_candidates: "Similar players:",
    find_add: "Add friend",
    find_added: "Friend added.",
    find_exists: "This player is already in your list.",
    find_fail: "Could not search Roblox: ",
    find_save_fail: "Could not save the friend: ",
    filter_all: "All",
    filter_online: "Online",
    filter_in_game: "In game",
    filter_squad: "Squads",
    filter_squads: "Squads",
    filter_switches: "Switches",
    friends_empty: "No friends yet. Add a friend in the bot.",
    radar_hint: "Friends on the same server",
    radar_loading: "Looking for shared servers...",
    stats_scope: "Last 24 hours",
    share_invite: "Share invite",
    stats_loading: "Loading activity...",
    finder_title: "Server Finder",
    finder_desc: "Search public servers of a place. Asc shows the emptiest servers, Desc the fullest.",
    place_id: "Place ID",
    finder_asc: "Emptiest",
    finder_desc_sort: "Fullest",
    finder_filter_free: "Free slots",
    finder_filter_empty: "Totally empty",
    finder_filter_almost: "Almost empty",
    finder_go: "Find servers",
    finder_hint: "Enter a place ID to list servers.",
    finder_age: "player counts {age} s old",
    finder_warning: "The server can change, and the player count can be different, before you join.",
    finder_api_error: "Roblox did not give the server list. This is an API error, not an empty game. Try again.",
    games_title: "Find a game",
    games_desc: "Type a genre or a description in Russian or English: horror, gym, simulator, parkour.",
    games_placeholder: "horror, parkour, simulator",
    games_go: "Find games",
    games_hint: "Enter a genre to find games.",
    games_enter: "Enter a genre first.",
    games_loading: "Looking for games...",
    games_empty: "No games found. Try another word.",
    games_api_error: "Roblox did not give the game list. This is an API error. Try again.",
    games_mapped: "Roblox search: {query}",
    games_play: "Join Game",
    games_find_server: "Find an empty server",
    games_share: "Share",
    games_history: "Recent searches:",
    games_fallback: "Roblox did not answer. These are known games from the local list.",
    games_shared: "Link copied.",
    update_ready: "A new build is ready.",
    update_reload: "Reload",
    subtitle_games: "Find games by genre",
    invite_title: "Invite Card",
    invite_desc: "Make a join link and a ready message to forward.",
    place_or_link: "Place ID or Roblox link",
    server_id_optional: "Server ID (optional)",
    invite_go: "Generate",
    my_account_title: "My Roblox account",
    my_account_desc: "Link your Roblox ID or name to pick your games without typing place IDs.",
    roblox_id_or_name: "Roblox ID or name",
    save: "Save",
    my_passport: "My Passport",
    account_linked: "Linked: {name}",
    account_not_linked: "No Roblox account linked yet.",
    link_saved: "Roblox account saved.",
    link_removed: "Roblox account removed.",
    link_fail: "Could not save the Roblox account: ",
    enter_roblox: "Enter your Roblox ID or name first.",
    my_games_favorites: "Favorite games",
    my_games_created: "Created games",
    my_games_friends: "Friends are playing",
    my_games_recent: "Continue playing",
    finder_my_games: "My last games",
    finder_no_account: "Link your Roblox account to see your games here.",
    finder_no_games: "No games yet. Enter a place ID — it will appear here next time.",
    finder_link_account: "Link account",
    recent_no_cookie: "Recent games need ROBLOX_COOKIE on the server. Favorites and created games still work.",
    recent_auth_denied: "Roblox refused the server cookie. Set a fresh ROBLOX_COOKIE to see recent games.",
    recent_empty: "No recent games yet.",
    recent_error: "Could not load recent games from Roblox.",
    badges_cookie: "Roblox badges need ROBLOX_COOKIE in .env",
    badges_unavailable: "Roblox badges are not available now.",
    no_games_yet: "No games yet. Link your account above.",
    load_games_fail: "Could not load your games: ",
    game_pick: "Pick a game",
    updates_title: "Game updates",
    updates_empty: "No game updates yet.",
    load_updates_fail: "Could not load game updates: ",
    details: "Details",
    slot: "Slot",
    item: "Item",
    price_off_sale: "Off-sale",
    price_hidden: "Hidden",
    prices_unknown: "Prices are not known yet.",
    show_hidden: "Show hidden ({count})",
    report_title: "Complaint book",
    report_desc: "Describe the problem. The message goes to the bot owner with your ID.",
    report_placeholder: "What went wrong?",
    report_send: "Send",
    report_empty: "Type the problem first.",
    report_ok: "Complaint sent. Thank you!",
    report_saved: "Complaint saved. The owner will see it.",
    report_fail: "Could not send the complaint: ",
    admin_feed: "Click feed",
    admin_feed_empty: "No actions yet.",
    admin_filter_all: "All users",
    admin_reports: "Complaints",
    admin_reports_empty: "No complaints yet.",
    admin_worker: "Worker health",
    admin_worker_empty: "The worker did not report yet.",
    admin_worker_last: "Last poll",
    admin_worker_ticks: "polls",
    admin_worker_error: "Last error",
    admin_limits: "Account limits",
    admin_clear_user: "Clear this user",
    admin_clear_all: "Clear the whole log",
    admin_clear_fail: "Could not delete the log: ",
    place_watch_title: "Place Update Watcher",
    place_watch_desc: "Get a push when the game itself updates, and when a friend joins it.",
    place_watch_go: "Watch place",
    place_watch_hint: "No watched places yet.",
    watch_update: "Watch for updates",
    watch_added: "Game added to the watch list.",
    since_short: "s",
    min_short: "min",
    hour_short: "h",
    day_short: "d",
    place_watch_since: "Updated {ago} ago",
    place_watch_next: "Next update about {in}",
    place_watch_updates: "{n} updates in history",
    avatar_alerts_title: "Friend look alerts",
    avatar_alerts_desc: "Send a notice when a friend changes clothes, gestures or animations.",
    avatar_alerts_on: "Look alerts are on.",
    avatar_alerts_off: "Look alerts are off. No events are logged.",
    avatar_alerts_fail: "Could not change look alerts: ",
    recent_account_mismatch: "Roblox gives recent games only for the account of the server cookie. For another account the list is empty.",
    admin_scope: "Owner panel",
    admin_loading: "Loading users...",
    retry: "🔄 Retry",
    refresh: "Refresh",
    back: "Back",

    subtitle_friends: "Friends and their statuses",
    subtitle_activity: "Activity overview",
    subtitle_radar: "Friends on the same server",
    subtitle_tools: "Tools for servers and invites",
    subtitle_admin: "Owner panel",
    subtitle_detail: "Player card",
    no_user: "No user_id. Open the Mini App from the bot.",
    auth_fail: "The bot rejected this session.",
    diag: "Check: initData {initData}, user {user}, source {source}.",
    load_more: "Load more",
    friend_games: "Games of this player",
    no_friend_games: "This player has no public games or hides them.",
    playing_now: "now",
    load_list_fail: "Could not load the list: ",
    load_profile_fail: "Could not load the profile: ",
    server_unreachable: "the Mini App server is not reachable. Check that the bot runs.",
    server_timeout: "the server did not answer in time. Try again.",
    bad_answer: "the server sent a bad answer (code {code}).",
    server_error: "server error {code}",
    loading: "Loading...",
    nothing_found: "Nothing found. Change the search or the filter.",
    showing: "Showing {shown} of {total}",
    join: "Join",
    players: "players",
    estimate: "estimate",
    est_short: "est.",
    long_session: "Long session",
    long_session_title: "Estimated from status checks",
    full: "Full",
    low_slot: "Low slot",

    status_online: "Online",
    status_in_game: "In game",
    status_offline: "Offline",
    status_studio: "Roblox Studio",
    status_hidden: "Status hidden",
    status_unknown: "Status unknown",

    loading_profile: "Loading profile...",
    full_body: "Full body",
    headshot: "Headshot",
    server_full: "Server may be full",
    playing_now: "Playing now",
    session_time: "Session time",
    join_friend_game: "🎮 Join friend's game",
    server_slots: "Server slots: {slot} (estimate)",
    open_profile: "Open Roblox profile",
    game_page: "Game page",
    invite_party: "Invite to party / Share server",
    friends: "friends",
    followers: "followers",
    following: "following",
    passport: "Passport Card",
    passport_mark: "ROBLOX",
    username: "Username",
    user_id: "User ID",
    account_created: "Account created",
    account_age: "Account age",
    days: "days",
    total_outfit: "Total outfit cost",
    share_passport: "Share Passport",
    avatar_inspector: "Avatar Inspector",
    skin_cost: "Skin cost: {cost} R$ · {items} items",
    outfit_note: "{count} items are not included in the total: hidden or off-sale.",
    inspector_hidden: "Hidden or unpriced items: {count}. The total skips them.",
    place_watch_last: "Last update: {time}",
    outfit_error_note: "The price request failed for {count} items. This is a Roblox API error, not a hidden item. Try again later.",
    item_unavailable: "The item list is not available.",
    previous_item: "Previous item",
    next_item: "Next item",
    asset_id: "Asset ID {id}",
    price_unknown: "price unavailable (Roblox API error)",
    price_free: "Free",
    item_of: "{at} of {total}",
    also_on_server: "Also on this server",
    profile: "Profile",
    ban: "Ban",
    yes: "yes",
    no: "no",
    play_24h: "In game (24 h)",
    sessions_today: "Game sessions today",
    on_avatar_now: "On the avatar now",
    recent_badges: "Recent badges",
    no_badges: "No badges yet.",
    history: "History (24 hours)",
    no_events: "No events yet.",
    now: "now",
    joined: "joined",
    copied: "Copied. Paste it in a chat.",
    copy_failed: "Copy failed.",
    nothing_share: "Nothing to share yet.",
    copy_unavailable: "Copy is not available here.",
    share_server: "Share server",
    join_game: "Join Game",

    same_server: "Same server",
    none_shared: "No friends share a server right now.",
    same_game: "Same game",
    none_same_game: "No two friends are in the same game now.",
    radar_fail: "Could not load the radar: ",
    friends_count: "{count} friends",

    load_activity_fail: "Could not load the activity: ",
    play_time: "play time",
    active_friends: "active friends",
    sessions: "sessions",
    top_games: "Top games",
    no_games: "No games tracked yet today.",
    most_active: "Most active friends",
    nobody_played: "Nobody played today yet.",
    timeline: "Timeline",
    no_sessions: "No sessions in the last 24 hours.",
    active_hours: "Active hours (14 days)",
    no_activity: "No activity in the last 14 days.",
    peak_hour: "Peak hour: {hour}",
    play_streaks: "Play streaks",
    no_streaks: "No streaks yet.",
    squads_one_server: "Squads on one server",
    no_squad: "No squad right now. A squad is 2+ friends on one server.",
    switches: "{count} switches",
    game_switches: "Game switches (24 h)",
    no_switches: "No game switches in the last 24 hours.",

    enter_place: "Enter a place ID first.",
    enter_place_link: "Enter a place ID or a Roblox link.",
    loading_servers: "Loading servers...",
    servers: "{count} servers",
    no_servers: "No public servers. Try another place ID.",
    load_servers_fail: "Could not load servers: ",
    invite_fail: "Could not make the invite: ",
    share_telegram: "Share to Telegram",
    join: "Join",
    no_watched: "No watched places yet.",
    remove: "Remove",
    load_watch_fail: "Could not load the watched places: ",
    save_place_fail: "Could not save the place: ",
    loading_counts: "Loading friend counts...",
    no_friends: "No friends yet.",
    load_counts_fail: "Could not load friend counts: ",

    users: "users",
    tracked_targets: "tracked targets",
    no_name: "No name",
    telegram_id: "Telegram ID",
    first_seen: "First seen",
    last_active: "Last active",
    no_friends_user: "No friends.",
    no_users: "No users yet.",
    admin_fail: "Could not load the admin panel: ",
    loading_users: "Loading users...",
  },
  ru: {
    subtitle: "Друзья и их статусы",
    tab_friends: "Друзья",
    tab_games: "Игры",
    tab_activity: "Активность",
    tab_radar: "Радар",
    tab_tools: "Инструменты",
    tab_admin: "Админ",
    search: "🔍 Поиск друзей",
    find_title: "Найти друга в Roblox",
    find_desc: "Введите точный username или ID Roblox. Игрок пойдёт в список друзей.",
    find_placeholder: "Username или ID Roblox",
    find_go: "Найти",
    find_none: "В Roblox нет игрока с таким точным ником.",
    find_hint: "Сначала введите username или ID Roblox.",
    find_candidates: "Похожие игроки:",
    find_add: "Добавить друга",
    find_added: "Друг добавлен.",
    find_exists: "Этот игрок уже в вашем списке.",
    find_fail: "Не удалось найти в Roblox: ",
    find_save_fail: "Не удалось сохранить друга: ",
    filter_all: "Все",
    filter_online: "Онлайн",
    filter_in_game: "В игре",
    filter_squad: "Отряды",
    filter_squads: "Отряды",
    filter_switches: "Переходы",
    friends_empty: "Друзей пока нет. Добавьте друга в боте.",
    radar_hint: "Друзья на одном сервере",
    radar_loading: "Ищу общие серверы...",
    stats_scope: "Последние 24 часа",
    share_invite: "Поделиться приглашением",
    stats_loading: "Загружаю активность...",
    finder_title: "Поиск серверов",
    finder_desc: "Публичные серверы места. «Свободные» показывает пустые, «Полные» — заполненные.",
    place_id: "ID места",
    finder_asc: "Свободные",
    finder_desc_sort: "Полные",
    finder_filter_free: "Есть свободные места",
    finder_filter_empty: "Совсем пустые",
    finder_filter_almost: "Почти пустые",
    finder_go: "Найти серверы",
    finder_hint: "Введите ID места, чтобы увидеть серверы.",
    finder_age: "данные об игроках: {age} с назад",
    finder_warning: "Состав сервера и число игроков могут измениться до входа.",
    finder_api_error: "Roblox не отдал список серверов. Это ошибка API, а не пустая игра. Повторите попытку.",
    games_title: "Поиск игр",
    games_desc: "Введите жанр или описание на русском или английском: хоррор, качалка, симулятор, паркур.",
    games_placeholder: "хоррор, паркур, симулятор",
    games_go: "Найти игры",
    games_hint: "Введите жанр, чтобы найти игры.",
    games_enter: "Сначала введите жанр.",
    games_loading: "Ищу игры...",
    games_empty: "Игры не найдены. Попробуйте другое слово.",
    games_api_error: "Roblox не отдал список игр. Это ошибка API. Повторите попытку.",
    games_mapped: "Запрос в Roblox: {query}",
    games_play: "Войти в игру",
    games_find_server: "Найти пустой сервер",
    games_share: "Поделиться",
    games_history: "Недавние запросы:",
    games_fallback: "Roblox не ответил. Это известные игры из локального списка.",
    games_shared: "Ссылка скопирована.",
    update_ready: "Готова новая сборка.",
    update_reload: "Обновить",
    subtitle_games: "Поиск игр по жанру",
    invite_title: "Карточка приглашения",
    invite_desc: "Создайте ссылку входа и готовое сообщение для пересылки.",
    place_or_link: "ID места или ссылка Roblox",
    server_id_optional: "ID сервера (необязательно)",
    invite_go: "Создать",
    my_account_title: "Мой аккаунт Roblox",
    my_account_desc: "Привяжите свой ID или ник Roblox, чтобы выбирать игры без ручного ввода ID.",
    roblox_id_or_name: "ID или ник Roblox",
    save: "Сохранить",
    my_passport: "Мой паспорт",
    account_linked: "Привязан: {name}",
    account_not_linked: "Аккаунт Roblox пока не привязан.",
    link_saved: "Аккаунт Roblox сохранён.",
    link_removed: "Аккаунт Roblox убран.",
    link_fail: "Не удалось сохранить аккаунт Roblox: ",
    enter_roblox: "Сначала введите ID или ник Roblox.",
    my_games_favorites: "Избранные игры",
    my_games_created: "Созданные игры",
    my_games_friends: "Играют друзья",
    my_games_recent: "Продолжить играть",
    finder_my_games: "Мои последние игры",
    finder_no_account: "Привяжите аккаунт Roblox, чтобы видеть здесь свои игры.",
    finder_no_games: "Игр пока нет. Введите ID места — в следующий раз оно будет здесь.",
    finder_link_account: "Привязать аккаунт",
    recent_no_cookie: "Недавние игры требуют ROBLOX_COOKIE на сервере. Избранные и созданные игры работают и так.",
    recent_auth_denied: "Roblox отклонил cookie сервера. Поставьте свежий ROBLOX_COOKIE, чтобы видеть недавние игры.",
    recent_empty: "Недавних игр пока нет.",
    recent_error: "Не удалось загрузить недавние игры из Roblox.",
    badges_cookie: "Значки Roblox не отдаются без входа — добавьте ROBLOX_COOKIE в .env",
    badges_unavailable: "Значки Roblox сейчас недоступны.",
    no_games_yet: "Игр пока нет. Привяжите аккаунт выше.",
    load_games_fail: "Не удалось загрузить ваши игры: ",
    game_pick: "Выбрать игру",
    updates_title: "Обновления игр",
    updates_empty: "Обновлений игр пока нет.",
    load_updates_fail: "Не удалось загрузить обновления игр: ",
    details: "Подробности",
    slot: "Слот",
    item: "Предмет",
    price_off_sale: "Не в продаже",
    price_hidden: "Скрыто",
    prices_unknown: "Цены пока неизвестны.",
    show_hidden: "Показать скрытые ({count})",
    report_title: "Книга жалоб",
    report_desc: "Опишите проблему. Сообщение уйдёт владельцу бота вместе с вашим ID.",
    report_placeholder: "Что не работает?",
    report_send: "Отправить",
    report_empty: "Сначала опишите проблему.",
    report_ok: "Жалоба отправлена. Спасибо!",
    report_saved: "Жалоба сохранена. Владелец её увидит.",
    report_fail: "Не удалось отправить жалобу: ",
    admin_feed: "Лента действий",
    admin_feed_empty: "Действий пока нет.",
    admin_filter_all: "Все пользователи",
    admin_reports: "Жалобы",
    admin_reports_empty: "Жалоб пока нет.",
    admin_worker: "Состояние воркера",
    admin_worker_empty: "Воркер ещё не отчитывался.",
    admin_worker_last: "Последний опрос",
    admin_worker_ticks: "опросов",
    admin_worker_error: "Последняя ошибка",
    admin_limits: "Лимиты аккаунтов",
    admin_clear_user: "Очистить по пользователю",
    admin_clear_all: "Очистить весь лог",
    admin_clear_fail: "Не удалось удалить лог: ",
    place_watch_title: "Наблюдение за обновлениями",
    place_watch_desc: "Уведомление, когда игра обновилась или друг зашёл в неё.",
    place_watch_go: "Следить за местом",
    place_watch_hint: "Пока нет отслеживаемых мест.",
    watch_update: "Следить за обновлением",
    watch_added: "Игра добавлена в наблюдение.",
    since_short: "с",
    min_short: "мин",
    hour_short: "ч",
    day_short: "д",
    place_watch_since: "Обновлено {ago} назад",
    place_watch_next: "Следующее окно примерно через {in}",
    place_watch_updates: "Обновлений в истории: {n}",
    avatar_alerts_title: "Уведомления о внешности",
    avatar_alerts_desc: "Присылать событие, когда друг меняет одежду, жесты или анимации.",
    avatar_alerts_on: "Уведомления о внешности включены.",
    avatar_alerts_off: "Уведомления о внешности выключены. События не пишутся в лог.",
    avatar_alerts_fail: "Не удалось изменить уведомления о внешности: ",
    recent_account_mismatch: "Roblox отдаёт недавние игры только для аккаунта серверного ROBLOX_COOKIE. Для другого аккаунта список пуст.",
    admin_scope: "Панель владельца",
    admin_loading: "Загружаю пользователей...",
    retry: "🔄 Повторить",
    refresh: "Обновить",
    back: "Назад",

    subtitle_friends: "Друзья и их статусы",
    subtitle_activity: "Обзор активности",
    subtitle_radar: "Друзья на одном сервере",
    subtitle_tools: "Инструменты серверов и приглашений",
    subtitle_admin: "Панель владельца",
    subtitle_detail: "Карточка игрока",
    no_user: "Нет user_id. Откройте Mini App из бота.",
    auth_fail: "Бот отклонил эту сессию.",
    diag: "Проверка: initData — {initData}, user — {user}, источник — {source}.",
    load_more: "Показать ещё",
    friend_games: "Игры этого игрока",
    no_friend_games: "У игрока нет публичных игр или они скрыты.",
    playing_now: "сейчас",
    load_list_fail: "Не удалось загрузить список: ",
    load_profile_fail: "Не удалось загрузить профиль: ",
    server_unreachable: "сервер Mini App недоступен. Проверьте, что бот запущен.",
    server_timeout: "сервер не ответил вовремя. Попробуйте ещё раз.",
    bad_answer: "сервер вернул плохой ответ (код {code}).",
    server_error: "ошибка сервера {code}",
    loading: "Загрузка...",
    nothing_found: "Ничего не найдено. Измените поиск или фильтр.",
    showing: "Показано {shown} из {total}",
    join: "Войти",
    players: "игроков",
    estimate: "оценка",
    est_short: "оценка",
    long_session: "Долгая сессия",
    long_session_title: "Оценка по проверкам статуса",
    full: "Полный",
    low_slot: "Мало мест",

    status_online: "В сети",
    status_in_game: "В игре",
    status_offline: "Не в сети",
    status_studio: "Roblox Studio",
    status_hidden: "Статус скрыт",
    status_unknown: "Статус неизвестен",

    loading_profile: "Загружаю профиль...",
    full_body: "В полный рост",
    headshot: "Портрет",
    server_full: "Сервер может быть полным",
    playing_now: "Сейчас играет",
    session_time: "Время сессии",
    join_friend_game: "🎮 Войти в игру друга",
    server_slots: "Места на сервере: {slot} (оценка)",
    open_profile: "Открыть профиль Roblox",
    game_page: "Страница игры",
    invite_party: "Пригласить в отряд / Поделиться сервером",
    friends: "друзей",
    followers: "подписчиков",
    following: "подписок",
    passport: "Паспорт",
    passport_mark: "ROBLOX",
    username: "Ник",
    user_id: "ID пользователя",
    account_created: "Аккаунт создан",
    account_age: "Возраст аккаунта",
    days: "дней",
    total_outfit: "Общая цена образа",
    share_passport: "Поделиться паспортом",
    avatar_inspector: "Разбор аватара",
    skin_cost: "Цена образа: {cost} R$ · предметов: {items}",
    outfit_note: "{count} предметов не входят в сумму: скрытые или не в продаже.",
    inspector_hidden: "Скрытых вещей без цены: {count}. В сумму они не входят.",
    place_watch_last: "Последнее обновление: {time}",
    outfit_error_note: "Запрос цены не удался для {count} предметов. Это ошибка API Roblox, а не скрытый предмет. Повторите позже.",
    item_unavailable: "Список предметов недоступен.",
    previous_item: "Предыдущий предмет",
    next_item: "Следующий предмет",
    asset_id: "ID предмета {id}",
    price_unknown: "цена недоступна (ошибка API Roblox)",
    price_free: "Бесплатно",
    item_of: "{at} из {total}",
    also_on_server: "Тоже на этом сервере",
    profile: "Профиль",
    ban: "Бан",
    yes: "да",
    no: "нет",
    play_24h: "В игре (24 ч)",
    sessions_today: "Игровые сессии сегодня",
    on_avatar_now: "Сейчас на аватаре",
    recent_badges: "Последние значки",
    no_badges: "Значков пока нет.",
    history: "История (24 часа)",
    no_events: "Событий пока нет.",
    now: "сейчас",
    joined: "зашёл в",
    copied: "Скопировано. Вставьте в чат.",
    copy_failed: "Не удалось скопировать.",
    nothing_share: "Пока нечем поделиться.",
    copy_unavailable: "Копирование здесь недоступно.",
    share_server: "Поделиться сервером",
    join_game: "Войти в игру",

    same_server: "Один сервер",
    none_shared: "Сейчас никто из друзей не на одном сервере.",
    same_game: "Одна игра",
    none_same_game: "Сейчас нет двух друзей в одной игре.",
    radar_fail: "Не удалось загрузить радар: ",
    friends_count: "{count} друзей",

    load_activity_fail: "Не удалось загрузить активность: ",
    play_time: "время в игре",
    active_friends: "активных друзей",
    sessions: "сессий",
    top_games: "Топ игр",
    no_games: "Сегодня игр пока нет.",
    most_active: "Самые активные",
    nobody_played: "Сегодня ещё никто не играл.",
    timeline: "Лента",
    no_sessions: "Нет сессий за последние 24 часа.",
    active_hours: "Активные часы (14 дней)",
    no_activity: "Нет активности за 14 дней.",
    peak_hour: "Пиковый час: {hour}",
    play_streaks: "Серии дней",
    no_streaks: "Серий пока нет.",
    squads_one_server: "Отряды на одном сервере",
    no_squad: "Отряда сейчас нет. Отряд — это 2+ друга на одном сервере.",
    switches: "переходов: {count}",
    game_switches: "Переходы между играми (24 ч)",
    no_switches: "Нет переходов за последние 24 часа.",

    enter_place: "Сначала введите ID места.",
    enter_place_link: "Введите ID места или ссылку Roblox.",
    loading_servers: "Загружаю серверы...",
    servers: "серверов: {count}",
    no_servers: "Публичных серверов нет. Проверьте ID места.",
    load_servers_fail: "Не удалось загрузить серверы: ",
    invite_fail: "Не удалось создать приглашение: ",
    share_telegram: "В Telegram",
    join: "Войти",
    no_watched: "Пока нет отслеживаемых мест.",
    remove: "Убрать",
    load_watch_fail: "Не удалось загрузить места: ",
    save_place_fail: "Не удалось сохранить место: ",
    loading_counts: "Загружаю число друзей...",
    no_friends: "Друзей пока нет.",
    load_counts_fail: "Не удалось загрузить число друзей: ",

    users: "пользователей",
    tracked_targets: "отслеживаемых целей",
    no_name: "Без имени",
    telegram_id: "Telegram ID",
    first_seen: "Первый вход",
    last_active: "Последняя активность",
    no_friends_user: "Друзей нет.",
    no_users: "Пользователей пока нет.",
    admin_fail: "Не удалось загрузить админку: ",
    loading_users: "Загружаю пользователей...",
  },
};

let lang = localStorage.getItem("rf-lang") === "ru" ? "ru" : "en";

const STATUS_KEYS = {
  Online: "status_online",
  "In game": "status_in_game",
  Offline: "status_offline",
  "Roblox Studio": "status_studio",
  "Status hidden": "status_hidden",
  "Status unknown": "status_unknown",
};

// Numbers use commas: 1,234.
const fmt = (value) =>
  value === null || value === undefined
    ? "—"
    : Number(value).toLocaleString("en-US");

function t(key, params) {
  const table = I18N[lang] || I18N.en;
  let text = table[key] != null ? table[key] : (I18N.en[key] != null ? I18N.en[key] : key);
  if (params) {
    Object.keys(params).forEach((name) => {
      text = text.replace(new RegExp("\\{" + name + "\\}", "g"), String(params[name]));
    });
  }
  return text;
}

function statusText(label) {
  if (!label) return t("status_unknown");
  return STATUS_KEYS[label] ? t(STATUS_KEYS[label]) : label;
}

function slotText(hint) {
  if (hint === "Full") return t("full");
  if (hint === "Low slot") return t("low_slot");
  return hint || "";
}

const params = new URLSearchParams(location.search);
const startId = params.get("roblox_id");
const SESSION_KEY = "rf-session";
const SESSION_TTL = 24 * 60 * 60 * 1000;
let initData = "";
let userId = "";
let sessionFrom = "";

// Telegram puts initData in the URL hash for t.me links.
function hashInitData() {
  const sources = [location.hash.replace(/^#/, ""), params.get("tgWebAppData") || ""];
  for (const raw of sources) {
    if (!raw) continue;
    const text = raw.trim().replace(/^\?/, "");
    if (text.indexOf("hash=") === -1 && text.indexOf("auth_date=") === -1) continue;
    try {
      return decodeURIComponent(text);
    } catch (err) {
      return text;
    }
  }
  return "";
}

function initDataUser(raw) {
  if (!raw) return null;
  for (const part of raw.split("&")) {
    if (part.indexOf("user=") !== 0) continue;
    try {
      const user = JSON.parse(decodeURIComponent(part.slice(5)));
      return user && user.id ? user : null;
    } catch (err) {
      return null;
    }
  }
  return null;
}

function savedSession() {
  try {
    const raw = sessionStorage.getItem(SESSION_KEY) || localStorage.getItem(SESSION_KEY);
    const data = raw ? JSON.parse(raw) : null;
    if (!data || !data.user_id) return null;
    if (data.ts && Date.now() - data.ts > SESSION_TTL) return null;
    return data;
  } catch (err) {
    return null;
  }
}

function rememberSession() {
  if (!userId) return;
  try {
    const payload = JSON.stringify({ user_id: userId, ts: Date.now() });
    sessionStorage.setItem(SESSION_KEY, payload);
    localStorage.setItem(SESSION_KEY, payload);
  } catch (err) {
    // Private mode: the session simply is not remembered.
  }
}

// Order: Telegram user, signed initData, t.me hash, bot link, last good session.
function syncSession() {
  const api = window.Telegram && window.Telegram.WebApp;
  const unsafe = api && api.initDataUnsafe && api.initDataUnsafe.user;
  initData =
    (api && api.initData) || initData || params.get("initData") || hashInitData() || "";
  const fromInit = initDataUser(initData);
  if (unsafe && unsafe.id) {
    userId = String(unsafe.id);
    sessionFrom = "telegram";
  } else if (fromInit) {
    userId = String(fromInit.id);
    sessionFrom = "initData";
  } else if (params.get("user_id") && params.get("sig")) {
    userId = String(params.get("user_id"));
    sessionFrom = "link";
  } else {
    const saved = savedSession();
    if (saved) {
      userId = String(saved.user_id);
      sessionFrom = "saved";
    }
  }
  return userId;
}

function hasTelegramUser() {
  const api = window.Telegram && window.Telegram.WebApp;
  if (api && api.initDataUnsafe && api.initDataUnsafe.user) return true;
  return Boolean(initDataUser(initData));
}

function sessionHint() {
  return t("diag", {
    initData: initData ? t("yes") : t("no"),
    user: hasTelegramUser() ? t("yes") : t("no"),
    source: sessionFrom || "—",
  });
}

function waitSession(ms) {
  const started = Date.now();
  return new Promise((resolve) => {
    const check = () => {
      syncSession();
      if (userId || Date.now() - started > ms) resolve(userId);
      else setTimeout(check, 200);
    };
    check();
  });
}

function signedQuery(id) {
  const query = new URLSearchParams();
  if (userId) query.set("user_id", userId);
  const sig = params.get("sig");
  if (sig) query.set("sig", sig);
  if (id != null) query.set("roblox_id", id);
  return query.toString();
}

let currentId = null;
let allFriends = [];
let lastFriend = null;
let lastRadar = null;
let lastAdmin = null;
let filterMode = "all";
let searchText = "";
let currentView = "friends";
let statsFilter = "all";
let statsData = null;

const el = (id) => document.getElementById(id);
const friendsView = el("friends");
const detailView = el("detail");
const statsView = el("stats");
const gamesView = el("games");
const toolsView = el("tools");
const adminView = el("admin");
const friendList = el("friends-list");
const backBtn = el("back");
const subtitle = el("subtitle");

function showError(text) {
  el("error-text").textContent = text;
  el("error").classList.remove("hidden");
}

function clearError() {
  el("error").classList.add("hidden");
}

// Chat id and initData travel with every API call.
function apiUrl(path, extra) {
  const query = new URLSearchParams(extra || {});
  if (userId) query.set("user_id", userId);
  if (initData) query.set("initData", initData);
  const sig = params.get("sig");
  if (sig) query.set("sig", sig);
  const text = query.toString();
  return text ? path + "?" + text : path;
}

// Same URL with the freshest session values.
function withSession(url) {
  try {
    const link = new URL(url, location.href);
    const set = (key, value) => {
      if (value) link.searchParams.set(key, value);
      else link.searchParams.delete(key);
    };
    set("user_id", userId);
    set("initData", initData);
    set("sig", params.get("sig"));
    return link.pathname + link.search;
  } catch (err) {
    return url;
  }
}

function apiHeaders() {
  const headers = { Accept: "application/json" };
  if (initData) headers["X-Telegram-Init-Data"] = initData;
  return headers;
}

// API data can be a list, an object around a list, or null.
// Every view uses this before .forEach/.map, so one odd answer cannot
// break a whole screen.
function asArray(value) {
  if (Array.isArray(value)) return value;
  if (value && typeof value === "object") {
    for (const key of ["data", "items", "groups", "results", "list", "games"]) {
      if (Array.isArray(value[key])) return value[key];
    }
  }
  return [];
}

function asObject(value) {
  return value && typeof value === "object" && !Array.isArray(value) ? value : {};
}

// Short cache of GET answers. A tab switch then shows data at once.
const apiCache = new Map();
const API_CACHE_TTL = 12000;

function cacheKey(url, method) {
  return String(method || "GET").toUpperCase() + " " + withSession(url);
}

function dropCache(prefix) {
  if (!prefix) {
    apiCache.clear();
    return;
  }
  for (const key of Array.from(apiCache.keys())) {
    if (key.includes(prefix)) apiCache.delete(key);
  }
}

// One AbortController per view: a new load cancels the old answer.
const viewSignals = {};

function beginRequest(name) {
  cancelRequest(name);
  if (typeof AbortController === "undefined") return null;
  const controller = new AbortController();
  viewSignals[name] = controller;
  return controller.signal;
}

function cancelRequest(name) {
  const controller = viewSignals[name];
  if (!controller) return;
  try {
    controller.abort();
  } catch (err) {
    // Already done.
  }
  delete viewSignals[name];
}

function cancelAllRequests(keep) {
  Object.keys(viewSignals).forEach((name) => {
    if (name !== keep) cancelRequest(name);
  });
}

function isAbortError(err) {
  return !!err && (err.name === "AbortError" || /abort/i.test(err.message || ""));
}

// Read JSON and give a clear message when the server is down
// or sends HTML instead of JSON. A request gives up after 20 seconds.
const inflightRequests = new Map();

function abortRequest() {
  const err = new Error("request aborted");
  err.name = "AbortError";
  return err;
}

// One caller may cancel its own wait without canceling a shared request.
function waitForRequest(promise, signal) {
  if (!signal) return promise;
  if (signal.aborted) return Promise.reject(abortRequest());
  return new Promise((resolve, reject) => {
    const onAbort = () => reject(abortRequest());
    signal.addEventListener("abort", onAbort, { once: true });
    promise.then(
      (value) => { signal.removeEventListener("abort", onAbort); resolve(value); },
      (err) => { signal.removeEventListener("abort", onAbort); reject(err); }
    );
  });
}

async function fetchJson(url, options) {
  const settings = options || {};
  const method = (settings.method || "GET").toUpperCase();
  const ttl = settings.ttl != null ? settings.ttl : method === "GET" ? API_CACHE_TTL : 0;
  const key = method === "GET" ? cacheKey(url, method) : "";
  if (key && ttl && !settings.force) {
    const saved = apiCache.get(key);
    if (saved && Date.now() - saved.at < ttl) return saved.data;
  }
  // Single flight: equal GET calls in one moment share one network request.
  const shareKey = method === "GET" && !settings.force && key ? key : "";
  if (shareKey && inflightRequests.has(shareKey)) {
    return waitForRequest(inflightRequests.get(shareKey), settings.signal);
  }
  const promise = runJson(url, settings, method, ttl, key);
  if (shareKey) {
    inflightRequests.set(shareKey, promise);
    const clear = () => {
      if (inflightRequests.get(shareKey) === promise) inflightRequests.delete(shareKey);
    };
    promise.then(clear, clear);
  }
  return waitForRequest(promise, settings.signal);
}

async function runJson(url, settings, method, ttl, key) {
  const timeout = settings.timeout || 20000;
  let timer = null;
  let controller = null;
  let signal = undefined;
  if (typeof AbortController !== "undefined") {
    controller = new AbortController();
    timer = setTimeout(() => controller.abort(), timeout);
    signal = controller.signal;
  }
  const done = () => {
    if (timer) clearTimeout(timer);
    timer = null;
  };
  let res;
  try {
    res = await fetch(withSession(url), {
      method: settings.method || "GET",
      headers: Object.assign(apiHeaders(), settings.body ? { "Content-Type": "application/json" } : {}),
      body: settings.body ? JSON.stringify(settings.body) : undefined,
      signal: signal,
    });
  } catch (err) {
    done();
    if (err && err.name === "AbortError") throw new Error(t("server_timeout"));
    throw new Error(t("server_unreachable"));
  }

  // Telegram may fill initData a moment after the page load. Try once more.
  if (res.status === 401 && !settings.retried) {
    done();
    syncSession();
    await new Promise((resolve) => setTimeout(resolve, 600));
    syncSession();
    return runJson(url, Object.assign({}, settings, { retried: true }), method, ttl, key);
  }

  let text;
  try {
    text = await res.text();
  } catch (err) {
    done();
    if (err && err.name === "AbortError") throw new Error(t("server_timeout"));
    throw new Error(t("server_unreachable"));
  }
  done();
  let data;
  try {
    data = JSON.parse(text);
  } catch (err) {
    throw new Error(t("bad_answer", { code: res.status }));
  }

  if (res.status === 401) throw new Error(t("auth_fail") + " " + sessionHint());
  if (!res.ok) {
    const reason = data && data.detail ? " (" + data.detail + ")" : "";
    throw new Error(((data && data.error) || t("server_error", { code: res.status })) + reason);
  }
  rememberSession();
  if (key && ttl) {
    if (apiCache.size > 60) apiCache.clear();
    apiCache.set(key, { at: Date.now(), data: data });
  }
  return data;
}

// Every action of the chat goes into audit_events for the Admin feed.
function logClick(action, meta) {
  if (!userId && !initData) return;
  try {
    fetchJson("/api/audit", {
      method: "POST",
      body: { action: action, meta: meta || {} },
      ttl: 0,
    }).catch(() => {});
  } catch (err) {
    // A click log never breaks the screen.
  }
}

el("retry").addEventListener("click", () => {
  if (!detailView.classList.contains("hidden") && currentId) loadFriend(currentId);
  else if (currentView === "stats") loadStats({ force: true });
  else if (currentView === "tools") {
    loadPlaceWatch();
    loadAvatarAlerts();
  }
  else if (currentView === "admin") loadAdmin();
  else loadFriends({ force: true });
});

function setActiveTab(name) {
  document.querySelectorAll(".tab").forEach((node) => {
    node.classList.toggle("active", node.dataset.view === name);
  });
}

function openDetail(id) {
  history.replaceState(null, "", "?" + signedQuery(id));
  loadFriend(id);
}

function closeDetail() {
  cancelRequest("detail");
  history.replaceState(null, "", "?" + signedQuery());
  detailView.classList.add("hidden");
  friendsView.classList.remove("hidden");
  statsView.classList.add("hidden");
  gamesView.classList.add("hidden");
  toolsView.classList.add("hidden");
  adminView.classList.add("hidden");
  currentView = "friends";
  backBtn.classList.add("hidden");
  setActiveTab("friends");
  subtitle.textContent = t("subtitle_friends");
}

backBtn.addEventListener("click", closeDetail);

el("tabs").addEventListener("click", (event) => {
  const button = event.target.closest(".tab");
  if (!button) return;
  const view = button.dataset.view || "friends";
  switchView(view);
});

function switchView(view) {
  clearError();
  // An answer for the tab we leave must not paint into the new tab.
  cancelAllRequests(view === "stats" ? "stats" : view);
  currentView = view;
  haptic("light");
  logClick("view_" + view, { tab: view });
  backBtn.classList.add("hidden");
  detailView.classList.add("hidden");
  friendsView.classList.toggle("hidden", view !== "friends");
  statsView.classList.toggle("hidden", view !== "stats");
  gamesView.classList.toggle("hidden", view !== "games");
  toolsView.classList.toggle("hidden", view !== "tools");
  adminView.classList.toggle("hidden", view !== "admin");
  setActiveTab(view);
  if (view === "stats") {
    subtitle.textContent = t("subtitle_activity");
    loadStats();
  } else if (view === "games") {
    subtitle.textContent = t("subtitle_games");
    const input = el("games-query");
    if (input && input.value.trim()) searchGames();
  } else if (view === "tools") {
    subtitle.textContent = t("subtitle_tools");
    loadPlaceWatch();
    loadAvatarAlerts();
    loadMyGames();
  } else if (view === "admin") {
    subtitle.textContent = t("subtitle_admin");
    loadAdmin();
    loadRadar();
  } else {
    subtitle.textContent = t("subtitle_friends");
  }
}

el("reload").addEventListener("click", () => {
  if (detailView.classList.contains("hidden")) loadFriends({ force: true });
});

el("stats-reload").addEventListener("click", () => loadStats({ force: true }));
const detailReload = el("detail-reload");
if (detailReload) {
  detailReload.addEventListener("click", () => {
    if (currentId) loadFriend(currentId, { force: true });
  });
}
const radarReload = el("radar-reload");
if (radarReload) {
  radarReload.addEventListener("click", () => loadRadar({ force: true }));
}

el("search").addEventListener("input", (event) => {
  searchText = event.target.value.trim().toLowerCase();
  renderList();
});

el("find-go").addEventListener("click", findFriend);
el("find-name").addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    findFriend();
  }
});

el("filters").addEventListener("click", (event) => {
  const button = event.target.closest(".filter");
  if (!button) return;
  filterMode = button.dataset.filter || "all";
  document.querySelectorAll("#filters .filter").forEach((node) => {
    node.classList.toggle("active", node === button);
  });
  renderList();
});

el("stats-filters").addEventListener("click", (event) => {
  const button = event.target.closest(".filter");
  if (!button) return;
  statsFilter = button.dataset.stats || "all";
  document.querySelectorAll("#stats-filters .filter").forEach((node) => {
    node.classList.toggle("active", node === button);
  });
  if (statsData) renderStats(statsData);
});

el("stats-share").addEventListener("click", () => {
  if (!statsData) return;
  shareOrCopy(statsData.invite_text || "");
});

function dotClass(status) {
  if (status === "online" || status === "in_game" || status === "studio") return status;
  return "";
}

// The badge already shows the status. This line adds game and session time.
function friendGamesBlock(friend) {
  const games = asArray(friend && friend.games);
  const head = "<h3>" + t("friend_games") + "</h3>";
  if (!games.length) {
    return '<section class="panel">' + head +
      '<p class="muted small">' +
        escapeHtml(friend.games_hint_key ? t(friend.games_hint_key) : (friend.games_hint || t("no_friend_games"))) +
        "</p></section>";
  }
  const rows = games.map((item) =>
    '<div class="row"><span>' + escapeHtml(item.name || "place " + item.place_id) +
    (item.current ? ' <span class="badge">' + t("playing_now") + "</span>" : "") +
    '</span><span class="game-actions">' +
      '<button class="chip gf-finder" type="button" data-place="' + item.place_id + '">' + t("finder_title") + "</button>" +
      '<button class="chip gf-watch" type="button" data-place="' + item.place_id + '">' + t("place_watch_go") + "</button>" +
    "</span></div>"
  ).join("");
  return '<section class="panel">' + head + '<div class="gf-list">' + rows + "</div></section>";
}

function gameLine(friend) {
  if (friend.status !== "in_game" || !friend.game) return "";
  const parts = [friend.game];
  if (friend.playing != null) parts.push(fmt(friend.playing) + " " + t("players"));
  if (friend.session_duration) parts.push(friend.session_duration + " (" + t("est_short") + ")");
  return parts.join(" · ");
}

function escapeHtml(text) {
  return String(text == null ? "" : text).replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[ch]));
}

/* ---------- avatars: proxy, fallback chain and SVG initials ---------- */

// A silent retry replaces the initials as soon as Roblox returns a frame.
const avatarReadyCache = new Map();
const avatarRetryInflight = new Map();
const AVATAR_READY_TTL = 120000;
const AVATAR_RETRY_TIMEOUT = 4000;
const AVATAR_RETRY_DELAYS = [0, 1800, 4000, 8000];
let avatarRetryToken = 0;
let avatarRetryTimer = 0;
let avatarListVersion = 0;

function avatarCacheKey(id, kind) {
  return String(id) + ":" + (kind === "avatar" ? "avatar" : "avatar-headshot");
}

function avatarIsFresh(id, kind) {
  const key = avatarCacheKey(id, kind);
  const until = avatarReadyCache.get(key) || 0;
  if (until > Date.now()) return true;
  if (until) avatarReadyCache.delete(key);
  return false;
}

function markAvatarReady(id, kind) {
  if (id) avatarReadyCache.set(avatarCacheKey(id, kind), Date.now() + AVATAR_READY_TTL);
}

function avatarInitials(name) {
  const clean = String(name || "").replace(/[^0-9A-Za-zА-Яа-яЁё ]+/g, " ").trim();
  const words = clean.split(/\s+/).filter(Boolean);
  if (!words.length) return "RF";
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase();
  return (words[0][0] + words[1][0]).toUpperCase();
}

function avatarPlaceholder(name) {
  const letters = avatarInitials(name);
  let hue = 0;
  for (let i = 0; i < letters.length; i += 1) hue += letters.charCodeAt(i) * (i + 3);
  hue = hue % 360;
  const svg =
    '<svg xmlns="http://www.w3.org/2000/svg" width="160" height="160" viewBox="0 0 160 160">' +
      '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">' +
        '<stop offset="0" stop-color="hsl(' + hue + ',52%,42%)"/>' +
        '<stop offset="1" stop-color="hsl(' + ((hue + 40) % 360) + ',58%,26%)"/>' +
      '</linearGradient></defs>' +
      '<rect width="160" height="160" rx="28" fill="url(#g)"/>' +
      '<text x="80" y="101" text-anchor="middle" font-family="Arial,Helvetica,sans-serif" ' +
      'font-size="62" font-weight="700" fill="#ffffff">' + letters + '</text>' +
    '</svg>';
  return "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
}

function avatarProxyUrl(id, kind, name, retry) {
  if (!id) return avatarPlaceholder(name);
  const useKind = kind === "avatar" ? "avatar" : "avatar-headshot";
  const query = "kind=" + useKind +
    "&name=" + encodeURIComponent(name || "") +
    (retry ? "&retry=1" : "");
  return "/avatar/" + encodeURIComponent(id) + "?" + query;
}

function avatarTag(id, name, kind, className) {
  const cls = className || "avatar";
  const useKind = kind === "avatar" ? "avatar" : "avatar-headshot";
  const ready = id && avatarIsFresh(id, useKind) ? "1" : "0";
  return '<img class="' + cls + '" alt="" loading="lazy" src="' +
    escapeHtml(id ? avatarProxyUrl(id, useKind, name) : avatarPlaceholder(name)) + '" ' +
    'data-avatar-id="' + escapeHtml(id || "") + '" ' +
    'data-avatar-name="' + escapeHtml(name || "") + '" ' +
    'data-avatar-kind="' + useKind + '" ' +
    'data-avatar-token="' + avatarListVersion + '" ' +
    'data-avatar-ready="' + ready + '" ' +
    'data-avatar-step="0" onerror="avatarFallback(this)" />';
}

// One error: try the other Roblox size with a fresh URL. Then the SVG.
function avatarFallback(img) {
  if (!img) return;
  const id = img.getAttribute("data-avatar-id") || "";
  const name = img.getAttribute("data-avatar-name") || "";
  const kind = img.getAttribute("data-avatar-kind") === "avatar" ? "avatar" : "avatar-headshot";
  const step = Number(img.getAttribute("data-avatar-step") || "0");
  if (id && step < 1) {
    const alt = kind === "avatar" ? "avatar-headshot" : "avatar";
    img.setAttribute("data-avatar-step", "1");
    img.setAttribute("data-avatar-kind", alt);
    img.setAttribute("data-avatar-ready", "0");
    img.src = avatarProxyUrl(id, alt, name, true);
    return;
  }
  img.onerror = null;
  img.removeAttribute("onerror");
  img.classList.add("avatar-fallback");
  img.setAttribute("data-avatar-ready", "0");
  if (id) avatarReadyCache.delete(avatarCacheKey(id, kind));
  img.src = avatarPlaceholder(name);
}

// One request per (player, kind): parallel cards share the same fetch.
// Resolves { blob, state } where state is ok, blocked, pending, missing or error.
function retryAvatarImage(id, name, kind) {
  if (!id) return Promise.resolve({ blob: null, state: "missing" });
  const useKind = kind === "avatar" ? "avatar" : "avatar-headshot";
  const key = avatarCacheKey(id, useKind);
  const running = avatarRetryInflight.get(key);
  if (running) return running;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), AVATAR_RETRY_TIMEOUT);
  const request = fetch(avatarProxyUrl(id, useKind, name, true), {
    signal: controller.signal,
    cache: "no-store",
    credentials: "same-origin",
  })
    .then((resp) => {
      if (!resp) return { blob: null, state: "error" };
      const state = String(resp.headers.get("x-avatar-state") || "").toLowerCase();
      if (!resp.ok) return { blob: null, state: state || "error" };
      const type = String(resp.headers.get("content-type") || "").toLowerCase();
      // The proxy answers with an SVG placeholder while Roblox has no frame.
      if (!type.startsWith("image/") || type.includes("svg")) {
        return { blob: null, state: state || "missing" };
      }
      return resp.blob().then(
        (blob) => ({ blob: blob, state: "ok" }),
        () => ({ blob: null, state: "error" })
      );
    })
    .catch(() => ({ blob: null, state: "error" }))
    .finally(() => {
      clearTimeout(timer);
      avatarRetryInflight.delete(key);
    });
  avatarRetryInflight.set(key, request);
  return request;
}

function applyAvatarBlob(img, id, name, kind, blob) {
  if (!img || !blob || !img.isConnected) return false;
  if (!window.URL || !URL.createObjectURL) return false;
  const useKind = kind === "avatar" ? "avatar" : "avatar-headshot";
  const prev = img.getAttribute("data-avatar-object");
  if (prev) {
    try { URL.revokeObjectURL(prev); } catch (err) { /* old link is gone */ }
  }
  const url = URL.createObjectURL(blob);
  img.setAttribute("data-avatar-object", url);
  img.setAttribute("data-avatar-ready", "1");
  img.setAttribute("data-avatar-step", "0");
  img.setAttribute("data-avatar-kind", useKind);
  img.onerror = function () { avatarFallback(img); };
  img.classList.remove("avatar-fallback");
  markAvatarReady(id, useKind);
  img.src = url;
  return true;
}

// Quiet background retry for cards that still show the initials.
// The load is bound to one render token, has a per-friend attempt limit and
// stops early when Roblox reports the thumbnail as blocked.
function refreshFriendAvatars() {
  clearTimeout(avatarRetryTimer);
  const token = (avatarRetryToken += 1);
  const renderToken = String(avatarListVersion);
  if (!friendList) return;
  const attempts = new Map();
  const blocked = new Set();
  const imgKind = (img) =>
    img.getAttribute("data-avatar-kind") === "avatar" ? "avatar" : "avatar-headshot";
  const pending = () => Array.from(friendList.querySelectorAll("img[data-avatar-id]")).filter((img) => {
    const id = img.getAttribute("data-avatar-id");
    if (!id) return false;
    if (String(img.getAttribute("data-avatar-token") || "") !== renderToken) return false;
    const kind = imgKind(img);
    const key = avatarCacheKey(id, kind);
    if (blocked.has(key)) return false;
    if ((attempts.get(key) || 0) >= AVATAR_RETRY_DELAYS.length) return false;
    return img.getAttribute("data-avatar-ready") !== "1" && !avatarIsFresh(id, kind);
  });
  const round = (index) => {
    if (token !== avatarRetryToken) return;
    const targets = pending();
    if (!targets.length) return;
    targets.forEach((img) => {
      const key = avatarCacheKey(img.getAttribute("data-avatar-id") || "", imgKind(img));
      attempts.set(key, (attempts.get(key) || 0) + 1);
    });
    Promise.all(targets.map((img) => {
      const id = img.getAttribute("data-avatar-id") || "";
      const name = img.getAttribute("data-avatar-name") || "";
      const kind = imgKind(img);
      const key = avatarCacheKey(id, kind);
      return retryAvatarImage(id, name, kind).then((result) => {
        if (!result || token !== avatarRetryToken) return;
        if (!img.isConnected) return;
        if (String(img.getAttribute("data-avatar-token") || "") !== renderToken) return;
        // A blocked frame is permanent for now: wait for the next list render.
        if (result.state === "blocked") {
          blocked.add(key);
          return;
        }
        if (result.blob) applyAvatarBlob(img, id, name, kind, result.blob);
      });
    })).finally(() => {
      if (token !== avatarRetryToken) return;
      const next = index + 1;
      if (next < AVATAR_RETRY_DELAYS.length && pending().length) {
        avatarRetryTimer = setTimeout(() => round(next), AVATAR_RETRY_DELAYS[next]);
      }
    });
  };
  round(0);
}

function setAvatarSource(img, id, name, kind) {
  if (!img) return;
  const useKind = kind === "avatar" ? "avatar" : "avatar-headshot";
  img.setAttribute("data-avatar-id", id || "");
  img.setAttribute("data-avatar-name", name || "");
  img.setAttribute("data-avatar-kind", useKind);
  img.setAttribute("data-avatar-token", String(avatarListVersion));
  img.setAttribute("data-avatar-ready", id && avatarIsFresh(id, useKind) ? "1" : "0");
  img.setAttribute("data-avatar-step", "0");
  img.classList.remove("avatar-fallback");
  img.onerror = function () { avatarFallback(img); };
  img.src = id ? avatarProxyUrl(id, useKind, name) : avatarPlaceholder(name);
}

function miniAvatar(row) {
  if (!row) return "";
  const rid = row.roblox_id || row.userId || row.user_id;
  if (rid) return avatarTag(rid, row.username, "avatar-headshot", "mini-avatar");
  if (row.avatar) {
    return '<img class="mini-avatar" alt="" src="' + escapeHtml(row.avatar) +
      '" data-avatar-id="" data-avatar-name="' + escapeHtml(row.username || "") +
      '" onerror="avatarFallback(this)" />';
  }
  return "";
}

function visibleFriends() {
  return allFriends.filter((friend) => {
    if (filterMode === "online" && friend.status !== "online") return false;
    if (filterMode === "in_game" && friend.status !== "in_game") return false;
    if (filterMode === "squad" && !(friend.squad_size >= 2)) return false;
    if (!searchText) return true;
    const hay = ((friend.username || "") + " " + (friend.display_name || "") + " " + friend.roblox_id).toLowerCase();
    return hay.includes(searchText);
  });
}

function renderList() {
  avatarListVersion += 1;
  const list = visibleFriends();
  friendList.innerHTML = "";
  const total = allFriends.length;
  el("count").textContent = total
    ? t("showing", { shown: fmt(list.length), total: fmt(total) })
    : "";
  el("friends-empty").classList.toggle("hidden", list.length > 0);
  el("friends-empty").textContent = total ? t("nothing_found") : t("friends_empty");

  list.forEach((friend) => {
    const card = document.createElement("article");
    card.className = "card";
    card.innerHTML =
      avatarTag(friend.roblox_id, friend.username || friend.display_name, "avatar-headshot", "avatar") +
      '<div class="card-info">' +
        '<div class="card-name"></div>' +
        '<div class="card-game"></div>' +
        '<div class="card-tags"></div>' +
      "</div>" +
      '<div class="card-side">' +
        '<span class="badge"><span class="dot ' + dotClass(friend.status) + '"></span></span>' +
      "</div>";

    card.querySelector(".card-name").textContent = friend.display_name || friend.username;
    const gameText = gameLine(friend);
    const gameNode = card.querySelector(".card-game");
    if (gameText) gameNode.textContent = gameText;
    else gameNode.remove();
    card.querySelector(".badge").appendChild(
      document.createTextNode(" " + statusText(friend.status_label))
    );

    const tags = card.querySelector(".card-tags");
    if (friend.squad_label) {
      const squad = document.createElement("span");
      squad.className = "badge squad";
      squad.textContent = "SQUAD x" + fmt(friend.squad_size || 1);
      tags.appendChild(squad);
    }
    if (friend.long_session) {
      const long = document.createElement("span");
      long.className = "badge long";
      long.textContent = t("long_session");
      long.title = t("long_session_title");
      tags.appendChild(long);
    }
    if (!tags.children.length) tags.remove();

    if (friend.status === "in_game" && friend.join_url) {
      const join = document.createElement("a");
      join.className = "join-chip";
      join.href = friend.join_url;
      join.textContent = t("join");
      join.addEventListener("click", (event) => event.stopPropagation());
      card.querySelector(".card-side").appendChild(join);
    }
    if (friend.slot_hint) {
      const slot = document.createElement("span");
      slot.className = "slot-hint" + (friend.slot_hint === "Full" ? " full" : "");
      slot.textContent = slotText(friend.slot_hint);
      card.querySelector(".card-side").appendChild(slot);
    }

    card.addEventListener("click", () => openDetail(friend.roblox_id));
    friendList.appendChild(card);
  });
  refreshFriendAvatars();
}

let lastFriendsJson = "";

async function loadFriends(options) {
  const silent = !!(options && options.silent);
  const force = !!(options && options.force);
  const signal = beginRequest("friends");
  if (!silent) {
    clearError();
    friendList.innerHTML = '<div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div>';
  }
  if (!userId) await waitSession(3000);
  if (!userId) {
    friendList.innerHTML = "";
    el("friends-empty").classList.remove("hidden");
    if (!silent) showError(t("no_user") + " " + sessionHint());
    return;
  }

  try {
    const data = await fetchJson(apiUrl("/api/friends"), {
      signal: signal,
      force: force,
      ttl: 8000,
    });
    const serialized = JSON.stringify(data && data.friends);
    if (silent && serialized === lastFriendsJson) return;
    lastFriendsJson = serialized;
    // Keep roblox_id and userId stable on every list refresh, also if only
    // one of them came. A working avatar is never replaced by an empty one.
    const previous = new Map();
    asArray(allFriends).forEach((friend) => {
      if (!friend || typeof friend !== "object") return;
      const key = friend.roblox_id || friend.userId || friend.user_id;
      if (key) previous.set(String(key), friend);
    });
    allFriends = asArray(data && data.friends).map((friend) => {
      if (!friend || typeof friend !== "object") return friend;
      const rid = friend.roblox_id || friend.userId || friend.user_id;
      const old = rid ? previous.get(String(rid)) : null;
      const avatar = friend.avatar || (old && old.avatar) || null;
      const uid = friend.userId != null && friend.userId !== "" ? friend.userId : rid;
      return Object.assign({}, friend, { roblox_id: rid, userId: uid, avatar: avatar });
    });
    renderList();
  } catch (err) {
    if (isAbortError(err) || signal && signal.aborted) return;
    if (silent) return;
    friendList.innerHTML = "";
    showError(t("load_list_fail") + err.message);
  }
}

/* ---------- find a new player and add the player ---------- */

function findRow(player) {
  const row = document.createElement("div");
  row.className = "row";
  const label = document.createElement("span");
  const shown = player.displayName && player.displayName !== player.name
    ? player.displayName + " (@" + player.name + ")"
    : "@" + player.name;
  label.textContent = shown + " · ID " + fmt(player.id);
  const add = document.createElement("button");
  add.className = "chip";
  add.type = "button";
  add.textContent = t("find_add");
  add.addEventListener("click", () => addFoundFriend(player));
  row.appendChild(label);
  row.appendChild(add);
  return row;
}

function renderFind(data) {
  const box = el("find-body");
  box.innerHTML = "";
  if (data && data.user) {
    box.appendChild(findRow(data.user));
    return;
  }
  const candidates = asArray(data && data.candidates);
  const note = document.createElement("p");
  note.textContent = candidates.length
    ? t("find_none") + " " + t("find_candidates")
    : t("find_none");
  box.appendChild(note);
  candidates.forEach((player) => box.appendChild(findRow(player)));
}

async function addFoundFriend(player) {
  clearError();
  const buttons = document.querySelectorAll("#find-body .chip");
  buttons.forEach((node) => { node.disabled = true; });
  try {
    const data = await fetchJson(apiUrl("/api/friends"), {
      method: "POST",
      body: {
        user_id: userId,
        roblox_id: String(player.id),
        roblox: player.name,
      },
    });
    showNote(data.added ? t("find_added") : t("find_exists"));
    el("find-body").innerHTML = "";
    el("find-name").value = "";
    await loadFriends();
  } catch (err) {
    // A save failure is not a failed Roblox search.
    showError(t("find_save_fail") + err.message);
    buttons.forEach((node) => { node.disabled = false; });
  }
}

async function findFriend() {
  const raw = (el("find-name").value || "").trim();
  if (!raw) {
    showError(t("find_hint"));
    return;
  }
  clearError();
  el("find-body").textContent = t("loading");
  el("find-go").disabled = true;
  try {
    const data = await fetchJson(apiUrl("/api/search", { q: raw }));
    renderFind(data);
  } catch (err) {
    el("find-body").innerHTML = "";
    showError(t("find_fail") + err.message);
  } finally {
    el("find-go").disabled = false;
  }
}

function avatarBlock(friend) {
  const rid = friend.roblox_id;
  const full = friend.avatar_full || "";
  const head = friend.avatar_headshot || friend.avatar_full || "";
  if (!rid && !full && !head) return "";
  const startHead = !full;
  const startKind = startHead ? "avatar-headshot" : "avatar";
  const src = rid
    ? avatarProxyUrl(rid, startKind, friend.username)
    : (startHead ? head : full);
  return (
    '<div class="avatar-box">' +
      '<img id="hero-img" class="hero-img" alt="Avatar" src="' + escapeHtml(src) + '" ' +
        'data-avatar-id="' + escapeHtml(rid || "") + '" ' +
        'data-avatar-name="' + escapeHtml(friend.username || "") + '" ' +
        'data-avatar-kind="' + startKind + '" ' +
        'data-avatar-step="0" onerror="avatarFallback(this)" />' +
      (rid || (full && head)
        ? '<div class="avatar-toggle">' +
            '<button type="button" class="chip toggle' + (startHead ? "" : " active") + '" data-kind="full">' + t("full_body") + '</button>' +
            '<button type="button" class="chip toggle' + (startHead ? " active" : "") + '" data-kind="head">' + t("headshot") + '</button>' +
          "</div>"
        : "") +
    "</div>"
  );
}

function accountAge(created) {
  if (!created) return null;
  const time = Date.parse(created + "T00:00:00Z");
  if (isNaN(time)) return null;
  return Math.max(0, Math.floor((Date.now() - time) / 86400000));
}

function priceLabel(item) {
  if (item.price_status === "free" || item.price === 0) return t("price_free");
  if (item.price_status === "off_sale") return t("price_off_sale");
  if (item.price_status === "hidden") return t("price_hidden");
  if (item.price_status === "unknown") return t("price_unknown");
  if (item.price != null) return fmt(item.price) + " R$";
  return t("price_unknown");
}

// The total counts only items with a known price. Hidden or off-sale items do
// not zero it; a note tells how many items are missing from the sum.
function outfitCostText(friend) {
  const items = friend.skin_items || 0;
  if (!items) return "—";
  const total = friend.outfit_total != null ? friend.outfit_total : (friend.skin_cost || 0);
  const priced = friend.skin_priced != null ? friend.skin_priced : items;
  if (!priced) return t("price_unknown");
  if (!total) return t("price_free");
  return fmt(total) + " R$";
}

function outfitNote(friend) {
  const unpriced = friend.outfit_unpriced || 0;
  const errors = friend.skin_unknown || 0;
  let html = "";
  if (unpriced) {
    html += '<p class="outfit-note">' +
      escapeHtml(t("outfit_note", { count: fmt(unpriced) })) + "</p>";
  }
  if (errors) {
    html += '<p class="outfit-note">' +
      escapeHtml(t("outfit_error_note", { count: fmt(errors) })) + "</p>";
  }
  return html;
}

function renderFriend(friend) {
  const badges = [
    '<span class="badge"><span class="dot ' + dotClass(friend.status) + '"></span> ' +
      escapeHtml(statusText(friend.status_label)) + "</span>",
  ];
  if (friend.server_full) {
    badges.push('<span class="badge full">' + t("server_full") + "</span>");
  }
  if (friend.slot_hint && !friend.server_full) {
    badges.push('<span class="badge">' + escapeHtml(slotText(friend.slot_hint)) + "</span>");
  }
  if (friend.long_session) {
    badges.push('<span class="badge long">' + t("long_session") + "</span>");
  }
  if (friend.squad_label) {
    badges.push('<span class="badge squad">SQUAD x' + fmt(friend.squad_size || 1) + "</span>");
  }

  let gameBlock = "";
  if (friend.status === "in_game" && friend.game) {
    const players = friend.playing != null
      ? " · " + fmt(friend.playing) +
        (friend.max_players ? " / " + fmt(friend.max_players) : "") + " " + t("players")
      : "";
    gameBlock =
      '<div class="row"><span>' + t("playing_now") + "</span><b>" +
      escapeHtml(friend.game) + escapeHtml(players) + "</b></div>";
    if (friend.session_duration) {
      gameBlock +=
        '<div class="row"><span>' + t("session_time") + "</span><b>" +
        escapeHtml(friend.session_duration) + " (" + t("estimate") + ")</b></div>";
    }
  }

  const hint = friend.status_hint
    ? '<p class="hint">' + escapeHtml(friend.status_hint) + "</p>"
    : "";

  const actions = [];
  if (friend.status === "in_game" && friend.join_url) {
    actions.push(
      '<a class="btn primary" href="' + escapeHtml(friend.join_url) + '">' + t("join_friend_game") + "</a>"
    );
    if (friend.slot_hint) {
      actions.push(
        '<p class="slot-note">' + t("server_slots", { slot: escapeHtml(slotText(friend.slot_hint)) }) + "</p>"
      );
    }
  } else {
    actions.push(
      '<a class="btn primary" href="' + escapeHtml(friend.profile_url) + '" target="_blank" rel="noopener">' + t("open_profile") + "</a>"
    );
  }
  if (friend.status === "in_game" && friend.game_url) {
    actions.push(
      '<a class="btn ghost" href="' + escapeHtml(friend.game_url) + '" target="_blank" rel="noopener">' + t("game_page") + "</a>"
    );
  }
  if (friend.status === "in_game" && friend.share_text) {
    actions.push(
      '<button class="btn ghost share-server" type="button">' + t("invite_party") + "</button>"
    );
  }

  // Only items with a known price, 0 R$ and free items included. The rest
  // sits under a spoiler, so a hidden price cannot fill the card.
  const wornItems = asArray(friend.wearing);
  const knownPrice = (item) =>
    item.price != null || item.price_status === "free";
  const itemRow = (item) =>
    '<li><span class="item-dot">👕</span><span>' + escapeHtml(item.name || ("item " + item.id)) +
      ' <b class="price">' + escapeHtml(priceLabel(item)) + "</b>" +
    "</span></li>";
  const wearing = wornItems.filter(knownPrice).map(itemRow).join("");
  const hiddenItems = wornItems.filter((item) => !knownPrice(item));
  const hiddenBlock = hiddenItems.length
    ? '<details class="hidden-items"><summary>' +
        escapeHtml(t("show_hidden", { count: fmt(hiddenItems.length) })) +
      '</summary><ul class="items">' + hiddenItems.map(itemRow).join("") + "</ul></details>"
    : "";

  const badgeHtml = (friend.badges || []).map((badge) =>
    '<div class="badge-card">' +
      (badge.icon ? '<img class="badge-icon" alt="" src="' + escapeHtml(badge.icon) + '" onerror="this.style.display=&quot;none&quot;" />' : "") +
      '<div><div class="badge-name">' + escapeHtml(badge.name || "") + "</div>" +
      (badge.awarded ? '<div class="muted small">' + escapeHtml(badge.awarded) + "</div>" : "") +
      "</div></div>"
  ).join("");

  const sessions = (friend.sessions || []).map((item) =>
    '<li><time>' + escapeHtml(item.start) + "–" + escapeHtml(item.end) + "</time>" +
    '<span class="what">' + escapeHtml(item.game || "Game") + " · " +
    escapeHtml(item.duration) + (item.ongoing ? " · " + t("now") : "") + "</span></li>"
  ).join("");

  const history = asArray(friend.history).map((event) => {
    const what = event.status === "in_game" && event.game
      ? t("joined") + " " + escapeHtml(event.game)
      : escapeHtml(statusText(event.status_label));
    return (
      '<li><time>' + escapeHtml(event.at) + "</time>" +
      '<span class="what"><span class="dot ' + dotClass(event.status) + '"></span> ' +
      what + "</span></li>"
    );
  }).join("");

  const description = (friend.description || "").trim();
  const age = accountAge(friend.created);
  const ageText = age != null ? fmt(age) + " " + t("days") : "—";
  const costText = outfitCostText(friend);
  const costNote = outfitNote(friend);

  el("detail-body").innerHTML =
    '<section class="hero">' +
      avatarBlock(friend) +
      '<div class="hero-head">' +
        "<div>" +
          '<div class="hero-title">' + escapeHtml(friend.display_name || friend.username) + "</div>" +
          '<div class="hero-sub">@' + escapeHtml(friend.username) + " · ID " + fmt(friend.roblox_id) + "</div>" +
          '<div class="badges-row">' + badges.join(" ") + "</div>" +
          hint +
        "</div>" +
      "</div>" +
    "</section>" +

    '<div class="stats">' +
      '<div class="stat"><b>' + fmt(friend.friends) + "</b><span>" + t("friends") + "</span></div>" +
      '<div class="stat"><b>' + fmt(friend.followers) + "</b><span>" + t("followers") + "</span></div>" +
      '<div class="stat"><b>' + fmt(friend.followings) + "</b><span>" + t("following") + "</span></div>" +
    "</div>" +

    '<div class="actions">' + actions.join("") + "</div>" +

    '<section class="panel passport">' +
      '<div class="passport-head">' +
        '<span class="passport-mark">' + t("passport_mark") + "</span>" +
        '<span class="muted small">' + t("passport") + "</span>" +
      "</div>" +
      '<div class="row"><span>' + t("username") + "</span><b>@" + escapeHtml(friend.username) + "</b></div>" +
      '<div class="row"><span>' + t("user_id") + "</span><b>" + fmt(friend.roblox_id) + "</b></div>" +
      '<div class="row"><span>' + t("account_created") + "</span><b>" + escapeHtml(friend.created || "—") + "</b></div>" +
      '<div class="row"><span>' + t("account_age") + "</span><b>" + ageText + "</b></div>" +
      '<div class="row"><span>' + t("friends") + "</span><b>" + fmt(friend.friends) + "</b></div>" +
      '<div class="row"><span>' + t("followers") + "</span><b>" + fmt(friend.followers) + "</b></div>" +
      '<div class="row"><span>' + t("following") + "</span><b>" + fmt(friend.followings) + "</b></div>" +
      '<div class="row"><span>' + t("total_outfit") + "</span><b>" + costText + "</b></div>" +
      costNote +
      '<div class="actions"><button class="btn ghost share-passport" type="button">' + t("share_passport") + "</button></div>" +
    "</section>" +

    friendGamesBlock(friend) +

    '<section class="panel">' +
      "<h3>" + t("avatar_inspector") + "</h3>" +
      '<div class="outfit-total"><span>' + t("total_outfit") + "</span><b>" + costText + "</b></div>" +
      costNote +
      (wornItems.length
        ? '<div class="inspector" id="inspector"></div>'
        : '<p class="muted small">' + t("item_unavailable") + "</p>") +
    "</section>" +

    (friend.also_on_server && friend.also_on_server.length
      ? '<section class="panel">' +
          "<h3>" + t("also_on_server") + "</h3>" +
          '<ul class="items">' +
            asArray(friend.also_on_server).map((row) =>
              '<li><span class="item-dot">👥</span><span>' +
              escapeHtml(row.username) + " · ID " + fmt(row.roblox_id) + "</span></li>"
            ).join("") +
          "</ul>" +
        "</section>"
      : "") +

    '<section class="panel">' +
      "<h3>" + t("profile") + "</h3>" +
      '<div class="row"><span>' + t("account_created") + "</span><b>" + escapeHtml(friend.created || "—") + "</b></div>" +
      '<div class="row"><span>' + t("ban") + "</span><b>" + (friend.is_banned ? t("yes") : t("no")) + "</b></div>" +
      '<div class="row"><span>' + t("play_24h") + "</span><b>" +
        escapeHtml(friend.play_text_24h_en || friend.play_text_24h || "0m") + "</b></div>" +
      gameBlock +
      (description
        ? '<div class="desc">' + escapeHtml(description) + "</div>"
        : "") +
    "</section>" +

    (sessions
      ? '<section class="panel">' +
          "<h3>" + t("sessions_today") + "</h3>" +
          '<ul class="timeline">' + sessions + "</ul>" +
        "</section>"
      : "") +

    '<section class="panel">' +
      "<h3>" + t("on_avatar_now") + "</h3>" +
      (wearing
        ? '<ul class="items">' + wearing + "</ul>"
        : '<p class="muted small">' +
            (hiddenItems.length ? t("prices_unknown") : t("item_unavailable")) + "</p>") +
      hiddenBlock +
    "</section>" +

    '<section class="panel">' +
      "<h3>" + t("recent_badges") + "</h3>" +
      (badgeHtml
        ? '<div class="badge-list">' + badgeHtml + "</div>"
        : '<p class="muted small">' +
            escapeHtml(friend.badges_hint_key ? t(friend.badges_hint_key) : (friend.badges_hint || t("no_badges"))) +
            "</p>") +
    "</section>" +

    '<section class="panel">' +
      "<h3>" + t("history") + "</h3>" +
      (history
        ? '<ul class="timeline">' + history + "</ul>"
        : '<p class="muted small">' + t("no_events") + "</p>") +
    "</section>";

  const shareButton = el("detail-body").querySelector(".share-server");
  if (shareButton) {
    shareButton.addEventListener("click", () => shareOrCopy(friend.share_text));
  }
  const passportButton = el("detail-body").querySelector(".share-passport");
  if (passportButton) {
    passportButton.addEventListener("click", () => {
      const lines = [
        "Roblox Passport",
        "@" + (friend.username || "") + " · ID " + friend.roblox_id,
        t("account_age") + ": " + ageText,
        t("friends") + ": " + fmt(friend.friends),
        t("followers") + ": " + fmt(friend.followers),
        t("following") + ": " + fmt(friend.followings),
        t("total_outfit") + ": " + costText,
      ];
      shareOrCopy(lines.join("\n"));
    });
  }

  // Games of this player: one tap sends the place to a tool.
  el("detail-body").querySelectorAll(".gf-finder").forEach((button) => {
    button.addEventListener("click", () => {
      const place = button.dataset.place || "";
      closeDetail();
      switchView("tools");
      el("finder-place").value = place;
      loadServers();
    });
  });
  el("detail-body").querySelectorAll(".gf-watch").forEach((button) => {
    button.addEventListener("click", () => {
      const place = button.dataset.place || "";
      el("watch-place").value = place;
      closeDetail();
      switchView("tools");
      savePlaceWatch(place, false);
    });
  });

  if (el("inspector") && asArray(friend.wearing).length) {
    paintInspector(friend);
  }

  // Avatar view switcher: full body or headshot.
  const img = el("hero-img");
  if (img) {
    el("detail-body").querySelectorAll(".toggle").forEach((button) => {
      button.addEventListener("click", () => {
        const kind = button.dataset.kind === "full" ? "avatar" : "avatar-headshot";
        if (friend.roblox_id) {
          setAvatarSource(img, friend.roblox_id, friend.username, kind);
        } else {
          const sources = {
            avatar: friend.avatar_full || friend.avatar_headshot || "",
            "avatar-headshot": friend.avatar_headshot || friend.avatar_full || "",
          };
          img.src = sources[kind] || avatarPlaceholder(friend.username);
        }
        el("detail-body").querySelectorAll(".toggle").forEach((node) => {
          node.classList.toggle("active", node === button);
        });
      });
    });
  }

  lastFriend = friend;
}

let lastFriendJson = "";

async function loadFriend(id, options) {
  const silent = !!(options && options.silent);
  clearError();
  friendsView.classList.add("hidden");
  statsView.classList.add("hidden");
  gamesView.classList.add("hidden");
  toolsView.classList.add("hidden");
  adminView.classList.add("hidden");
  detailView.classList.remove("hidden");
  backBtn.classList.remove("hidden");
  subtitle.textContent = t("subtitle_detail");
  if (!silent) {
    el("detail-body").innerHTML = '<p class="muted small">' + t("loading_profile") + "</p>";
  }

  const signal = beginRequest("detail");
  try {
    currentId = id;
    const data = await fetchJson(apiUrl("/api/friend/" + encodeURIComponent(id)), {
      signal: signal,
      force: !!(options && options.force),
      ttl: 10000,
    });
    const serialized = JSON.stringify(data);
    if (silent && serialized === lastFriendJson) return;
    lastFriendJson = serialized;
    renderFriend(data);
  } catch (err) {
    if (isAbortError(err) || (signal && signal.aborted)) return;
    el("detail-body").innerHTML = "";
    showError(t("load_profile_fail") + err.message);
  }
}

// Where a slot sits on the avatar, as a fraction of its height.
function inspectorZone(slot) {
  const key = String(slot || "").toLowerCase();
  if (/(hat|hair|face|head|neck|accessor)/.test(key)) return 0.12;
  if (/(waist|back|front|shoulder)/.test(key)) return 0.42;
  if (/(shirt|pants|t-shirt|tshirt|body|package|dress)/.test(key)) return 0.58;
  return 0.5;
}

// Cards of the worn items sit above the avatar, with a line to each zone.
function paintInspector(friend) {
  const all = asArray(friend.wearing);
  const items = all.filter((item) => item.price != null || item.price_status === "free");
  const box = el("inspector");
  if (!box) return;
  if (!items.length) {
    // No lines for hidden items: only a short note stays.
    box.innerHTML = all.length
      ? '<p class="muted small">' +
        escapeHtml(t("inspector_hidden", { count: fmt(all.length) })) + "</p>"
      : "";
    return;
  }
  const cards = items.map((item, index) => {
    const slot = item.slot
      ? t("slot") + ": " + escapeHtml(item.slot)
      : t("item") + " " + fmt(item.id);
    return (
      '<div class="inspector-card" data-index="' + index + '">' +
        '<div class="inspector-card-name">' + escapeHtml(item.name || "item " + item.id) + "</div>" +
        '<div class="muted small">' + slot + "</div>" +
        '<div class="inspector-card-price">' + escapeHtml(priceLabel(item)) + "</div>" +
      "</div>"
    );
  }).join("");
  box.innerHTML =
    '<svg class="inspector-lines" aria-hidden="true"></svg>' +
    '<div class="inspector-cards">' + cards + "</div>" +
    '<div class="inspector-stage">' +
      avatarTag(friend.roblox_id, friend.username, "avatar", "inspector-avatar") +
    '</div>';

  const svg = box.querySelector(".inspector-lines");
  const avatar = box.querySelector(".inspector-avatar");
  if (!svg || !avatar) return;

  const draw = () => {
    const base = box.getBoundingClientRect();
    const img = avatar.getBoundingClientRect();
    if (!base.width || !img.width) return;
    const w = Math.round(base.width);
    const h = Math.round(base.height);
    svg.setAttribute("viewBox", "0 0 " + w + " " + h);
    svg.setAttribute("width", w);
    svg.setAttribute("height", h);
    const parts = [];
    items.forEach((item, index) => {
      const card = box.querySelector('.inspector-card[data-index="' + index + '"]');
      if (!card) return;
      const rect = card.getBoundingClientRect();
      // Keep every line and dot inside the box, also on a narrow phone.
      const clamp = (value, size) => Math.max(1, Math.min(Math.max(1, size - 1), value));
      const x1 = clamp(rect.left - base.left + rect.width / 2, w);
      const y1 = clamp(rect.bottom - base.top, h);
      const spread = items.length > 1 ? index / (items.length - 1) : 0.5;
      const x2 = clamp(img.left - base.left + img.width * (0.24 + 0.52 * spread), w);
      const y2 = clamp(img.top - base.top + img.height * inspectorZone(item.slot), h);
      const mid = clamp(y1 + Math.max(8, (y2 - y1) / 2), h);
      parts.push(
        '<path d="M' + x1.toFixed(1) + " " + y1.toFixed(1) +
        " L" + x1.toFixed(1) + " " + mid.toFixed(1) +
        " L" + x2.toFixed(1) + " " + mid.toFixed(1) +
        " L" + x2.toFixed(1) + " " + y2.toFixed(1) + '" />'
      );
      parts.push('<circle cx="' + x2.toFixed(1) + '" cy="' + y2.toFixed(1) + '" r="3" />');
    });
    svg.innerHTML = parts.join("");
  };

  draw();
  requestAnimationFrame(draw);
  if (!avatar.complete) avatar.addEventListener("load", draw);
}

// Telegram calls fail outside the Telegram client. Never let that break a flow.
function showNote(text) {
  try {
    if (tg && tg.showAlert) tg.showAlert(text);
  } catch (err) {
    // Not inside Telegram: the note is not needed.
  }
}

function shareOrCopy(text) {
  const done = (ok) => showNote(ok ? t("copied") : t("copy_failed"));
  if (!text) {
    showNote(t("nothing_share"));
    return;
  }
  // Inside Telegram, hand the text to the share sheet.
  if (tg && tg.openTelegramLink) {
    try {
      const cut = text.length > 900 ? text.slice(0, 900) + "…" : text;
      tg.openTelegramLink(
        "https://t.me/share/url?url=" + encodeURIComponent(cut.slice(0, 200)) +
        "&text=" + encodeURIComponent(cut)
      );
      return;
    } catch (err) {
      // Fall through to the clipboard.
    }
  }
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(() => done(true), () => done(false));
    return;
  }
  showNote(t("copy_unavailable"));
}

function slotBadge(item) {
  if (!item.slot_hint) return "";
  return '<span class="slot-hint' + (item.slot_hint === "Full" ? " full" : "") +
    '">' + escapeHtml(slotText(item.slot_hint)) + "</span>";
}

function radarServer(item) {
  const friends = (item.friends || [])
    .map((friend) => escapeHtml(friend.username))
    .join(", ");
  const players = item.playing != null
    ? '<div class="muted small">' + fmt(item.playing) +
        (item.max_players ? " / " + fmt(item.max_players) : "") + " " + t("players") + "</div>"
    : "";
  const full = item.full
    ? '<span class="badge full">' + t("server_full") + "</span>"
    : "";
  const join = item.web_join_url
    ? '<a class="btn primary" href="' + escapeHtml(item.web_join_url) +
        '" target="_blank" rel="noopener">' + t("join_game") + "</a>"
    : "";
  const share = item.share_text
    ? '<button class="btn ghost share" type="button">' + t("share_server") + "</button>"
    : "";
  return (
    '<div class="radar-card" data-share="' + escapeHtml(item.share_text || "") + '">' +
      "<h3>" + escapeHtml(item.game || "Game") + "</h3>" +
      '<div class="muted small">' + friends + "</div>" +
      players + full + slotBadge(item) +
      '<div class="actions">' + join + share + "</div>" +
    "</div>"
  );
}

function bindShare() {
  el("radar-body").querySelectorAll(".share").forEach((button) => {
    button.addEventListener("click", () => {
      const card = button.closest("[data-share]");
      if (card) shareOrCopy(card.dataset.share || "");
    });
  });
  el("stats-body").querySelectorAll(".share").forEach((button) => {
    button.addEventListener("click", () => {
      const card = button.closest("[data-share]");
      if (card) shareOrCopy(card.dataset.share || "");
    });
  });
}

function renderRadar(data) {
  data = asObject(data);
  lastRadar = data;
  const servers = asArray(data.servers).map(radarServer).join("");
  const games = asArray(data.games).map((item) =>
    '<div class="row"><span>' + escapeHtml(item.game || "Game") +
      "</span><b>" + t("friends_count", { count: fmt(item.count) }) + "</b></div>"
  ).join("");

  el("radar-body").innerHTML =
    '<section class="panel">' +
      "<h3>" + t("same_server") + "</h3>" +
      (servers || '<p class="muted small">' + t("none_shared") + "</p>") +
    "</section>" +
    '<section class="panel">' +
      "<h3>" + t("same_game") + "</h3>" +
      (games || '<p class="muted small">' + t("none_same_game") + "</p>") +
    "</section>";

  bindShare();
}

async function loadRadar(options) {
  const silent = !!(options && options.silent);
  const force = !!(options && options.force);
  const signal = beginRequest("radar");
  if (!silent) {
    clearError();
    el("radar-body").innerHTML = '<p class="muted small">' + t("radar_loading") + "</p>";
  }
  if (!userId) {
    el("radar-body").innerHTML = "";
    if (!silent) showError(t("no_user") + " " + sessionHint());
    return;
  }
  try {
    const data = await fetchJson(apiUrl("/api/radar"), {
      signal: signal,
      force: force,
      ttl: 10000,
    });
    renderRadar(data);
  } catch (err) {
    if (isAbortError(err) || (signal && signal.aborted) || silent) return;
    el("radar-body").innerHTML = "";
    showError(t("radar_fail") + err.message);
  }
}

function heatmapBlock(heat) {
  const head = "<h3>" + t("active_hours") + "</h3>";
  if (!heat || !heat.total) {
    return '<section class="panel">' + head +
      '<p class="muted small">' + t("no_activity") + "</p></section>";
  }
  const hours = asArray(heat.hours);
  const max = Math.max.apply(null, hours.concat([1]));
  const cells = hours.map((count, hour) => {
    const label = String(hour).padStart(2, "0") + ":00";
    return '<div class="heat-cell" title="' + label + " — " + fmt(count) +
      '"><span style="height:' + Math.round((count / max) * 100) + '%"></span></div>';
  }).join("");
  const peak = heat.peak_hour != null
    ? String(heat.peak_hour).padStart(2, "0") + ":00"
    : "—";
  return (
    '<section class="panel">' + head +
      '<div class="heatmap">' + cells + "</div>" +
      '<div class="heat-labels"><span>00:00</span><span>06:00</span><span>12:00</span>' +
        "<span>18:00</span><span>23:00</span></div>" +
      '<p class="muted small">' + t("peak_hour", { hour: peak }) + "</p>" +
    "</section>"
  );
}

function streaksBlock(streaks) {
  const rows = asArray(streaks).map((row) =>
    '<div class="row"><span>' +
      miniAvatar(row) +
      escapeHtml(row.username || "") +
    "</span><b>" + escapeHtml(row.days_text) + "</b></div>"
  ).join("");
  return (
    '<section class="panel"><h3>' + t("play_streaks") + "</h3>" +
      (rows || '<p class="muted small">' + t("no_streaks") + "</p>") +
    "</section>"
  );
}

function squadsBlock(squads) {
  const rows = asArray(squads).map((item) => {
    const friends = asArray(item.friends)
      .map((friend) => escapeHtml(friend.username))
      .join(", ");
    const join = item.web_join_url
      ? '<a class="btn primary" href="' + escapeHtml(item.web_join_url) +
          '" target="_blank" rel="noopener">' + t("join_game") + "</a>"
      : "";
    const share = item.share_text
      ? '<button class="btn ghost share" type="button">' + t("share_server") + "</button>"
      : "";
    return (
      '<div class="radar-card" data-share="' + escapeHtml(item.share_text || "") + '">' +
        "<h3>" + escapeHtml(item.game || "Game") + " · SQUAD x" + fmt(item.count) + "</h3>" +
        '<div class="muted small">' + friends + "</div>" +
        (item.playing != null
          ? '<div class="muted small">' + fmt(item.playing) +
              (item.max_players ? " / " + fmt(item.max_players) : "") + " " + t("players") + "</div>"
          : "") +
        slotBadge(item) +
        '<div class="actions">' + join + share + "</div>" +
      "</div>"
    );
  }).join("");
  return (
    '<section class="panel"><h3>' + t("squads_one_server") + "</h3>" +
      (rows || '<p class="muted small">' + t("no_squad") + "</p>") +
    "</section>"
  );
}

function switchesBlock(switches) {
  const rows = asArray(switches).map((row) =>
    '<div class="switch-row">' +
      '<div class="row"><span>' +
        miniAvatar(row) +
        escapeHtml(row.username || "") +
      "</span><b>" + t("switches", { count: fmt(row.count) }) + "</b></div>" +
      '<div class="muted small">' + escapeHtml(asArray(row.games).join(" → ")) + "</div>" +
    "</div>"
  ).join("");
  return (
    '<section class="panel"><h3>' + t("game_switches") + "</h3>" +
      (rows || '<p class="muted small">' + t("no_switches") + "</p>") +
    "</section>"
  );
}

function renderStats(data) {
  data = asObject(data);
  const top = asArray(data.top_games).map((row) => {
    const share = data.total_seconds
      ? Math.max(4, Math.round((row.seconds / data.total_seconds) * 100))
      : 0;
    return (
      '<div class="game-row">' +
        '<div class="game-row-head">' +
          "<b>" + escapeHtml(row.game || "Unknown game") + "</b>" +
          "<span>" + escapeHtml(row.duration) + "</span>" +
        "</div>" +
        '<div class="bar"><span style="width:' + share + '%"></span></div>' +
        '<div class="muted small">' + fmt(row.sessions) + " " + t("sessions") + "</div>" +
      "</div>"
    );
  }).join("");

  const timeline = asArray(data.timeline).map((item) =>
    '<li><time>' + escapeHtml(item.start) + "</time>" +
    '<span class="what"><b>' + escapeHtml(item.username || "Friend") + "</b> · " +
    escapeHtml(item.game || "Game") + " · " + escapeHtml(item.duration) +
    (item.ongoing ? " · " + t("now") : "") + "</span></li>"
  ).join("");

  const active = asArray(data.active_friends).map((row) =>
    '<div class="row"><span>' +
      miniAvatar(row) +
      escapeHtml(row.username || "") + "</span><b>" + escapeHtml(row.duration) + "</b></div>"
  ).join("");

  const summary =
    '<div class="stats">' +
      '<div class="stat"><b>' + escapeHtml(data.total_text || "0m") + "</b><span>" + t("play_time") + "</span></div>" +
      '<div class="stat"><b>' + fmt(data.friends_active) + "</b><span>" + t("active_friends") + "</span></div>" +
      '<div class="stat"><b>' + fmt(data.sessions_count) + "</b><span>" + t("sessions") + "</span></div>" +
    "</div>";

  let body = summary;
  if (statsFilter === "squads") {
    body += squadsBlock(data.squads);
  } else if (statsFilter === "switches") {
    body += switchesBlock(data.switches);
  } else {
    body +=
      '<section class="panel">' +
        "<h3>" + t("top_games") + "</h3>" +
        (top || '<p class="muted small">' + t("no_games") + "</p>") +
      "</section>" +
      '<section class="panel">' +
        "<h3>" + t("most_active") + "</h3>" +
        (active || '<p class="muted small">' + t("nobody_played") + "</p>") +
      "</section>" +
      '<section class="panel">' +
        "<h3>" + t("timeline") + "</h3>" +
        (timeline
          ? '<ul class="timeline">' + timeline + "</ul>"
          : '<p class="muted small">' + t("no_sessions") + "</p>") +
      "</section>" +
      heatmapBlock(data.heatmap) +
      streaksBlock(data.streaks) +
      squadsBlock(data.squads) +
      switchesBlock(data.switches);
  }

  el("stats-body").innerHTML = body;
  bindShare();
}

async function loadStats(options) {
  const silent = !!(options && options.silent);
  const force = !!(options && options.force);
  const signal = beginRequest("stats");
  if (!silent) {
    clearError();
    el("stats-body").innerHTML = '<div class="skeleton"></div><div class="skeleton"></div>';
  }
  if (!userId) {
    el("stats-body").innerHTML = "";
    if (!silent) showError(t("no_user") + " " + sessionHint());
    return;
  }
  try {
    statsData = await fetchJson(apiUrl("/api/stats"), {
      signal: signal,
      force: force,
      ttl: 15000,
    });
    renderStats(statsData);
    loadUpdates(signal);
  } catch (err) {
    if (isAbortError(err) || (signal && signal.aborted) || silent) return;
    el("stats-body").innerHTML = "";
    showError(t("load_activity_fail") + err.message);
  }
}

/* ---------- Tools: server finder, invite card, watchers ---------- */

let shareName = "";

function serverCard(item) {
  const players =
    fmt(item.playing) + (item.max_players ? " / " + fmt(item.max_players) : "") + " " + t("players");
  const ping = item.ping != null ? " · ping " + fmt(item.ping) + " ms" : "";
  const fps = item.fps != null ? " · " + fmt(item.fps) + " fps" : "";
  const join = item.web_join_url
    ? '<a class="btn primary" href="' + escapeHtml(item.web_join_url) +
        '" target="_blank" rel="noopener">' + t("join") + "</a>"
    : "";
  const share = item.web_join_url
    ? '<button class="btn ghost share" type="button" data-share="' +
        escapeHtml("🎮 " + (shareName || "Roblox") + " server\nJoin: " + item.web_join_url) +
        '">' + t("share_server") + "</button>"
    : "";
  return (
    '<div class="radar-card server-card">' +
      '<div class="muted small">' + players + ping + fps + "</div>" +
      slotBadge(item) +
      (item.id ? '<div class="muted small server-id">Server: ' + escapeHtml(item.id) + "</div>" : "") +
      '<div class="actions">' + join + share + "</div>" +
    "</div>"
  );
}

const FINDER_PAGE = 12;
let finderNext = null;
let finderToken = 0;
let finderTimer = null;
let finderAbort = null;

function bindShareButtons(root) {
  if (!root) return;
  root.querySelectorAll(".share").forEach((button) => {
    if (button.dataset.bound) return;
    button.dataset.bound = "1";
    button.addEventListener("click", () => shareOrCopy(button.dataset.share || ""));
  });
}

// Paint one small slice. The server sends 12 cards at a time, so a big game
// never builds hundreds of cards in one go.
function drawServers(items) {
  const list = el("finder-list");
  if (!list || !items || !items.length) return;
  list.insertAdjacentHTML("beforeend", items.map(serverCard).join(""));
  bindShareButtons(list);
}

function setFinderMore(show, busy) {
  const more = el("finder-more");
  if (!more) return;
  more.classList.toggle("hidden", !show);
  more.disabled = !!busy;
  more.textContent = busy ? t("loading") : t("load_more");
}

async function loadServers(options) {
  const place = (el("finder-place").value || "").trim();
  const sort = el("finder-sort").value || "asc";
  const append = !!(options && options.append);
  if (!place) {
    el("finder-body").innerHTML = '<p class="muted small">' + t("enter_place") + "</p>";
    return;
  }
  // A new search cancels the answer of the old one.
  if (finderAbort) finderAbort.abort();
  const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
  finderAbort = controller;
  const token = ++finderToken;
  const cursor = append ? finderNext : null;
  if (!append) {
    finderNext = null;
    el("finder-body").innerHTML = '<div class="skeleton"></div><div class="skeleton"></div>';
  } else {
    setFinderMore(true, true);
  }
  try {
    const data = await fetchJson(
      apiUrl("/api/servers", {
        place_id: place,
        sort: sort,
        filter: sort === "asc"
          ? (el("finder-filter") && el("finder-filter").value) || "free"
          : "",
        limit: FINDER_PAGE,
        cursor: cursor || "",
      }),
      controller ? { signal: controller.signal } : undefined
    );
    if (token !== finderToken) return;
    if (data.name) shareName = data.name;
    finderNext = data.next_cursor || null;
    const servers = Array.isArray(data.servers) ? data.servers : [];
    if (!append) {
      const meta = [
        escapeHtml(data.name || "Place " + place),
        t("servers", { count: fmt(data.returned || servers.length) }),
      ];
      if (data.age_seconds != null) {
        meta.push(t("finder_age", { age: fmt(data.age_seconds) }));
      }
      el("finder-body").innerHTML =
        '<p class="muted small">' + meta.join(" · ") + "</p>" +
        '<p class="muted small finder-warning">' + t("finder_warning") + "</p>" +
        '<div id="finder-list"></div>' +
        '<div class="actions"><button class="btn ghost hidden" id="finder-more" type="button">' +
          t("load_more") + "</button></div>";
      el("finder-more").addEventListener("click", () => {
        clearTimeout(finderTimer);
        finderTimer = setTimeout(() => loadServers({ append: true }), 150);
      });
    }
    if (!servers.length && !append) {
      el("finder-list").innerHTML =
        '<p class="muted small">' +
        (data.list_ok === false ? t("finder_api_error") : t("no_servers")) +
        "</p>";
      setFinderMore(false, false);
      return;
    }
    drawServers(servers);
    setFinderMore(!!finderNext, false);
  } catch (err) {
    if (err && err.name === "AbortError") return;
    if (token !== finderToken) return;
    if (append) {
      setFinderMore(true, false);
      showError(t("load_servers_fail") + err.message);
      return;
    }
    el("finder-body").innerHTML = "";
    showError(t("load_servers_fail") + err.message);
  }
}

async function makeInvite() {
  const text = (el("invite-place").value || "").trim();
  const instance = (el("invite-instance").value || "").trim();
  if (!text) {
    el("invite-body").innerHTML = '<p class="muted small">' + t("enter_place_link") + "</p>";
    return;
  }
  try {
    const data = await fetchJson("/api/invite", {
      method: "POST",
      body: { place_id: text, link: text, game_instance_id: instance },
    });
    el("invite-body").innerHTML =
      '<div class="radar-card" data-share="' + escapeHtml(data.share_text || "") + '">' +
        "<h3>" + escapeHtml(data.name || "Roblox") + "</h3>" +
        '<div class="muted small server-id">' + escapeHtml(data.join_url || "") + "</div>" +
        '<div class="actions">' +
          '<button class="btn primary" type="button" id="invite-share">' + t("share_telegram") + "</button>" +
          (data.web_join_url
            ? '<a class="btn ghost" href="' + escapeHtml(data.web_join_url) + '" target="_blank" rel="noopener">' + t("join") + "</a>"
            : "") +
        "</div>" +
      "</div>";
    const button = el("invite-share");
    if (button) {
      button.addEventListener("click", () => shareOrCopy(data.share_text || ""));
    }
  } catch (err) {
    el("invite-body").innerHTML = "";
    showError(t("invite_fail") + err.message);
  }
}

// A compact "2 h 5 min" span for the live timer.
function shortSpan(seconds) {
  const total = Math.max(0, Math.floor(Number(seconds) || 0));
  const days = Math.floor(total / 86400);
  const hours = Math.floor((total % 86400) / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  if (days) return days + " " + t("day_short") + " " + hours + " " + t("hour_short");
  if (hours) return hours + " " + t("hour_short") + " " + minutes + " " + t("min_short");
  if (minutes) return minutes + " " + t("min_short");
  return total + " " + t("since_short");
}

function tickWatchTimers() {
  const box = el("watch-body");
  if (!box) return;
  const now = Math.floor(Date.now() / 1000);
  box.querySelectorAll(".watch-since").forEach((node) => {
    const base = Number(node.dataset.since || 0);
    const started = Number(node.dataset.ts || now);
    node.textContent = t("place_watch_since", {
      ago: shortSpan(base + Math.max(0, now - started)),
    });
  });
}

function renderPlaceWatch(data) {
  const places = asArray(asObject(data).places);
  const now = Math.floor(Date.now() / 1000);
  const rows = places.map((item) => {
    const since =
      item.since_seconds != null
        ? '<div class="muted small watch-since" data-since="' + Number(item.since_seconds) +
          '" data-ts="' + now + '">' +
          escapeHtml(t("place_watch_since", { ago: shortSpan(item.since_seconds) })) + "</div>"
        : "";
    const next =
      item.next_estimate_seconds != null
        ? '<div class="muted small">' +
          escapeHtml(t("place_watch_next", { in: shortSpan(item.next_estimate_seconds) })) + "</div>"
        : "";
    const stamp = item.last_updated
      ? '<div class="muted small">' +
        escapeHtml(t("place_watch_last", {
          time: String(item.last_updated).replace("T", " ").replace("Z", " UTC").slice(0, 22),
        })) + "</div>"
      : "";
    const updates =
      item.updates
        ? '<div class="muted small">' +
          escapeHtml(t("place_watch_updates", { n: item.updates })) + "</div>"
        : "";
    return (
      '<div class="watch-item" data-place="' + item.place_id + '">' +
        '<div class="row"><span>' + escapeHtml(item.name) + " · ID " + fmt(item.place_id) +
        '</span><button class="chip unwatch" type="button" data-place="' + item.place_id +
        '">' + t("remove") + "</button></div>" +
        stamp + since + next + updates +
      "</div>"
    );
  }).join("");
  el("watch-body").innerHTML = rows || '<p class="muted small">' + t("no_watched") + "</p>";
  el("watch-body").querySelectorAll(".unwatch").forEach((button) => {
    button.addEventListener("click", () => savePlaceWatch(button.dataset.place, true));
  });
}

setInterval(tickWatchTimers, 1000);

async function loadAvatarAlerts() {
  const box = el("avatar-alerts");
  if (!box || (!userId && !initData)) return;
  const signal = beginRequest("avatarAlerts");
  try {
    const data = await fetchJson(apiUrl("/api/settings"), { signal: signal });
    if (signal && signal.aborted) return;
    box.checked = data.avatar_alerts !== false;
  } catch (err) {
    // The switch keeps its last value when the server is not reachable.
  }
}

const avatarAlertsInput = el("avatar-alerts");
if (avatarAlertsInput) {
  avatarAlertsInput.addEventListener("change", async () => {
    const wanted = avatarAlertsInput.checked;
    try {
      await fetchJson("/api/settings", {
        method: "POST",
        body: { avatar_alerts: wanted },
        ttl: 0,
      });
      haptic("light");
      showNote(t(wanted ? "avatar_alerts_on" : "avatar_alerts_off"));
    } catch (err) {
      avatarAlertsInput.checked = !wanted;
      showError(t("avatar_alerts_fail") + err.message);
    }
  });
}

async function loadPlaceWatch() {
  if (!userId && !initData) return;
  const signal = beginRequest("placeWatch");
  try {
    const data = await fetchJson(apiUrl("/api/place-watch"), { signal: signal });
    if (signal && signal.aborted) return;
    renderPlaceWatch(data);
  } catch (err) {
    if (isAbortError(err) || (signal && signal.aborted)) return;
    el("watch-body").innerHTML = "";
    showError(t("load_watch_fail") + err.message);
  }
}

async function savePlaceWatch(place, remove) {
  try {
    const data = await fetchJson("/api/place-watch", {
      method: "POST",
      body: { place_id: place, remove: !!remove },
    });
    renderPlaceWatch(data);
  } catch (err) {
    showError(t("save_place_fail") + err.message);
  }
}

el("finder-go").addEventListener("click", () => {
  clearTimeout(finderTimer);
  finderTimer = setTimeout(() => loadServers(), 150);
});
// Typing and switching the sort must not fire a request per key.
el("finder-place").addEventListener("input", () => {
  const value = (el("finder-place").value || "").trim();
  clearTimeout(finderTimer);
  // A place id starts the server list at once; a name opens the live picks.
  if (/^\d+$/.test(value)) finderTimer = setTimeout(() => loadServers(), 400);
});
el("finder-sort").addEventListener("change", () => {
  clearTimeout(finderTimer);
  finderTimer = setTimeout(() => loadServers(), 150);
});
const finderFilter = el("finder-filter");
if (finderFilter) {
  finderFilter.addEventListener("change", () => {
    clearTimeout(finderTimer);
    finderTimer = setTimeout(() => loadServers(), 150);
  });
}
el("invite-go").addEventListener("click", makeInvite);
el("watch-go").addEventListener("click", () => {
  const place = (el("watch-place").value || "").trim();
  if (!/^\d+$/.test(place)) {
    showError(t("enter_place"));
    return;
  }
  savePlaceWatch(place, false);
});

// Live picks by an approximate name: a click fills the place id.
function bindGamePick(inputId, boxId, onPick) {
  const input = el(inputId);
  const box = el(boxId);
  if (!input || !box) return;
  let token = 0;
  let controller = null;
  let timer = null;
  const hide = () => {
    box.innerHTML = "";
    box.classList.add("hidden");
  };
  async function run() {
    const query = (input.value || "").trim();
    if (!query || /^\d+$/.test(query) || query.length < 2) {
      hide();
      return;
    }
    const mine = ++token;
    if (controller) controller.abort();
    controller = typeof AbortController !== "undefined" ? new AbortController() : null;
    try {
      const data = await fetchJson(
        apiUrl("/api/games-search", { q: query }),
        controller ? { signal: controller.signal } : undefined
      );
      if (mine !== token) return;
      const games = asArray(data.games).slice(0, 5);
      if (!games.length) {
        hide();
        return;
      }
      box.innerHTML = games.map((game) =>
        '<button class="game-chip pick-game" type="button" data-place="' + game.place_id + '">' +
          '<span class="game-chip-name">' + escapeHtml(game.name || ("place " + game.place_id)) + "</span>" +
          '<span class="game-chip-id">ID ' + fmt(game.place_id) + "</span>" +
        "</button>"
      ).join("");
      box.classList.remove("hidden");
      box.querySelectorAll(".pick-game").forEach((button) => {
        button.addEventListener("click", () => {
          input.value = button.dataset.place;
          hide();
          haptic("light");
          onPick();
        });
      });
    } catch (err) {
      if (!isAbortError(err)) hide();
    }
  }
  input.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(run, 350);
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      clearTimeout(timer);
      if (/^\d+$/.test((input.value || "").trim())) {
        hide();
        onPick();
        return;
      }
      run();
    }
  });
}

bindGamePick("finder-place", "finder-picks", () => loadServers());
bindGamePick("watch-place", "watch-picks", () => {
  const place = (el("watch-place").value || "").trim();
  if (/^\d+$/.test(place)) savePlaceWatch(place, false);
});

/* ---------- Games: search by genre or description ---------- */

let gamesToken = 0;

function gameSearchCard(game) {
  const play = game.web_join_url
    ? '<a class="btn primary" href="' + escapeHtml(game.web_join_url) +
      '" target="_blank" rel="noopener">' + t("games_play") + "</a>"
    : "";
  const players = game.playing != null
    ? '<span class="muted small">' + fmt(game.playing) + " " + t("players") + "</span>"
    : "";
  const shareLink = "https://www.roblox.com/games/" + encodeURIComponent(game.place_id);
  return (
    '<div class="radar-card server-card game-result">' +
      '<div class="row"><b>' + escapeHtml(game.name || "place " + game.place_id) + "</b>" +
        players + "</div>" +
      '<div class="muted small">Place ID ' + fmt(game.place_id) + "</div>" +
      '<div class="actions">' + play +
        '<button class="btn ghost game-empty" type="button" data-place="' + game.place_id + '">' +
          t("games_find_server") + "</button>" +
        '<button class="btn ghost game-watch" type="button" data-place="' + game.place_id + '">' +
          t("watch_update") + "</button>" +
        '<button class="btn ghost game-share" type="button" data-share="' +
          escapeHtml(shareLink) + '" data-name="' + escapeHtml(game.name || "") + '">' +
          t("games_share") + "</button>" +
      "</div>" +
    "</div>"
  );
}

const GAME_HISTORY_KEY = "rf-game-history";
const GAME_QUICK = ["хоррор", "паркур", "качалка", "симулятор", "гонки", "doors"];

function gameHistory() {
  try {
    const saved = JSON.parse(localStorage.getItem(GAME_HISTORY_KEY) || "[]");
    return Array.isArray(saved) ? saved.filter((item) => typeof item === "string").slice(0, 6) : [];
  } catch (err) {
    return [];
  }
}

function rememberGameQuery(query) {
  const list = gameHistory().filter((item) => item.toLowerCase() !== query.toLowerCase());
  list.unshift(query);
  try {
    localStorage.setItem(GAME_HISTORY_KEY, JSON.stringify(list.slice(0, 6)));
  } catch (err) {
    // A full storage must not stop the search.
  }
  renderGameChips();
}

function renderGameChips() {
  const quick = el("games-quick");
  const history = el("games-history");
  const chip = (query) =>
    '<button class="chip game-quick" type="button" data-q="' + escapeHtml(query) + '">' +
      escapeHtml(query) + "</button>";
  if (quick) quick.innerHTML = GAME_QUICK.map(chip).join("");
  if (history) {
    const list = gameHistory();
    history.innerHTML = list.length
      ? '<span class="muted small">' + t("games_history") + "</span>" + list.map(chip).join("")
      : "";
  }
  [quick, history].forEach((box) => {
    if (!box) return;
    box.querySelectorAll(".game-quick").forEach((button) => {
      button.addEventListener("click", () => {
        el("games-query").value = button.dataset.q || "";
        searchGames();
      });
    });
  });
}

async function shareGame(link, name) {
  const text = name ? name + " — " + link : link;
  try {
    if (navigator.share) {
      await navigator.share({ title: name || "Roblox", url: link });
      return;
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
      showError(t("games_shared"));
      return;
    }
    const share = "https://t.me/share/url?url=" + encodeURIComponent(link) +
      "&text=" + encodeURIComponent(name || "Roblox");
    window.open(share, "_blank", "noopener");
  } catch (err) {
    showError(t("games_api_error") + " " + err.message);
  }
}

async function searchGames() {
  const query = (el("games-query").value || "").trim();
  if (!query) {
    el("games-body").innerHTML = '<p class="muted small">' + t("games_enter") + "</p>";
    return;
  }
  const token = ++gamesToken;
  // A new search cancels the answer of the old one.
  cancelRequest("games");
  const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
  if (controller) viewSignals.games = controller;
  // The server writes one games_search audit row itself; no duplicate POST.
  el("games-body").innerHTML = '<p class="muted small">' + t("games_loading") + "</p>";
  try {
    const data = await fetchJson(
      apiUrl("/api/games-search", { q: query }),
      controller ? { signal: controller.signal } : undefined
    );
    if (token !== gamesToken) return;
    const games = asArray(data.games);
    if (!games.length) {
      el("games-body").innerHTML = '<p class="muted small">' +
        (data.list_ok === false ? t("games_api_error") : t("games_empty")) + "</p>";
      return;
    }
    rememberGameQuery(query);
    haptic("light");
    const head = (data.query
      ? '<p class="muted small">' + escapeHtml(t("games_mapped", { query: data.query })) + "</p>"
      : "") + (data.fallback
      ? '<p class="muted small game-note">' + escapeHtml(t("games_fallback")) + "</p>"
      : "");
    el("games-body").innerHTML = head + games.map(gameSearchCard).join("");
    el("games-body").querySelectorAll(".game-empty").forEach((button) => {
      button.addEventListener("click", () => {
        el("finder-place").value = button.dataset.place;
        switchView("tools");
        loadServers();
      });
    });
    el("games-body").querySelectorAll(".game-share").forEach((button) => {
      button.addEventListener("click", () => {
        haptic("light");
        shareGame(button.dataset.share, button.dataset.name);
      });
    });
    el("games-body").querySelectorAll(".game-watch").forEach((button) => {
      button.addEventListener("click", () => {
        haptic("light");
        savePlaceWatch(button.dataset.place, false);
        showNote(t("watch_added"));
      });
    });
  } catch (err) {
    if (token !== gamesToken || isAbortError(err)) return;
    el("games-body").innerHTML = "";
    showError(t("games_api_error") + " " + err.message);
  }
}

el("games-go").addEventListener("click", searchGames);
el("games-query").addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    searchGames();
  }
});
renderGameChips();

/* ---------- Tools: games of the linked account ---------- */

let lastGames = null;
let lastUpdates = null;

function gameChip(item) {
  return (
    '<button class="game-chip" type="button" data-place="' + item.place_id + '">' +
      '<span class="game-chip-name">' + escapeHtml(item.name || "place " + item.place_id) + "</span>" +
      '<span class="game-chip-id">ID ' + fmt(item.place_id) + "</span>" +
    "</button>"
  );
}

function gameGroup(title, items) {
  if (!Array.isArray(items) || !items.length) return "";
  return (
    '<div class="game-group"><span class="muted small">' + escapeHtml(title) + "</span>" +
      '<div class="game-chip-row">' + items.map(gameChip).join("") + "</div>" +
    "</div>"
  );
}

// The same place can be a favorite, a created game and a recent one.
// Each group may come as a list, as an object around a list, or be missing.
function uniqueGames(data) {
  data = asObject(data);
  const seen = new Set();
  const out = {};
  ["recent", "favorites", "created"].forEach((key) => {
    out[key] = asArray(data[key]).filter((item) => {
      if (!item || typeof item !== "object") return false;
      const place = String(item.place_id || "");
      if (!place || seen.has(place)) return false;
      seen.add(place);
      return true;
    });
  });
  // An older server sends one flat list of games.
  const flat = asArray(data.games).filter((item) => {
    if (!item || typeof item !== "object") return false;
    const place = String(item.place_id || "");
    if (!place || seen.has(place)) return false;
    seen.add(place);
    return true;
  });
  if (!out.recent.length && flat.length) out.recent = flat;
  return out;
}

// Recent games need the server cookie. Say why the block is empty.
function recentNote(data) {
  if (!data.roblox_user_id) return "";
  const key = {
    no_cookie: "recent_no_cookie",
    auth_denied: "recent_auth_denied",
    account_mismatch: "recent_account_mismatch",
    empty: "recent_empty",
    error: "recent_error",
  }[data.recent_status];
  return key ? t(key) : "";
}

function renderAccount(data) {
  const box = el("my-account-body");
  if (box) {
    const name = data.roblox_name
      ? "@" + data.roblox_name
      : data.roblox_user_id
        ? "ID " + fmt(data.roblox_user_id)
        : "";
    box.textContent = name
      ? t("account_linked", { name: name })
      : t("account_not_linked");
  }
  const passport = el("my-passport");
  if (passport) passport.disabled = !data.roblox_user_id;
}

function renderGames(data) {
  data = data && typeof data === "object" ? data : {};
  lastGames = data;
  const mine = uniqueGames(data);
  const friendGames = asArray(data.friends);
  const groups =
    gameGroup(t("my_games_recent"), mine.recent) +
    gameGroup(t("my_games_favorites"), mine.favorites) +
    gameGroup(t("my_games_created"), mine.created) +
    gameGroup(t("my_games_friends"), friendGames);
  const note = recentNote(data);
  const html =
    '<div class="game-pick"><span class="muted small">' + t("game_pick") + "</span>" +
    groups +
    (note ? '<p class="muted small game-note">' + escapeHtml(note) + "</p>" : "") +
    (!groups && !note ? '<p class="muted small">' + t("no_games_yet") + "</p>" : "") +
    "</div>";

  ["invite-games", "watch-games"].forEach((boxId) => {
    const box = el(boxId);
    if (!box) return;
    box.innerHTML = html;
    box.querySelectorAll(".game-chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        const place = chip.dataset.place;
        if (boxId === "invite-games") {
          el("invite-place").value = place;
          makeInvite();
        } else {
          el("watch-place").value = place;
          savePlaceWatch(place, false);
        }
      });
    });
  });
  renderFinderGames(data);
  renderAccount(data);
}

// The Server Finder shows the games of this chat, never the games of friends.
function renderFinderGames(data) {
  const box = el("finder-games");
  if (!box) return;
  const games = asArray(data.mine)
    .filter((item) => item && typeof item === "object" && item.place_id)
    .slice(0, 5);
  if (!games.length) {
    const linked = !!(data && data.roblox_user_id);
    box.innerHTML =
      '<p class="muted small">' + t(linked ? "finder_no_games" : "finder_no_account") + "</p>" +
      (linked
        ? ""
        : '<div class="actions"><button class="chip" id="finder-link" type="button">' +
          t("finder_link_account") + "</button></div>");
    const button = el("finder-link");
    if (button) {
      button.addEventListener("click", () => {
        const input = el("my-roblox");
        if (!input) return;
        input.scrollIntoView({ block: "center" });
        input.focus();
      });
    }
    return;
  }
  box.innerHTML =
    '<div class="game-pick"><span class="muted small">' + t("finder_my_games") + "</span>" +
      '<div class="game-chip-row">' + games.map(gameChip).join("") + "</div>" +
    "</div>";
  box.querySelectorAll(".game-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      el("finder-place").value = chip.dataset.place;
      loadServers();
    });
  });
}

async function loadMyGames() {
  if (!userId && !initData) return;
  const signal = beginRequest("myGames");
  try {
    const data = await fetchJson(apiUrl("/api/my-games"), { signal: signal });
    if (signal && signal.aborted) return;
    renderGames(data);
  } catch (err) {
    if (isAbortError(err) || (signal && signal.aborted)) return;
    showError(t("load_games_fail") + err.message);
  }
}

async function saveMyRoblox() {
  const raw = (el("my-roblox").value || "").trim();
  if (!raw) {
    showError(t("enter_roblox"));
    return;
  }
  try {
    await fetchJson(apiUrl("/api/link"), { method: "POST", body: { roblox: raw } });
    el("my-roblox").value = "";
    await loadMyGames();
    showNote(t("link_saved"));
  } catch (err) {
    showError(t("link_fail") + err.message);
  }
}

el("my-roblox-go").addEventListener("click", saveMyRoblox);
el("my-passport").addEventListener("click", () => {
  const id = lastGames && lastGames.roblox_user_id;
  if (id) openDetail(id);
});

/* ---------- Activity: game update events ---------- */

function updateItem(event) {
  const details = event.details
    ? '<details class="update-details"><summary>' + t("details") + "</summary>" +
      '<pre class="update-text">' + escapeHtml(event.details) + "</pre></details>"
    : "";
  const join = event.web_join_url
    ? '<a class="btn ghost" href="' + escapeHtml(event.web_join_url) +
      '" target="_blank" rel="noopener">' + t("join_game") + "</a>"
    : "";
  return (
    '<div class="update-item">' +
      '<div class="row"><b>' + escapeHtml(event.name || "Game") + "</b>" +
        '<span class="muted small">ID ' + fmt(event.place_id) + "</span></div>" +
      '<div class="muted small">' + escapeHtml(event.summary || "") + "</div>" +
      details +
      '<div class="actions">' + join + "</div>" +
    "</div>"
  );
}

function renderUpdates(data) {
  data = asObject(data);
  lastUpdates = data;
  const box = el("updates-body");
  if (!box) return;
  const rows = asArray(data.events).map(updateItem).join("");
  box.innerHTML =
    '<section class="panel"><h3>' + t("updates_title") + "</h3>" +
      (rows || '<p class="muted small">' + t("updates_empty") + "</p>") +
    "</section>";
}

async function loadUpdates(signal) {
  if (!userId && !initData) return;
  try {
    renderUpdates(await fetchJson(apiUrl("/api/updates"), { signal: signal }));
  } catch (err) {
    const box = el("updates-body");
    if (box) box.innerHTML = "";
    showError(t("load_updates_fail") + err.message);
  }
}

/* ---------- Admin: owner only ---------- */

let adminUserFilter = "";

function metaText(meta) {
  if (!meta) return "";
  let value = meta;
  if (typeof value === "string") {
    try {
      value = JSON.parse(value);
    } catch (err) {
      return value.slice(0, 120);
    }
  }
  if (!value || typeof value !== "object") return String(value).slice(0, 120);
  return Object.keys(value)
    .filter((key) => value[key] !== null && value[key] !== "")
    .slice(0, 4)
    .map((key) => key + "=" + String(value[key]).slice(0, 40))
    .join(" · ");
}

// The audit actions are stored as keys. The feed shows a plain sentence
// with the name of the chat, never the raw key.
function auditPhrase(action, meta) {
  meta = meta && typeof meta === "object" ? meta : {};
  const place = meta.place_id != null ? " · " + fmt(meta.place_id) : "";
  const query = meta.q ? ": " + String(meta.q).slice(0, 60) : "";
  const account = meta.username ? " @" + meta.username : "";
  const ru = {
    friend_add: "добавил друга",
    view_friends: "открыл вкладку «Друзья»",
    view_games: "открыл вкладку «Игры»",
    view_stats: "открыл вкладку «Активность»",
    view_tools: "открыл вкладку «Инструменты»",
    view_admin: "открыл админку",
    view_radar: "нажал на радар",
    games_search: "искал игры" + query,
    servers_lookup: "искал пустые серверы" + place,
    place_watch: meta.remove
      ? "снял наблюдение за игрой" + place
      : "следит за обновлением игры" + place,
    watch_game: meta.remove
      ? "убрал игру из наблюдения" + place
      : "добавил игру в наблюдение" + place,
    link_account: "привязал Roblox-аккаунт" + account,
    report: "отправил жалобу в книгу жалоб",
    audit_clear: "очистил лог действий",
    find_friend: "искал друга" + query,
    add_friend: "добавил друга" + query,
    remove_friend: "удалил друга",
  };
  const en = {
    friend_add: "added a friend",
    view_friends: "opened the Friends tab",
    view_games: "opened the Games tab",
    view_stats: "opened the Activity tab",
    view_tools: "opened the Tools tab",
    view_admin: "opened the admin panel",
    view_radar: "opened the radar",
    games_search: "searched games" + query,
    servers_lookup: "searched empty servers" + place,
    place_watch: meta.remove
      ? "stopped watching a game" + place
      : "started watching a game" + place,
    watch_game: meta.remove
      ? "removed a watched game" + place
      : "added a watched game" + place,
    link_account: "linked a Roblox account" + account,
    report: "sent a complaint",
    audit_clear: "cleared the action log",
    find_friend: "searched a friend" + query,
    add_friend: "added a friend" + query,
    remove_friend: "removed a friend",
  };
  const table = lang === "ru" ? ru : en;
  if (table[action]) return table[action];
  return String(action || "").replace(/_/g, " ");
}

function auditLine(event, who) {
  const phrase = auditPhrase(event.action, event.meta);
  return who ? who + " " + phrase : phrase;
}

function adminFeedBlock(data) {
  const names = {};
  (data.users || []).forEach((user) => {
    names[String(user.user_id)] = user.username || user.first_name || "";
  });
  const rows = (data.events || []).map((event) => {
    const who = event.username || names[String(event.user_id)] || "ID " + fmt(event.user_id);
    return (
      '<div class="audit-row" data-id="' + escapeHtml(String(event.id)) + '">' +
        '<div class="row"><b>' + escapeHtml(auditLine(event, who)) + "</b>" +
          '<span class="muted small">' + escapeHtml(event.created_at || "") + "</span>" +
          '<button class="chip audit-del" type="button" data-id="' +
            escapeHtml(String(event.id)) + '" aria-label="delete">✕</button></div>' +
        '<div class="muted small">ID ' + fmt(event.user_id) +
          (event.action ? " · " + escapeHtml(event.action) : "") + "</div>" +
        '<div class="muted small audit-meta">' + escapeHtml(metaText(event.meta)) + "</div>" +
      "</div>"
    );
  }).join("");
  const reports = (data.reports || []).map((report) =>
    '<div class="audit-row">' +
      '<div class="row"><b>@' + escapeHtml(report.username || "—") + "</b>" +
        '<span class="muted small">' + escapeHtml(report.created_at || "") + "</span></div>" +
      '<div class="muted small">ID ' + fmt(report.user_id) +
        (report.screen ? " · " + escapeHtml(report.screen) : "") + "</div>" +
      '<div class="report-text">' + escapeHtml(report.text || "") + "</div>" +
    "</div>"
  ).join("");
  return (
    adminWorkerBlock(data) +
    '<section class="panel">' +
      "<h3>" + t("admin_reports") + "</h3>" +
      (reports || '<p class="muted small">' + t("admin_reports_empty") + "</p>") +
    "</section>" +
    '<section class="panel">' +
      "<h3>" + t("admin_feed") +
        (adminUserFilter ? " · " + escapeHtml(names[adminUserFilter] || adminUserFilter) : "") +
      "</h3>" +
      '<div class="actions">' +
        (adminUserFilter
          ? '<button class="btn ghost audit-clear-user" type="button">' + t("admin_clear_user") + "</button>"
          : "") +
        '<button class="btn ghost audit-clear-all" type="button">' + t("admin_clear_all") + "</button>" +
      "</div>" +
      (rows || '<p class="muted small">' + t("admin_feed_empty") + "</p>") +
    "</section>"
  );
}

function adminWorkerBlock(data) {
  const rows = (data.worker || []).map((worker) =>
    '<div class="audit-row">' +
      '<div class="row"><b>' + escapeHtml(worker.name || "worker") + "</b>" +
        '<span class="muted small">' + fmt(worker.ticks) + " " + t("admin_worker_ticks") + "</span></div>" +
      '<div class="muted small">' + t("admin_worker_last") + ": " +
        escapeHtml(worker.last_seen || "—") + "</div>" +
      (worker.last_error
        ? '<div class="muted small audit-meta">' + t("admin_worker_error") + ": " +
          escapeHtml(worker.last_error) + " · " + escapeHtml(worker.error_at || "") + "</div>"
        : "") +
    "</div>"
  ).join("");
  const limits = data.limits || {};
  return (
    '<section class="panel">' +
      "<h3>" + t("admin_worker") + "</h3>" +
      (rows || '<p class="muted small">' + t("admin_worker_empty") + "</p>") +
      (limits.friends
        ? '<p class="muted small">' + t("admin_limits") + ": " +
          fmt(limits.friends) + " · " + fmt(limits.watch) + "</p>"
        : "") +
    "</section>"
  );
}

async function deleteAudit(payload) {
  const before = lastAdmin && Array.isArray(lastAdmin.events)
    ? JSON.parse(JSON.stringify(lastAdmin.events))
    : null;
  if (lastAdmin && Array.isArray(lastAdmin.events)) {
    if (payload.all) lastAdmin.events = [];
    else if (payload.user_id != null) {
      lastAdmin.events = lastAdmin.events.filter(
        (event) => String(event.user_id) !== String(payload.user_id)
      );
    } else {
      lastAdmin.events = lastAdmin.events.filter(
        (event) => String(event.id) !== String(payload.id)
      );
    }
    renderAdmin(lastAdmin);
  }
  haptic("medium");
  try {
    await fetchJson("/api/admin/audit/delete", { method: "POST", body: payload, ttl: 0 });
  } catch (err) {
    if (before && lastAdmin) {
      lastAdmin.events = before;
      renderAdmin(lastAdmin);
    }
    showError(t("admin_clear_fail") + err.message);
  }
}

function fillAdminUserSelect(data) {
  const select = el("admin-user");
  if (!select) return;
  const current = adminUserFilter;
  const options = ['<option value="">' + escapeHtml(t("admin_filter_all")) + "</option>"];
  (data.users || []).forEach((user) => {
    const label = user.username || user.first_name || "ID " + user.user_id;
    options.push(
      '<option value="' + escapeHtml(String(user.user_id)) + '">' +
        escapeHtml(label + " · " + user.user_id) + "</option>"
    );
  });
  select.innerHTML = options.join("");
  select.value = current;
  if (select.value !== current) {
    select.value = "";
    adminUserFilter = "";
  }
}

function renderAdmin(data) {
  lastAdmin = data;
  const stats = data.stats || {};
  const summary =
    '<div class="stats">' +
      '<div class="stat"><b>' + fmt(stats.users) + "</b><span>" + t("users") + "</span></div>" +
      '<div class="stat"><b>' + fmt(stats.friends) + "</b><span>" + t("friends") + "</span></div>" +
      '<div class="stat"><b>' + fmt(stats.tracked_targets) + "</b><span>" + t("tracked_targets") + "</span></div>" +
    "</div>";
  const cards = (data.users || []).map((user) => {
    const name = [user.first_name, user.last_name].filter(Boolean).join(" ");
    const label = (name || t("no_name")) + (user.username ? " @" + user.username : "");
    const friends = (user.friends || [])
      .map((row) =>
        '<li><span class="item-dot">👤</span><span>' + escapeHtml(row.username) +
        " · ID " + fmt(row.roblox_id) + "</span></li>"
      )
      .join("");
    const games = (user.watch_games || [])
      .concat(user.place_watchers || [])
      .map((row) =>
        '<li><span class="item-dot">🎮</span><span>' + escapeHtml(row.name) +
        " · ID " + fmt(row.place_id) + "</span></li>"
      )
      .join("");
    return (
      '<section class="panel admin-user">' +
        "<h3>" + escapeHtml(label) + "</h3>" +
        '<div class="row"><span>' + t("telegram_id") + "</span><b>" + fmt(user.user_id) + "</b></div>" +
        '<div class="row"><span>' + t("first_seen") + "</span><b>" + escapeHtml(user.first_seen || "—") + "</b></div>" +
        '<div class="row"><span>' + t("last_active") + "</span><b>" + escapeHtml(user.last_seen || "—") + "</b></div>" +
        (data.limits
          ? '<div class="row"><span>' + t("admin_limits") + "</span><b>" +
            fmt((user.friends || []).length) + "/" + fmt(data.limits.friends) + " · " +
            fmt((user.watch_games || []).length) + "/" + fmt(data.limits.watch) + "</b></div>"
          : "") +
        (friends ? '<ul class="items">' + friends + "</ul>" : '<p class="muted small">' + t("no_friends_user") + "</p>") +
        (games ? '<ul class="items">' + games + "</ul>" : "") +
      "</section>"
    );
  }).join("");
  fillAdminUserSelect(data);
  el("admin-body").innerHTML =
    summary +
    adminFeedBlock(data) +
    (cards || '<p class="muted small">' + t("no_users") + "</p>");
  el("admin-body").querySelectorAll(".audit-del").forEach((button) => {
    button.addEventListener("click", () => deleteAudit({ id: Number(button.dataset.id) }));
  });
  const clearUser = el("admin-body").querySelector(".audit-clear-user");
  if (clearUser) {
    clearUser.addEventListener("click", () => deleteAudit({ user_id: Number(adminUserFilter) }));
  }
  const clearAll = el("admin-body").querySelector(".audit-clear-all");
  if (clearAll) {
    clearAll.addEventListener("click", () => deleteAudit({ all: true }));
  }
}

async function loadAdmin() {
  const signal = beginRequest("admin");
  el("admin-body").innerHTML = '<div class="skeleton"></div><div class="skeleton"></div>';
  const extra = adminUserFilter ? { user: adminUserFilter } : undefined;
  try {
    const data = await fetchJson(apiUrl("/api/admin", extra), {
      signal: signal,
      force: true,
      ttl: 0,
    });
    if (signal && signal.aborted) return;
    renderAdmin(data);
  } catch (err) {
    if (isAbortError(err) || (signal && signal.aborted)) return;
    el("admin-body").innerHTML = "";
    showError(t("admin_fail") + err.message);
  }
}

el("admin-reload").addEventListener("click", loadAdmin);
const adminUserSelect = el("admin-user");
if (adminUserSelect) {
  adminUserSelect.addEventListener("change", () => {
    adminUserFilter = adminUserSelect.value || "";
    loadAdmin();
  });
}

async function loadMe() {
  try {
    const me = await fetchJson(apiUrl("/api/me"));
    if (me.is_admin) el("tab-admin").classList.remove("hidden");
  } catch (err) {
    // The Admin tab stays hidden.
  }
}

/* ---------- Complaint book ---------- */

async function sendReport() {
  const box = el("report-body");
  const text = (el("report-text").value || "").trim();
  if (!text) {
    showError(t("report_empty"));
    return;
  }
  const button = el("report-go");
  button.disabled = true;
  try {
    const data = await fetchJson("/api/report", {
      method: "POST",
      ttl: 0,
      body: {
        text: text,
        screen: currentView,
        page: location.pathname,
      },
    });
    el("report-text").value = "";
    haptic("success");
    box.textContent = data.forwarded ? t("report_ok") : t("report_saved");
  } catch (err) {
    box.textContent = "";
    showError(t("report_fail") + err.message);
  } finally {
    button.disabled = false;
  }
}

if (el("report-go")) el("report-go").addEventListener("click", sendReport);

/* ---------- soft auto refresh of the open tab ---------- */

const AUTO_REFRESH_MS = 25000;
let autoRefreshTimer = null;

function autoRefresh() {
  if (document.visibilityState && document.visibilityState !== "visible") return;
  if (!userId) return;
  if (!detailView.classList.contains("hidden")) {
    if (currentId) loadFriend(currentId, { silent: true });
    return;
  }
  if (currentView === "friends") loadFriends({ silent: true });
  else if (currentView === "stats") loadStats({ silent: true });
  else if (currentView === "admin") {
    loadAdmin();
    loadRadar({ silent: true });
  }
}

if (autoRefreshTimer) clearInterval(autoRefreshTimer);
autoRefreshTimer = setInterval(autoRefresh, AUTO_REFRESH_MS);
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") autoRefresh();
});

/* ---------- soft deploy update check ---------- */

let knownVersion = null;

async function checkVersion() {
  if (document.visibilityState && document.visibilityState !== "visible") return;
  try {
    const data = await fetchJson(apiUrl("/api/version"), { ttl: 0 });
    if (!data || !data.version) return;
    if (knownVersion && data.version !== knownVersion) {
      const bar = el("update-bar");
      if (bar) bar.classList.remove("hidden");
    }
    knownVersion = data.version;
  } catch (err) {
    // A version check never shows an error.
  }
}

const updateGo = el("update-go");
if (updateGo) {
  updateGo.addEventListener("click", () => {
    // The signed user_id stays in the query string, so the reload keeps it.
    location.reload();
  });
}
setInterval(checkVersion, 120000);
checkVersion();

/* ---------- language switch ---------- */

const langToggle = el("lang-toggle");

function applyStaticLanguage() {
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-i18n]").forEach((node) => {
    node.textContent = t(node.dataset.i18n);
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((node) => {
    node.placeholder = t(node.dataset.i18nPlaceholder);
  });
  document.querySelectorAll("[data-i18n-aria]").forEach((node) => {
    node.setAttribute("aria-label", t(node.dataset.i18nAria));
  });
  langToggle.textContent = lang === "ru" ? "EN" : "RU";
  langToggle.setAttribute("aria-label", lang === "ru" ? "Switch to English" : "Переключить на русский");
}

function setLanguage(next) {
  lang = next === "ru" ? "ru" : "en";
  localStorage.setItem("rf-lang", lang);
  applyStaticLanguage();
  const detailOpen = !detailView.classList.contains("hidden");

  if (detailOpen) {
    subtitle.textContent = t("subtitle_detail");
    if (lastFriend) renderFriend(lastFriend);
  } else {
    subtitle.textContent = t("subtitle_" + (currentView === "stats" ? "activity" : currentView));
    if (currentView === "friends") renderList();
    else if (currentView === "stats" && statsData) renderStats(statsData);
    else if (currentView === "admin" && lastAdmin) {
      renderAdmin(lastAdmin);
      if (lastRadar) renderRadar(lastRadar);
    }
  }
  if (currentView === "tools" && lastGames) renderGames(lastGames);
  if (currentView === "stats" && lastUpdates) renderUpdates(lastUpdates);
  clearError();
}

langToggle.addEventListener("click", () => setLanguage(lang === "ru" ? "en" : "ru"));

/* ---------- permanent crystal snow, no clicks ---------- */

const snowCanvas = el("snow");
const FLAKE_COUNT = 30;
let snowFlakes = [];
let snowFrame = null;

function snowSize() {
  const ratio = window.devicePixelRatio || 1;
  snowCanvas.width = Math.floor(window.innerWidth * ratio);
  snowCanvas.height = Math.floor(window.innerHeight * ratio);
  const ctx = snowCanvas.getContext("2d");
  if (ctx) ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
}

function makeFlake(first) {
  const r = 2 + Math.random() * 4;
  return {
    x: Math.random() * window.innerWidth,
    y: first ? Math.random() * window.innerHeight : -8 - Math.random() * 40,
    r: r,
    speed: 10 + Math.random() * 26,
    drift: (Math.random() - 0.5) * 12,
    angle: Math.random() * Math.PI,
    spin: (Math.random() - 0.5) * 0.7,
    alpha: 0.35 + Math.random() * 0.45,
  };
}

// Six-ray crystal: three crossing lines with small side branches.
function drawFlake(ctx, flake) {
  const r = flake.r;
  ctx.save();
  ctx.translate(flake.x, flake.y);
  ctx.rotate(flake.angle);
  ctx.strokeStyle = "rgba(232, 242, 255, " + flake.alpha + ")";
  ctx.lineWidth = Math.max(0.7, r * 0.16);
  ctx.lineCap = "round";
  for (let ray = 0; ray < 6; ray += 1) {
    const a = (Math.PI / 3) * ray;
    const dx = Math.cos(a);
    const dy = Math.sin(a);
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.lineTo(dx * r, dy * r);
    ctx.stroke();
    const bx = dx * r * 0.55;
    const by = dy * r * 0.55;
    const branch = r * 0.38;
    for (const side of [-1, 1]) {
      const ba = a + side * 0.7;
      ctx.beginPath();
      ctx.moveTo(bx, by);
      ctx.lineTo(bx + Math.cos(ba) * branch, by + Math.sin(ba) * branch);
      ctx.stroke();
    }
  }
  ctx.restore();
}

function snowStart() {
  snowSize();
  snowFlakes = [];
  for (let i = 0; i < FLAKE_COUNT; i += 1) snowFlakes.push(makeFlake(true));
  let last = performance.now();
  const step = (now) => {
    const ctx = snowCanvas.getContext("2d");
    if (!ctx) return;
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
    snowFlakes.forEach((flake) => {
      flake.y += flake.speed * dt;
      flake.x += flake.drift * dt;
      flake.angle += flake.spin * dt;
      if (flake.y > window.innerHeight + 10) {
        snowFlakes[snowFlakes.indexOf(flake)] = makeFlake(false);
        return;
      }
      if (flake.x < -10) flake.x = window.innerWidth + 10;
      if (flake.x > window.innerWidth + 10) flake.x = -10;
      drawFlake(ctx, flake);
    });
    snowFrame = requestAnimationFrame(step);
  };
  snowFrame = requestAnimationFrame(step);
}

snowCanvas.classList.remove("hidden");
snowStart();
window.addEventListener("resize", () => {
  if (snowFrame) snowSize();
});

/* ---------- start ---------- */

syncSession();
applyStaticLanguage();
if (tg && tg.onEvent) {
  // initData can arrive after the first paint.
  tg.onEvent("themeChanged", syncSession);
}

loadMe().then(() => {
  loadFriends().then(() => {
    if (startId) openDetail(startId);
  });
});
