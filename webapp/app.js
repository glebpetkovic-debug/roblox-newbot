/* Roblox Friends Tracker - Mini App */

const tg = window.Telegram && window.Telegram.WebApp;

if (tg) {
  tg.ready();
  tg.expand();
  if (tg.setHeaderColor) tg.setHeaderColor("#08080d");
  if (tg.setBackgroundColor) tg.setBackgroundColor("#08080d");
}

const params = new URLSearchParams(location.search);
const startId = params.get("roblox_id");
const initData = (tg && tg.initData) || params.get("initData") || "";
let userId = params.get("user_id") || (tg && tg.initDataUnsafe && tg.initDataUnsafe.user
  ? String(tg.initDataUnsafe.user.id)
  : "");
let currentId = null;
let allFriends = [];
let filterMode = "all";
let searchText = "";
let currentView = "friends";

const el = (id) => document.getElementById(id);
const friendsView = el("friends");
const detailView = el("detail");
const statsView = el("stats");
const radarView = el("radar");
const friendList = el("friends-list");
const backBtn = el("back");
const subtitle = el("subtitle");

// Numbers use commas: 1,234.
const fmt = (value) =>
  value === null || value === undefined
    ? "—"
    : Number(value).toLocaleString("en-US");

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
  const text = query.toString();
  return text ? path + "?" + text : path;
}

function apiHeaders() {
  const headers = { Accept: "application/json" };
  if (initData) headers["X-Telegram-Init-Data"] = initData;
  return headers;
}

// Read JSON and give a clear message when the server is down
// or sends HTML instead of JSON.
async function fetchJson(url, options) {
  const settings = options || {};
  let res;
  try {
    res = await fetch(url, {
      method: settings.method || "GET",
      headers: Object.assign(apiHeaders(), settings.body ? { "Content-Type": "application/json" } : {}),
      body: settings.body ? JSON.stringify(settings.body) : undefined,
    });
  } catch (err) {
    throw new Error("сервер Mini App недоступен. Проверьте, что бот запущен.");
  }

  const text = await res.text();
  let data;
  try {
    data = JSON.parse(text);
  } catch (err) {
    throw new Error("сервер вернул неверный ответ (код " + res.status + ").");
  }

  if (!res.ok) throw new Error(data.error || "ошибка сервера " + res.status);
  return data;
}

el("retry").addEventListener("click", () => {
  if (!detailView.classList.contains("hidden") && currentId) loadFriend(currentId);
  else if (currentView === "stats") loadStats();
  else if (currentView === "radar") loadRadar();
  else loadFriends();
});

function setActiveTab(name) {
  document.querySelectorAll(".tab").forEach((node) => {
    node.classList.toggle("active", node.dataset.view === name);
  });
}

function openDetail(id) {
  history.replaceState(null, "", "?user_id=" + encodeURIComponent(userId) + "&roblox_id=" + id);
  loadFriend(id);
}

function closeDetail() {
  history.replaceState(null, "", "?user_id=" + encodeURIComponent(userId));
  detailView.classList.add("hidden");
  friendsView.classList.remove("hidden");
  statsView.classList.add("hidden");
  radarView.classList.add("hidden");
  currentView = "friends";
  backBtn.classList.add("hidden");
  setActiveTab("friends");
  subtitle.textContent = "Друзья и их статусы";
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
  currentView = view;
  backBtn.classList.add("hidden");
  detailView.classList.add("hidden");
  friendsView.classList.toggle("hidden", view !== "friends");
  statsView.classList.toggle("hidden", view !== "stats");
  radarView.classList.toggle("hidden", view !== "radar");
  setActiveTab(view);
  if (view === "stats") {
    subtitle.textContent = "Activity overview";
    loadStats();
  } else if (view === "radar") {
    subtitle.textContent = "Friends on the same server";
    loadRadar();
  } else {
    subtitle.textContent = "Друзья и их статусы";
  }
}

el("reload").addEventListener("click", () => {
  if (detailView.classList.contains("hidden")) loadFriends();
});

el("stats-reload").addEventListener("click", () => loadStats());

el("search").addEventListener("input", (event) => {
  searchText = event.target.value.trim().toLowerCase();
  renderList();
});

