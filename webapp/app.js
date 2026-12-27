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
let statsFilter = "all";
let statsData = null;

const el = (id) => document.getElementById(id);
const friendsView = el("friends");
const detailView = el("detail");
const statsView = el("stats");
const radarView = el("radar");
const toolsView = el("tools");
const adminView = el("admin");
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
    throw new Error("the Mini App server is not reachable. Check that the bot runs.");
  }

  const text = await res.text();
  let data;
  try {
    data = JSON.parse(text);
  } catch (err) {
    throw new Error("the server sent a bad answer (code " + res.status + ").");
  }

  if (!res.ok) throw new Error(data.error || "server error " + res.status);
  return data;
}

el("retry").addEventListener("click", () => {
  if (!detailView.classList.contains("hidden") && currentId) loadFriend(currentId);
  else if (currentView === "stats") loadStats();
  else if (currentView === "radar") loadRadar();
  else if (currentView === "tools") loadPlaceWatch();
  else if (currentView === "admin") loadAdmin();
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
  toolsView.classList.add("hidden");
  adminView.classList.add("hidden");
  currentView = "friends";
  backBtn.classList.add("hidden");
  setActiveTab("friends");
  subtitle.textContent = "Friends and their statuses";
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
  toolsView.classList.toggle("hidden", view !== "tools");
  adminView.classList.toggle("hidden", view !== "admin");
  setActiveTab(view);
  if (view === "stats") {
    subtitle.textContent = "Activity overview";
    loadStats();
  } else if (view === "radar") {
    subtitle.textContent = "Friends on the same server";
    loadRadar();
  } else if (view === "tools") {
    subtitle.textContent = "Tools for servers and invites";
    loadPlaceWatch();
  } else if (view === "admin") {
    subtitle.textContent = "Owner panel";
    loadAdmin();
  } else {
    subtitle.textContent = "Friends and their statuses";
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
function gameLine(friend) {
  if (friend.status !== "in_game" || !friend.game) return "";
  const parts = [friend.game];
  if (friend.playing != null) parts.push(fmt(friend.playing) + " players");
  if (friend.session_duration) parts.push(friend.session_duration + " (est.)");
  return parts.join(" · ");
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
    if (filterMode === "squad" && !(friend.squad_size >= 2)) return false;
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
    ? "Showing " + fmt(list.length) + " of " + fmt(total)
    : "";
  el("friends-empty").classList.toggle("hidden", list.length > 0);
  el("friends-empty").textContent = total
    ? "Nothing found. Change the search or the filter."
    : "No friends yet. Add a friend in the bot.";

  list.forEach((friend) => {
    const card = document.createElement("article");
    card.className = "card";
    card.innerHTML =
      '<img class="avatar" alt="" src="' + escapeHtml(friend.avatar || "") + '" />' +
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
      document.createTextNode(friend.status_label)
    );

    const tags = card.querySelector(".card-tags");
    if (friend.squad_label) {
      const squad = document.createElement("span");
      squad.className = "badge squad";
      squad.textContent = friend.squad_label;
      tags.appendChild(squad);
    }
    if (friend.long_session) {
      const long = document.createElement("span");
      long.className = "badge long";
      long.textContent = "Long session";
      long.title = "Estimated from status checks";
      tags.appendChild(long);
    }
    if (!tags.children.length) tags.remove();

    if (friend.status === "in_game" && friend.join_url) {
      const join = document.createElement("a");
      join.className = "join-chip";
      join.href = friend.join_url;
      join.textContent = "Join";
      join.addEventListener("click", (event) => event.stopPropagation());
      card.querySelector(".card-side").appendChild(join);
    }
    if (friend.slot_hint) {
      const slot = document.createElement("span");
      slot.className = "slot-hint" + (friend.slot_hint === "Full" ? " full" : "");
      slot.textContent = friend.slot_hint;
      card.querySelector(".card-side").appendChild(slot);
    }

    card.addEventListener("click", () => openDetail(friend.roblox_id));
    friendList.appendChild(card);
  });
}

async function loadFriends() {
  clearError();
  friendList.innerHTML = '<p class="muted small">Loading...</p>';
  if (!userId) {
    friendList.innerHTML = "";
    el("friends-empty").classList.remove("hidden");
    showError("No user_id. Open the Mini App from the bot.");
    return;
  }

  try {
    const data = await fetchJson(apiUrl("/api/friends"));
    allFriends = data.friends || [];
    renderList();
  } catch (err) {
    friendList.innerHTML = "";
    showError("Could not load the list: " + err.message);
  }
}

function avatarBlock(friend) {
  const full = friend.avatar_full || "";
  const head = friend.avatar_headshot || friend.avatar_full || "";
  if (!full && !head) return "";
  const startHead = !full;
  return (
    '<div class="avatar-box">' +
      '<img id="hero-img" class="hero-img" alt="Avatar" src="' +
        escapeHtml(startHead ? head : full) + '" />' +
      (full && head
        ? '<div class="avatar-toggle">' +
            '<button type="button" class="chip toggle' + (startHead ? "" : " active") + '" data-kind="full">Full body</button>' +
            '<button type="button" class="chip toggle' + (startHead ? " active" : "") + '" data-kind="head">Headshot</button>' +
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
  if (friend.slot_hint && !friend.server_full) {
    badges.push('<span class="badge">' + escapeHtml(friend.slot_hint) + "</span>");
  }
  if (friend.long_session) {
    badges.push('<span class="badge long">Long session</span>');
  }
  if (friend.squad_label) {
    badges.push('<span class="badge squad">' + escapeHtml(friend.squad_label) + "</span>");
  }

  let gameBlock = "";
  if (friend.status === "in_game" && friend.game) {
    const players = friend.playing != null
      ? " · " + fmt(friend.playing) +
        (friend.max_players ? " / " + fmt(friend.max_players) : "") + " players"
      : "";
    gameBlock =
      '<div class="row"><span>Playing now</span><b>' +
      escapeHtml(friend.game) + escapeHtml(players) + "</b></div>";
    if (friend.session_duration) {
      gameBlock +=
        '<div class="row"><span>Session time</span><b>' +
        escapeHtml(friend.session_duration) + " (estimate)</b></div>";
    }
  }

  const hint = friend.status_hint
    ? '<p class="hint">' + escapeHtml(friend.status_hint) + "</p>"
    : "";

  const actions = [];
  if (friend.status === "in_game" && friend.join_url) {
    actions.push(
      '<a class="btn primary" href="' + escapeHtml(friend.join_url) + '">🎮 Join friend\'s game</a>'
    );
    if (friend.slot_hint) {
      actions.push(
        '<p class="slot-note">Server slots: ' + escapeHtml(friend.slot_hint) + " (estimate)</p>"
      );
    }
  } else {
    actions.push(
      '<a class="btn primary" href="' + escapeHtml(friend.profile_url) + '" target="_blank" rel="noopener">Open Roblox profile</a>'
    );
  }
  if (friend.status === "in_game" && friend.game_url) {
    actions.push(
      '<a class="btn ghost" href="' + escapeHtml(friend.game_url) + '" target="_blank" rel="noopener">Game page</a>'
    );
  }
  if (friend.status === "in_game" && friend.share_text) {
    actions.push(
      '<button class="btn ghost share-server" type="button">Invite to party / Share server</button>'
    );
  }

  const wearing = (friend.wearing || []).map((item) =>
    '<li><span class="item-dot">👕</span><span>' + escapeHtml(item.name || ("item " + item.id)) +
      (item.price != null ? ' <b class="price">' + fmt(item.price) + " R$</b>" : "") +
    "</span></li>"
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
      ? "joined " + escapeHtml(event.game)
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
      '<div class="stat"><b>' + fmt(friend.friends) + "</b><span>friends</span></div>" +
      '<div class="stat"><b>' + fmt(friend.followers) + "</b><span>followers</span></div>" +
      '<div class="stat"><b>' + fmt(friend.followings) + "</b><span>following</span></div>" +
    "</div>" +

    '<div class="actions">' + actions.join("") + "</div>" +

    '<section class="panel passport">' +
      '<div class="passport-head">' +
        '<span class="passport-mark">ROBLOX</span>' +
        '<span class="muted small">Passport Card</span>' +
      "</div>" +
      '<div class="row"><span>Username</span><b>@' + escapeHtml(friend.username) + "</b></div>" +
      '<div class="row"><span>User ID</span><b>' + fmt(friend.roblox_id) + "</b></div>" +
      '<div class="row"><span>Account created</span><b>' + escapeHtml(friend.created || "—") + "</b></div>" +
      '<div class="row"><span>Friends</span><b>' + fmt(friend.friends) + "</b></div>" +
      '<div class="row"><span>Followers</span><b>' + fmt(friend.followers) + "</b></div>" +
    "</section>" +

    '<section class="panel">' +
      "<h3>Avatar Inspector</h3>" +
      (wearing
        ? '<div class="inspector" id="inspector"></div>' +
          '<p class="muted small">Skin cost: ' + fmt(friend.skin_cost) + " R$ · " +
            fmt(friend.skin_items) + " items</p>"
        : '<p class="muted small">The item list is not available.</p>') +
    "</section>" +

    (friend.also_on_server && friend.also_on_server.length
      ? '<section class="panel">' +
          "<h3>Also on this server</h3>" +
          '<ul class="items">' +
            friend.also_on_server.map((row) =>
              '<li><span class="item-dot">👥</span><span>' +
              escapeHtml(row.username) + " · ID " + fmt(row.roblox_id) + "</span></li>"
            ).join("") +
          "</ul>" +
        "</section>"
      : "") +

    '<section class="panel">' +
      "<h3>Profile</h3>" +
      '<div class="row"><span>Account created</span><b>' + escapeHtml(friend.created || "—") + "</b></div>" +
      '<div class="row"><span>Ban</span><b>' + (friend.is_banned ? "yes" : "no") + "</b></div>" +
      '<div class="row"><span>In game (24 h)</span><b>' +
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
      "<h3>On the avatar now</h3>" +
      (wearing
        ? '<ul class="items">' + wearing + "</ul>"
        : '<p class="muted small">The item list is not available.</p>') +
    "</section>" +

    '<section class="panel">' +
      "<h3>Recent badges</h3>" +
      (badgeHtml
        ? '<div class="badge-list">' + badgeHtml + "</div>"
        : '<p class="muted small">' +
            escapeHtml(friend.badges_hint || "No badges yet.") +
          "</p>") +
    "</section>" +

    '<section class="panel">' +
      "<h3>History (24 hours)</h3>" +
      (history
        ? '<ul class="timeline">' + history + "</ul>"
        : '<p class="muted small">No events yet.</p>') +
    "</section>";

  const shareButton = el("detail-body").querySelector(".share-server");
  if (shareButton) {
    shareButton.addEventListener("click", () => shareOrCopy(friend.share_text));
  }

  if (el("inspector") && (friend.wearing || []).length) {
    paintInspector(friend, 0);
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
  toolsView.classList.add("hidden");
  adminView.classList.add("hidden");
  detailView.classList.remove("hidden");
  backBtn.classList.remove("hidden");
  subtitle.textContent = "Player card";
  el("detail-body").innerHTML = '<p class="muted small">Loading profile...</p>';

  try {
    currentId = id;
    const data = await fetchJson(apiUrl("/api/friend/" + encodeURIComponent(id)));
    renderFriend(data);
  } catch (err) {
    el("detail-body").innerHTML = "";
    showError("Could not load the profile: " + err.message);
  }
}

function paintInspector(friend, index) {
  const items = friend.wearing || [];
  const box = el("inspector");
  if (!box || !items.length) return;
  const at = ((index % items.length) + items.length) % items.length;
  const item = items[at];
  box.innerHTML =
    '<button class="chip inspector-arrow" type="button" data-step="-1" aria-label="Previous item">‹</button>' +
    '<div class="inspector-body">' +
      "<b>" + escapeHtml(item.name || "item " + item.id) + "</b>" +
      '<div class="muted small">Asset ID ' + fmt(item.id) +
        " · " + (item.price != null ? fmt(item.price) + " R$" : "price unknown") + "</div>" +
      '<div class="muted small">' + fmt(at + 1) + " of " + fmt(items.length) + "</div>" +
    "</div>" +
    '<button class="chip inspector-arrow" type="button" data-step="1" aria-label="Next item">›</button>';
  box.querySelectorAll(".inspector-arrow").forEach((button) => {
    button.addEventListener("click", () => {
      paintInspector(friend, at + Number(button.dataset.step));
    });
  });
}

function shareOrCopy(text) {
  const done = (ok) => {
    const note = ok ? "Copied. Paste it in a chat." : "Copy failed.";
    if (tg && tg.showAlert) tg.showAlert(note);
  };
  if (!text) {
    if (tg && tg.showAlert) tg.showAlert("Nothing to share yet.");
    return;
  }
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(() => done(true), () => done(false));
    return;
  }
  if (tg && tg.showAlert) tg.showAlert("Copy is not available here.");
}

function slotBadge(item) {
  if (!item.slot_hint) return "";
  return '<span class="slot-hint' + (item.slot_hint === "Full" ? " full" : "") +
    '">' + escapeHtml(item.slot_hint) + "</span>";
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
      players + full + slotBadge(item) +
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
    showError("No user_id. Open the Mini App from the bot.");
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

function squadsBlock(squads) {
  const rows = (squads || []).map((item) => {
    const friends = (item.friends || [])
      .map((friend) => escapeHtml(friend.username))
      .join(", ");
    const join = item.web_join_url
      ? '<a class="btn primary" href="' + escapeHtml(item.web_join_url) +
          '" target="_blank" rel="noopener">Join Game</a>'
      : "";
    const share = item.share_text
      ? '<button class="btn ghost share" type="button">Share server</button>'
      : "";
    return (
      '<div class="radar-card" data-share="' + escapeHtml(item.share_text || "") + '">' +
        "<h3>" + escapeHtml(item.game || "Game") + " · SQUAD x" + fmt(item.count) + "</h3>" +
        '<div class="muted small">' + friends + "</div>" +
        (item.playing != null
          ? '<div class="muted small">' + fmt(item.playing) +
              (item.max_players ? " / " + fmt(item.max_players) : "") + " players</div>"
          : "") +
        slotBadge(item) +
        '<div class="actions">' + join + share + "</div>" +
      "</div>"
    );
  }).join("");
  return (
    '<section class="panel"><h3>Squads on one server</h3>' +
      (rows || '<p class="muted small">No squad right now. A squad is 2+ friends on one server.</p>') +
    "</section>"
  );
}

function switchesBlock(switches) {
  const rows = (switches || []).map((row) =>
    '<div class="switch-row">' +
      '<div class="row"><span>' +
        (row.avatar
          ? '<img class="mini-avatar" alt="" src="' + escapeHtml(row.avatar) + '" />'
          : "") +
        escapeHtml(row.username || "") +
      "</span><b>" + fmt(row.count) + " switches</b></div>" +
      '<div class="muted small">' + escapeHtml((row.games || []).join(" → ")) + "</div>" +
    "</div>"
  ).join("");
  return (
    '<section class="panel"><h3>Game switches (24 h)</h3>' +
      (rows || '<p class="muted small">No game switches in the last 24 hours.</p>') +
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

  const summary =
    '<div class="stats">' +
      '<div class="stat"><b>' + escapeHtml(data.total_text || "0m") + "</b><span>play time</span></div>" +
      '<div class="stat"><b>' + fmt(data.friends_active) + "</b><span>active friends</span></div>" +
      '<div class="stat"><b>' + fmt(data.sessions_count) + "</b><span>sessions</span></div>" +
    "</div>";

  let body = summary;
  if (statsFilter === "squads") {
    body += squadsBlock(data.squads);
  } else if (statsFilter === "switches") {
    body += switchesBlock(data.switches);
  } else {
    body +=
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
      streaksBlock(data.streaks) +
      squadsBlock(data.squads) +
      switchesBlock(data.switches);
  }

  el("stats-body").innerHTML = body;

  el("stats-body").querySelectorAll(".share").forEach((button) => {
    button.addEventListener("click", () => {
      const card = button.closest("[data-share]");
      if (card) shareOrCopy(card.dataset.share || "");
    });
  });
}

async function loadStats() {
  clearError();
  el("stats-body").innerHTML = '<p class="muted small">Loading activity...</p>';
  if (!userId) {
    el("stats-body").innerHTML = "";
    showError("No user_id. Open the Mini App from the bot.");
    return;
  }
  try {
    statsData = await fetchJson(apiUrl("/api/stats"));
    renderStats(statsData);
  } catch (err) {
    el("stats-body").innerHTML = "";
    showError("Could not load the activity: " + err.message);
  }
}

/* ---------- Tools: server finder, invite card, watchers ---------- */

let shareName = "";

function serverCard(item) {
  const players =
    fmt(item.playing) + (item.max_players ? " / " + fmt(item.max_players) : "") + " players";
  const ping = item.ping != null ? " · ping " + fmt(item.ping) + " ms" : "";
  const fps = item.fps != null ? " · " + fmt(item.fps) + " fps" : "";
  const join = item.web_join_url
    ? '<a class="btn primary" href="' + escapeHtml(item.web_join_url) +
        '" target="_blank" rel="noopener">Join Server</a>'
    : "";
  const share = item.web_join_url
    ? '<button class="btn ghost share" type="button" data-share="' +
        escapeHtml("🎮 " + (shareName || "Roblox") + " server\nJoin: " + item.web_join_url) +
        '">Share</button>'
    : "";
  return (
    '<div class="radar-card">' +
      '<div class="muted small">' + players + ping + fps + "</div>" +
      slotBadge(item) +
      (item.id ? '<div class="muted small server-id">Server: ' + escapeHtml(item.id) + "</div>" : "") +
      '<div class="actions">' + join + share + "</div>" +
    "</div>"
  );
}

async function loadServers() {
  const place = (el("finder-place").value || "").trim();
  const sort = el("finder-sort").value || "asc";
  if (!place) {
    el("finder-body").innerHTML = '<p class="muted small">Enter a place ID first.</p>';
    return;
  }
  el("finder-body").innerHTML = '<p class="muted small">Loading servers...</p>';
  try {
    const data = await fetchJson(
      apiUrl("/api/servers", { place_id: place, sort: sort })
    );
    shareName = data.name || "";
    const rows = (data.servers || []).map(serverCard).join("");
    el("finder-body").innerHTML =
      '<p class="muted small">' + escapeHtml(data.name || "Place " + place) +
      " · " + fmt((data.servers || []).length) + " servers</p>" +
      (rows || '<p class="muted small">No public servers. Try another place ID.</p>');
    el("finder-body").querySelectorAll(".share").forEach((button) => {
      button.addEventListener("click", () => shareOrCopy(button.dataset.share || ""));
    });
  } catch (err) {
    el("finder-body").innerHTML = "";
    showError("Could not load servers: " + err.message);
  }
}

async function makeInvite() {
  const text = (el("invite-place").value || "").trim();
  const instance = (el("invite-instance").value || "").trim();
  if (!text) {
    el("invite-body").innerHTML = '<p class="muted small">Enter a place ID or a Roblox link.</p>';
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
          '<button class="btn primary" type="button" id="invite-share">Share to Telegram</button>' +
          (data.web_join_url
            ? '<a class="btn ghost" href="' + escapeHtml(data.web_join_url) + '" target="_blank" rel="noopener">Join</a>'
            : "") +
        "</div>" +
      "</div>";
    const button = el("invite-share");
    if (button) {
      button.addEventListener("click", () => shareOrCopy(data.share_text || ""));
    }
  } catch (err) {
    el("invite-body").innerHTML = "";
    showError("Could not make the invite: " + err.message);
  }
}

function renderPlaceWatch(data) {
  const places = data.places || [];
  const rows = places.map((item) =>
    '<div class="row"><span>' + escapeHtml(item.name) + " · ID " + fmt(item.place_id) +
    '</span><button class="chip unwatch" type="button" data-place="' + item.place_id +
    '">Remove</button></div>'
  ).join("");
  el("watch-body").innerHTML =
    rows || '<p class="muted small">No watched places yet.</p>';
  el("watch-body").querySelectorAll(".unwatch").forEach((button) => {
    button.addEventListener("click", () => savePlaceWatch(button.dataset.place, true));
  });
}

async function loadPlaceWatch() {
  if (!userId && !initData) return;
  try {
    renderPlaceWatch(await fetchJson(apiUrl("/api/place-watch")));
  } catch (err) {
    el("watch-body").innerHTML = "";
    showError("Could not load the watched places: " + err.message);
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
    showError("Could not save the place: " + err.message);
  }
}

el("finder-go").addEventListener("click", loadServers);
el("invite-go").addEventListener("click", makeInvite);
el("watch-go").addEventListener("click", () => {
  const place = (el("watch-place").value || "").trim();
  if (!place) {
    showError("Enter a place ID first.");
    return;
  }
  savePlaceWatch(place, false);
});

async function loadFriendWatch() {
  el("friend-watch-body").innerHTML =
    '<p class="muted small">Loading friend counts...</p>';
  try {
    const data = await fetchJson(apiUrl("/api/friend-watch"));
    const rows = (data.friends || []).map((row) => {
      let mark = "";
      if (row.change > 0) mark = " (+" + fmt(row.change) + ")";
      else if (row.change < 0) mark = " (−" + fmt(Math.abs(row.change)) + ")";
      return (
        '<div class="row"><span>' + escapeHtml(row.username) +
        "</span><b>" + (row.friends != null ? fmt(row.friends) + mark : "—") + "</b></div>"
      );
    }).join("");
    el("friend-watch-body").innerHTML =
      rows || '<p class="muted small">No friends yet.</p>';
  } catch (err) {
    el("friend-watch-body").innerHTML = "";
    showError("Could not load friend counts: " + err.message);
  }
}

el("friend-watch-go").addEventListener("click", loadFriendWatch);

/* ---------- Admin: owner only ---------- */

function renderAdmin(data) {
  const stats = data.stats || {};
  const summary =
    '<div class="stats">' +
      '<div class="stat"><b>' + fmt(stats.users) + "</b><span>users</span></div>" +
      '<div class="stat"><b>' + fmt(stats.friends) + "</b><span>friends</span></div>" +
      '<div class="stat"><b>' + fmt(stats.tracked_targets) + "</b><span>tracked targets</span></div>" +
    "</div>";
  const cards = (data.users || []).map((user) => {
    const name = [user.first_name, user.last_name].filter(Boolean).join(" ");
    const label = (name || "No name") + (user.username ? " @" + user.username : "");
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
        '<div class="row"><span>Telegram ID</span><b>' + fmt(user.user_id) + "</b></div>" +
        '<div class="row"><span>First seen</span><b>' + escapeHtml(user.first_seen || "—") + "</b></div>" +
        '<div class="row"><span>Last active</span><b>' + escapeHtml(user.last_seen || "—") + "</b></div>" +
        (friends ? '<ul class="items">' + friends + "</ul>" : '<p class="muted small">No friends.</p>') +
        (games ? '<ul class="items">' + games + "</ul>" : "") +
      "</section>"
    );
  }).join("");
  el("admin-body").innerHTML =
    summary + (cards || '<p class="muted small">No users yet.</p>');
}

async function loadAdmin() {
  el("admin-body").innerHTML = '<p class="muted small">Loading users...</p>';
  try {
    renderAdmin(await fetchJson(apiUrl("/api/admin")));
  } catch (err) {
    el("admin-body").innerHTML = "";
    showError("Could not load the admin panel: " + err.message);
  }
}

el("admin-reload").addEventListener("click", loadAdmin);

async function loadMe() {
  try {
    const me = await fetchJson(apiUrl("/api/me"));
    if (me.is_admin) el("tab-admin").classList.remove("hidden");
  } catch (err) {
    // The Admin tab stays hidden.
  }
}

/* ---------- light snow, off by default ---------- */

const snowCanvas = el("snow");
const snowToggle = el("snow-toggle");
let snowOn = localStorage.getItem("rf-snow") === "on";
let snowFlakes = [];
let snowFrame = null;

function snowSize() {
  const ratio = window.devicePixelRatio || 1;
  snowCanvas.width = Math.floor(window.innerWidth * ratio);
  snowCanvas.height = Math.floor(window.innerHeight * ratio);
  const ctx = snowCanvas.getContext("2d");
  if (ctx) ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
}

function snowStart() {
  snowSize();
  snowFlakes = [];
  for (let i = 0; i < 40; i += 1) {
    snowFlakes.push({
      x: Math.random() * window.innerWidth,
      y: Math.random() * window.innerHeight,
      r: 0.8 + Math.random() * 1.8,
      speed: 8 + Math.random() * 20,
      drift: (Math.random() - 0.5) * 10,
    });
  }
  let last = performance.now();
  const step = (now) => {
    const ctx = snowCanvas.getContext("2d");
    if (!ctx) return;
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
    ctx.fillStyle = "rgba(255, 255, 255, .75)";
    snowFlakes.forEach((flake) => {
      flake.y += flake.speed * dt;
      flake.x += flake.drift * dt;
      if (flake.y > window.innerHeight + 4) {
        flake.y = -4;
        flake.x = Math.random() * window.innerWidth;
      }
      if (flake.x < -4) flake.x = window.innerWidth;
      if (flake.x > window.innerWidth + 4) flake.x = 0;
      ctx.beginPath();
      ctx.arc(flake.x, flake.y, flake.r, 0, Math.PI * 2);
      ctx.fill();
    });
    snowFrame = requestAnimationFrame(step);
  };
  snowFrame = requestAnimationFrame(step);
}

function snowStop() {
  if (snowFrame) cancelAnimationFrame(snowFrame);
  snowFrame = null;
  const ctx = snowCanvas.getContext("2d");
  if (ctx) ctx.clearRect(0, 0, snowCanvas.width, snowCanvas.height);
}

function applySnow(on) {
  snowOn = !!on;
  localStorage.setItem("rf-snow", snowOn ? "on" : "off");
  snowToggle.textContent = snowOn ? "Snow: On" : "Snow: Off";
  snowCanvas.classList.toggle("hidden", !snowOn);
  if (snowOn) snowStart();
  else snowStop();
}

snowToggle.addEventListener("click", () => applySnow(!snowOn));
window.addEventListener("resize", () => {
  if (snowOn) snowSize();
});
applySnow(snowOn);

loadMe().then(() => {
  loadFriends().then(() => {
    if (startId) openDetail(startId);
  });
});
