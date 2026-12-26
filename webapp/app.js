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
let userId = params.get("user_id") || (tg && tg.initDataUnsafe && tg.initDataUnsafe.user
  ? String(tg.initDataUnsafe.user.id)
  : "");
let currentId = null;
let allFriends = [];
let filterMode = "all";
let searchText = "";

const el = (id) => document.getElementById(id);
const friendsView = el("friends");
const detailView = el("detail");
const friendList = el("friends-list");
const backBtn = el("back");
const subtitle = el("subtitle");

const fmt = (value) =>
  value === null || value === undefined
    ? "—"
    : Number(value).toLocaleString("ru-RU");

function showError(text) {
  el("error-text").textContent = text;
  el("error").classList.remove("hidden");
}

function clearError() {
  el("error").classList.add("hidden");
}

// Read JSON and give a clear message when the server is down
// or sends HTML instead of JSON.
async function fetchJson(url) {
  let res;
  try {
    res = await fetch(url, { headers: { Accept: "application/json" } });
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
  if (detailView.classList.contains("hidden")) loadFriends();
  else if (currentId) loadFriend(currentId);
});

function openDetail(id) {
  history.replaceState(null, "", "?user_id=" + encodeURIComponent(userId) + "&roblox_id=" + id);
  loadFriend(id);
}

function closeDetail() {
  history.replaceState(null, "", "?user_id=" + encodeURIComponent(userId));
  detailView.classList.add("hidden");
  friendsView.classList.remove("hidden");
  backBtn.classList.add("hidden");
  subtitle.textContent = "Друзья и их статусы";
}

backBtn.addEventListener("click", closeDetail);
el("reload").addEventListener("click", () => {
  if (detailView.classList.contains("hidden")) loadFriends();
});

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
      '<img class="avatar" alt="" src="' + (friend.avatar || "") + '" />' +
      '<div class="card-info">' +
        '<div class="card-name"></div>' +
        '<div class="card-game"></div>' +
      "</div>" +
      '<span class="badge"><span class="dot ' + dotClass(friend.status) + '"></span></span>';

    card.querySelector(".card-name").textContent = friend.display_name || friend.username;
    const gameText = gameLine(friend);
    const gameNode = card.querySelector(".card-game");
    if (gameText) gameNode.textContent = gameText;
    else gameNode.remove();
    card.querySelector(".badge").appendChild(
      document.createTextNode(friend.status_label)
    );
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
    const data = await fetchJson("/api/friends?user_id=" + encodeURIComponent(userId));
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
  actions.push(
    '<a class="btn primary" href="' + escapeHtml(friend.profile_url) + '" target="_blank" rel="noopener">Открыть профиль в Roblox</a>'
  );
  if (friend.game_url) {
    actions.push(
      '<a class="btn ghost" href="' + escapeHtml(friend.game_url) + '" target="_blank" rel="noopener">Перейти в игру</a>'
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
      '<div class="row"><span>В игре за 24 ч</span><b>' + escapeHtml(friend.play_text_24h || "0 мин") + "</b></div>" +
      gameBlock +
      (description
        ? '<div class="desc">' + escapeHtml(description) + "</div>"
        : "") +
    "</section>" +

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
  detailView.classList.remove("hidden");
  backBtn.classList.remove("hidden");
  subtitle.textContent = "Карточка игрока";
  el("detail-body").innerHTML = '<p class="muted small">Загрузка профиля...</p>';

  try {
    currentId = id;
    const data = await fetchJson("/api/friend/" + encodeURIComponent(id));
    renderFriend(data);
  } catch (err) {
    el("detail-body").innerHTML = "";
    showError("Не удалось загрузить профиль: " + err.message);
  }
}

loadFriends().then(() => {
  if (startId) openDetail(startId);
});