el("filters").addEventListener("click", (event) => {
  const button = event.target.closest(".filter");
  if (!button) return;
  filterMode = button.dataset.filter || "all";
  document.querySelectorAll(".filter").forEach((node) => {
    node.classList.toggle("active", node === button);
  });
  renderList();
});

function dotClass(status) {
  if (status === "online" || status === "in_game" || status === "studio") return status;
  return "";
}

// The badge already shows the status. This line adds the game name only.
function gameLine(friend) {
  if (friend.status === "in_game" && friend.game) {
    const players = friend.playing != null ? " · " + fmt(friend.playing) + " игроков" : "";
    return friend.game + players;
  }
  return "";
}

function escapeHtml(text) {
  return String(text == null ? "" : text).replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[ch]));
}

function visibleFriends() {
  return allFriends.filter((friend) => {
    if (filterMode === "online" && friend.status !== "online") return false;
    if (filterMode === "in_game" && friend.status !== "in_game") return false;
    if (!searchText) return true;
    const hay = ((friend.username || "") + " " + (friend.display_name || "") + " " + friend.roblox_id).toLowerCase();
    return hay.includes(searchText);
  });
}

function renderList() {
  const list = visibleFriends();
  friendList.innerHTML = "";
  const total = allFriends.length;
  el("count").textContent = total
    ? "показано: " + list.length + " из " + total
    : "";
  el("friends-empty").classList.toggle("hidden", list.length > 0);
  el("friends-empty").textContent = total
    ? "Никого не найдено. Измените поиск или фильтр."
    : "Список пуст. Добавьте друга в боте.";

  list.forEach((friend) => {
    const card = document.createElement("article");
    card.className = "card";
    card.innerHTML =
      '<img class="avatar" alt="" src="' + escapeHtml(friend.avatar || "") + '" />' +
      '<div class="card-info">' +
        '<div class="card-name"></div>' +
        '<div class="card-game"></div>' +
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
      document.createTextNode(friend.status_label)
    );

    if (friend.status === "in_game" && friend.join_url) {
      const join = document.createElement("a");
      join.className = "join-chip";
      join.href = friend.join_url;
      join.textContent = "Join";
      join.addEventListener("click", (event) => event.stopPropagation());
      card.querySelector(".card-side").appendChild(join);
    }

    card.addEventListener("click", () => openDetail(friend.roblox_id));
    friendList.appendChild(card);
  });
}

async function loadFriends() {
  clearError();
  friendList.innerHTML = '<p class="muted small">Загрузка...</p>';
  if (!userId) {
    friendList.innerHTML = "";
    el("friends-empty").classList.remove("hidden");
    showError("Не указан user_id. Откройте Mini App из бота.");
    return;
  }

  try {
    const data = await fetchJson(apiUrl("/api/friends"));
    allFriends = data.friends || [];
    renderList();
  } catch (err) {
    friendList.innerHTML = "";
    showError("Не удалось загрузить список: " + err.message);
  }
}

function avatarBlock(friend) {
  const full = friend.avatar_full || "";
  const head = friend.avatar_headshot || friend.avatar_full || "";
  if (!full && !head) return "";
  const startHead = !full;
  return (
    '<div class="avatar-box">' +
      '<img id="hero-img" class="hero-img" alt="Аватар" src="' +
        escapeHtml(startHead ? head : full) + '" />' +
      (full && head
        ? '<div class="avatar-toggle">' +
            '<button type="button" class="chip toggle' + (startHead ? "" : " active") + '" data-kind="full">В полный рост</button>' +
            '<button type="button" class="chip toggle' + (startHead ? " active" : "") + '" data-kind="head">Портрет</button>' +
          "</div>"
        : "") +
    "</div>"
  );
}

function renderFriend(friend) {
  const badges = [
    '<span class="badge"><span class="dot ' + dotClass(friend.status) + '"></span>' +
      escapeHtml(friend.status_label) + "</span>",
  ];
  if (friend.server_full) {
    badges.push('<span class="badge full">Server may be full</span>');
  }

  let gameBlock = "";
  if (friend.status === "in_game" && friend.game) {
    const players = friend.playing != null ? " · " + fmt(friend.playing) + " игроков" : "";
    gameBlock =
      '<div class="row"><span>Сейчас играет</span><b>' +
      escapeHtml(friend.game) + escapeHtml(players) + "</b></div>";
  }

  const hint = friend.status_hint
    ? '<p class="hint">' + escapeHtml(friend.status_hint) + "</p>"
    : "";

  const actions = [];
  if (friend.status === "in_game" && friend.join_url) {
    actions.push(
      '<a class="btn primary" href="' + escapeHtml(friend.join_url) + '">🎮 Войти в игру друга</a>'
    );
  } else {
    actions.push(
      '<a class="btn primary" href="' + escapeHtml(friend.profile_url) + '" target="_blank" rel="noopener">Открыть профиль в Roblox</a>'
    );
  }
  if (friend.status === "in_game" && friend.game_url) {
    actions.push(
      '<a class="btn ghost" href="' + escapeHtml(friend.game_url) + '" target="_blank" rel="noopener">Страница игры</a>'
    );
  }
  if (friend.status === "in_game" && friend.share_text) {
    actions.push(
      '<button class="btn ghost share-server" type="button">Invite to party / Share server</button>'
    );
  }

  const wearing = (friend.wearing || []).map((item) =>
    '<li><span class="item-dot">👕</span><span>' + escapeHtml(item.name || ("предмет " + item.id)) + "</span></li>"
  ).join("");

  const badgeHtml = (friend.badges || []).map((badge) =>
    '<div class="badge-card">' +
      (badge.icon ? '<img class="badge-icon" alt="" src="' + escapeHtml(badge.icon) + '" />' : "") +
      '<div><div class="badge-name">' + escapeHtml(badge.name || "") + "</div>" +
      (badge.awarded ? '<div class="muted small">' + escapeHtml(badge.awarded) + "</div>" : "") +
      "</div></div>"
  ).join("");

  const sessions = (friend.sessions || []).map((item) =>
    '<li><time>' + escapeHtml(item.start) + "–" + escapeHtml(item.end) + "</time>" +
    '<span class="what">' + escapeHtml(item.game || "Game") + " · " +
    escapeHtml(item.duration) + (item.ongoing ? " · now" : "") + "</span></li>"
  ).join("");

  const history = (friend.history || []).map((event) => {
    const what = event.status === "in_game" && event.game
      ? "зашёл в игру " + escapeHtml(event.game)
      : escapeHtml((event.status_label || "").toLowerCase());
    return (
      '<li><time>' + escapeHtml(event.at) + "</time>" +
      '<span class="what"><span class="dot ' + dotClass(event.status) + '"></span> ' +
      what + "</span></li>"
    );
  }).join("");

  const description = (friend.description || "").trim();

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
      '<div class="stat"><b>' + fmt(friend.friends) + "</b><span>друзей</span></div>" +
      '<div class="stat"><b>' + fmt(friend.followers) + "</b><span>подписчиков</span></div>" +
      '<div class="stat"><b>' + fmt(friend.followings) + "</b><span>подписок</span></div>" +
    "</div>" +

    '<div class="actions">' + actions.join("") + "</div>" +

    '<section class="panel">' +
      "<h3>Профиль</h3>" +
      '<div class="row"><span>Аккаунт создан</span><b>' + escapeHtml(friend.created || "—") + "</b></div>" +
      '<div class="row"><span>Бан</span><b>' + (friend.is_banned ? "да" : "нет") + "</b></div>" +
      '<div class="row"><span>В игре за 24 ч</span><b>' +
        escapeHtml(friend.play_text_24h_en || friend.play_text_24h || "0m") + "</b></div>" +
      gameBlock +
      (description
        ? '<div class="desc">' + escapeHtml(description) + "</div>"
        : "") +
    "</section>" +

    (sessions
      ? '<section class="panel">' +
          "<h3>Game sessions today</h3>" +
          '<ul class="timeline">' + sessions + "</ul>" +
        "</section>"
      : "") +

    '<section class="panel">' +
      "<h3>Сейчас на аватаре</h3>" +
      (wearing
        ? '<ul class="items">' + wearing + "</ul>"
        : '<p class="muted small">Список вещей недоступен.</p>') +
    "</section>" +

    '<section class="panel">' +
      "<h3>Последние значки</h3>" +
      (badgeHtml
        ? '<div class="badge-list">' + badgeHtml + "</div>"
        : '<p class="muted small">' +
            escapeHtml(friend.badges_hint || "Значков пока нет.") +
          "</p>") +
    "</section>" +

    '<section class="panel">' +
      "<h3>История за 24 часа</h3>" +
      (history
        ? '<ul class="timeline">' + history + "</ul>"
        : '<p class="muted small">Событий пока нет.</p>') +
    "</section>";

  const shareButton = el("detail-body").querySelector(".share-server");
  if (shareButton) {
    shareButton.addEventListener("click", () => shareOrCopy(friend.share_text));
  }

  // Avatar view switcher: full body or headshot.
  const img = el("hero-img");
  if (img) {
    const sources = {
      full: friend.avatar_full || friend.avatar_headshot || "",
      head: friend.avatar_headshot || friend.avatar_full || "",
    };
    el("detail-body").querySelectorAll(".toggle").forEach((button) => {
      button.addEventListener("click", () => {
        const kind = button.dataset.kind;
        img.src = sources[kind] || "";
        el("detail-body").querySelectorAll(".toggle").forEach((node) => {
          node.classList.toggle("active", node === button);
        });
      });
    });
  }
}

async function loadFriend(id) {
  clearError();
  friendsView.classList.add("hidden");
  statsView.classList.add("hidden");
  radarView.classList.add("hidden");
  detailView.classList.remove("hidden");
  backBtn.classList.remove("hidden");
  subtitle.textContent = "Карточка игрока";
  el("detail-body").innerHTML = '<p class="muted small">Загрузка профиля...</p>';

  try {
    currentId = id;
    const data = await fetchJson(apiUrl("/api/friend/" + encodeURIComponent(id)));
    renderFriend(data);
  } catch (err) {
    el("detail-body").innerHTML = "";
    showError("Не удалось загрузить профиль: " + err.message);
  }
}

function shareOrCopy(text) {
  const done = (ok) => {
    const note = ok ? "Copied. Paste it in a chat." : "Copy failed.";
    if (tg && tg.showAlert) tg.showAlert(note);
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(() => done(true), () => done(false));
    return;
  }
  if (tg && tg.showAlert) tg.showAlert("Copy is not available here.");
}

function radarServer(item) {
  const friends = (item.friends || [])
    .map((friend) => escapeHtml(friend.username))
    .join(", ");
  const players = item.playing != null
    ? '<div class="muted small">' + fmt(item.playing) +
        (item.max_players ? " / " + fmt(item.max_players) : "") + " players</div>"
    : "";
  const full = item.full
    ? '<span class="badge full">Server may be full</span>'
    : "";
  const join = item.web_join_url
    ? '<a class="btn primary" href="' + escapeHtml(item.web_join_url) +
        '" target="_blank" rel="noopener">Join Game</a>'
    : "";
  const share = item.share_text
    ? '<button class="btn ghost share" type="button">Share server</button>'
    : "";
  return (
    '<div class="radar-card" data-share="' + escapeHtml(item.share_text || "") + '">' +
      "<h3>" + escapeHtml(item.game || "Game") + "</h3>" +
      '<div class="muted small">' + friends + "</div>" +
      players + full +
      '<div class="actions">' + join + share + "</div>" +
    "</div>"
  );
}

function renderRadar(data) {
  const servers = (data.servers || []).map(radarServer).join("");
  const games = (data.games || []).map((item) =>
    '<div class="row"><span>' + escapeHtml(item.game || "Game") +
      "</span><b>" + fmt(item.count) + " friends</b></div>"
  ).join("");

  el("radar-body").innerHTML =
    '<section class="panel">' +
      "<h3>Same server</h3>" +
      (servers || '<p class="muted small">No friends share a server right now.</p>') +
    "</section>" +
    '<section class="panel">' +
      "<h3>Same game</h3>" +
      (games || '<p class="muted small">No two friends are in the same game now.</p>') +
    "</section>";

  el("radar-body").querySelectorAll(".share").forEach((button) => {
    button.addEventListener("click", () => {
      const card = button.closest("[data-share]");
      if (card) shareOrCopy(card.dataset.share || "");
    });
  });
}

async function loadRadar() {
  clearError();
  el("radar-body").innerHTML = '<p class="muted small">Looking for shared servers...</p>';
  if (!userId) {
    el("radar-body").innerHTML = "";
    showError("Не указан user_id. Откройте Mini App из бота.");
    return;
  }
  try {
    renderRadar(await fetchJson(apiUrl("/api/radar")));
  } catch (err) {
    el("radar-body").innerHTML = "";
    showError("Could not load the radar: " + err.message);
  }
}

function heatmapBlock(heat) {
  const head = "<h3>Active hours (14 days)</h3>";
  if (!heat || !heat.total) {
    return '<section class="panel">' + head +
      '<p class="muted small">No activity in the last 14 days.</p></section>';
  }
  const hours = heat.hours || [];
  const max = Math.max.apply(null, hours.concat([1]));
  const cells = hours.map((count, hour) => {
    const label = String(hour).padStart(2, "0") + ":00";
    return '<div class="heat-cell" title="' + label + " — " + fmt(count) +
      ' events"><span style="height:' + Math.round((count / max) * 100) + '%"></span></div>';
  }).join("");
  const peak = heat.peak_hour != null
    ? String(heat.peak_hour).padStart(2, "0") + ":00"
    : "—";
  return (
    '<section class="panel">' + head +
      '<div class="heatmap">' + cells + "</div>" +
      '<div class="heat-labels"><span>00:00</span><span>06:00</span><span>12:00</span>' +
        "<span>18:00</span><span>23:00</span></div>" +
      '<p class="muted small">Peak hour: ' + peak + "</p>" +
    "</section>"
  );
}

function streaksBlock(streaks) {
  const rows = (streaks || []).map((row) =>
    '<div class="row"><span>' +
      (row.avatar
        ? '<img class="mini-avatar" alt="" src="' + escapeHtml(row.avatar) + '" />'
        : "") +
      escapeHtml(row.username || "") +
    "</span><b>" + escapeHtml(row.days_text) + "</b></div>"
  ).join("");
  return (
    '<section class="panel"><h3>Play streaks</h3>' +
      (rows || '<p class="muted small">No streaks yet.</p>') +
    "</section>"
  );
}

function renderStats(data) {
  const top = (data.top_games || []).map((row) => {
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
        '<div class="muted small">' + fmt(row.sessions) + " sessions</div>" +
      "</div>"
    );
  }).join("");

  const timeline = (data.timeline || []).map((item) =>
    '<li><time>' + escapeHtml(item.start) + "</time>" +
    '<span class="what"><b>' + escapeHtml(item.username || "Friend") + "</b> · " +
    escapeHtml(item.game || "Game") + " · " + escapeHtml(item.duration) +
    (item.ongoing ? " · now" : "") + "</span></li>"
  ).join("");

  const active = (data.active_friends || []).map((row) =>
    '<div class="row"><span>' +
      (row.avatar ? '<img class="mini-avatar" alt="" src="' + escapeHtml(row.avatar) + '" />' : "") +
      escapeHtml(row.username || "") + "</span><b>" + escapeHtml(row.duration) + "</b></div>"
  ).join("");

  el("stats-body").innerHTML =
    '<div class="stats">' +
      '<div class="stat"><b>' + escapeHtml(data.total_text || "0m") + "</b><span>play time</span></div>" +
      '<div class="stat"><b>' + fmt(data.friends_active) + "</b><span>active friends</span></div>" +
      '<div class="stat"><b>' + fmt(data.sessions_count) + "</b><span>sessions</span></div>" +
    "</div>" +

    '<section class="panel">' +
      "<h3>Top games</h3>" +
      (top || '<p class="muted small">No games tracked yet today.</p>') +
    "</section>" +

    '<section class="panel">' +
      "<h3>Most active friends</h3>" +
      (active || '<p class="muted small">Nobody played today yet.</p>') +
    "</section>" +

    '<section class="panel">' +
      "<h3>Timeline</h3>" +
      (timeline
        ? '<ul class="timeline">' + timeline + "</ul>"
        : '<p class="muted small">No sessions in the last 24 hours.</p>') +
    "</section>" +

    heatmapBlock(data.heatmap) +
    streaksBlock(data.streaks);
}

async function loadStats() {
  clearError();
  el("stats-body").innerHTML = '<p class="muted small">Loading activity...</p>';
  if (!userId) {
    el("stats-body").innerHTML = "";
    showError("Не указан user_id. Откройте Mini App из бота.");
    return;
  }
  try {
    const data = await fetchJson(apiUrl("/api/stats"));
    renderStats(data);
  } catch (err) {
    el("stats-body").innerHTML = "";
    showError("Не удалось загрузить статистику: " + err.message);
  }
}

loadFriends().then(() => {
  if (startId) openDetail(startId);
});
