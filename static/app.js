// GSBspot — Client WebSocket + Interactive SVG World Map + Moviespot UI

const AVATARS = ["⚡", "🔥", "🦊", "🐉", "👾", "🎯", "🎬", "🌍"];
let selectedAvatar = localStorage.getItem("gsb_avatar") || "⚡";
let selectedGame = "borderspot";
let ws = null;
let roomState = null;
let countriesCatalog = [];
let moviesCatalog = [];
let worldGeoJson = null;
let iso3ToCountry = {};
let timerInterval = null;
let activeAcIndex = -1;
let borderStreak = parseInt(localStorage.getItem("gsb_border_streak") || "0", 10) || 0;
let lastStreakRoundKey = "";
let mapViewBox = { x: 0, y: 0, w: 1000, h: 500 };
let lastAutoZoomRoundKey = "";
let isDraggingMap = false;
let didDragMove = false;
let dragStartPt = { x: 0, y: 0 };
let dragStartBox = { x: 0, y: 0, w: 1000, h: 500 };

const $ = (id) => document.getElementById(id);

function normalize(str) {
  return (str || "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function showToast(text, level = "info") {
  const box = document.createElement("div");
  box.className = `toast ${level}`;
  box.textContent = text;
  $("toast-container").appendChild(box);
  setTimeout(() => box.remove(), 3400);
}

// --- INIT ---
async function init() {
  $("player-name").value = localStorage.getItem("gsb_name") || "";
  renderAvatarPicker();

  // Check if URL is /room/CODE
  const match = window.location.pathname.match(/^\/room\/([A-Za-z0-9]+)/);
  if (match) {
    $("join-code").value = match[1].toUpperCase();
  }

  // Load catalogs & GeoJSON in parallel
  const [cRes, mRes, gRes] = await Promise.all([
    fetch("/api/catalog/countries").then((r) => r.json()).catch(() => []),
    fetch("/api/catalog/movies").then((r) => r.json()).catch(() => []),
    fetch("/static/world.geojson").then((r) => r.json()).catch(() => null),
  ]);
  countriesCatalog = cRes;
  moviesCatalog = mRes;
  worldGeoJson = gRes;
  countriesCatalog.forEach((c) => { iso3ToCountry[c.iso3] = c; });

  wireEvents();
  if (worldGeoJson) buildBaseWorldSvg();

  // Auto-join if user opened an invite link and already has a saved nickname
  if (match && $("player-name").value.trim()) {
    connectAndSend({
      action: "join_room",
      code: match[1].toUpperCase(),
      name: getPlayerName(),
      avatar: selectedAvatar,
    });
  }
}

function renderAvatarPicker() {
  const wrap = $("avatar-picker");
  wrap.innerHTML = "";
  AVATARS.forEach((av) => {
    const btn = document.createElement("button");
    btn.className = `avatar-opt ${av === selectedAvatar ? "selected" : ""}`;
    btn.textContent = av;
    btn.onclick = () => {
      selectedAvatar = av;
      localStorage.setItem("gsb_avatar", av);
      renderAvatarPicker();
    };
    wrap.appendChild(btn);
  });
}

function getPlayerName() {
  const val = $("player-name").value.trim() || "Joueur" + Math.floor(10 + Math.random() * 89);
  localStorage.setItem("gsb_name", val);
  return val;
}

function wireEvents() {
  document.querySelectorAll(".game-card").forEach((card) => {
    card.onclick = () => {
      selectedGame = card.dataset.game;
      document.querySelectorAll(".game-card").forEach((c) => c.classList.toggle("selected", c === card));
    };
  });

  $("btn-create-room").onclick = () => {
    connectAndSend({
      action: "create_room",
      name: getPlayerName(),
      avatar: selectedAvatar,
      game_type: selectedGame,
    });
  };

  $("btn-join-room").onclick = () => {
    const code = $("join-code").value.trim().toUpperCase();
    if (!code) {
      showToast("Entre un code de room (ex: K7XP)", "warn");
      return;
    }
    connectAndSend({
      action: "join_room",
      code,
      name: getPlayerName(),
      avatar: selectedAvatar,
    });
  };

  $("join-code").addEventListener("keydown", (e) => {
    if (e.key === "Enter") $("btn-join-room").click();
  });

  $("btn-leave").onclick = () => {
    if (ws) ws.close();
    ws = null;
    roomState = null;
    history.replaceState({}, "", "/");
    $("room-view").classList.add("hidden");
    $("home-view").classList.remove("hidden");
  };

  const copyInvite = () => {
    if (!roomState) return;
    const url = `${window.location.origin}/room/${roomState.code}`;
    navigator.clipboard?.writeText(url).then(
      () => showToast(`Lien copié : ${url}`, "success"),
      () => showToast(`Code room : ${roomState.code}`, "info"),
    );
  };
  $("btn-copy-invite").onclick = copyInvite;
  $("btn-copy-link-lobby").onclick = copyInvite;

  document.querySelectorAll(".mode-pill").forEach((btn) => {
    btn.onclick = () => sendWs({ action: "switch_game", game_type: btn.dataset.switch });
  });

  document.querySelectorAll(".diff-pill").forEach((btn) => {
    btn.onclick = () => sendWs({ action: "set_difficulty", difficulty: btn.dataset.diff });
  });

  $("btn-zoom-in").onclick = () => zoomMap(0.72);
  $("btn-zoom-out").onclick = () => zoomMap(1.38);
  $("btn-zoom-reset").onclick = () => {
    lastAutoZoomRoundKey = "";
    if (roomState?.borderspot) updateWorldMapColors(roomState.borderspot, true);
    else applyViewBox(0, 0, 1000, 500);
  };
  wireMapPanZoom();

  $("btn-start-game").onclick = () => sendWs({ action: "start_round" });
  $("btn-next-round").onclick = () => sendWs({ action: "start_round" });
  $("btn-reset-scores").onclick = () => sendWs({ action: "reset_scores" });

  // Borderspot input + autocomplete
  wireAutocomplete(
    $("bs-input"),
    $("bs-dropdown"),
    () => countriesCatalog.map((c) => ({
      label: `${c.flag} ${c.name_fr}`,
      sub: c.name_en !== c.name_fr ? c.name_en : c.region,
      value: c.name_fr,
      search: normalize(`${c.name_fr} ${c.name_en} ${c.code}`),
    })),
    (val) => submitBorderGuess(val),
  );
  $("bs-submit").onclick = () => submitBorderGuess($("bs-input").value);
  $("bs-giveup").onclick = () => sendWs({ action: "give_up" });

  // Moviespot input + autocomplete
  wireAutocomplete(
    $("ms-input"),
    $("ms-dropdown"),
    () => moviesCatalog.map((m) => ({
      label: m.title_fr,
      sub: m.title_en !== m.title_fr ? `${m.title_en} (${m.year})` : `${m.year}`,
      value: m.title_fr,
      search: normalize(`${m.title_fr} ${m.title_en}`),
    })),
    (val) => submitMovieGuess(val),
  );
  $("ms-submit").onclick = () => submitMovieGuess($("ms-input").value);
  $("ms-skip").onclick = () => sendWs({ action: "skip_movie_clue" });
  $("ms-giveup").onclick = () => sendWs({ action: "give_up" });
}

function wireAutocomplete(input, dropdown, getItems, onSelect) {
  let filtered = [];

  function render() {
    const q = normalize(input.value);
    if (!q) {
      dropdown.classList.add("hidden");
      return;
    }
    const items = getItems();
    filtered = items
      .filter((it) => it.search.includes(q))
      .sort((a, b) => {
        const aStarts = a.search.startsWith(q) ? 0 : 1;
        const bStarts = b.search.startsWith(q) ? 0 : 1;
        return aStarts - bStarts;
      })
      .slice(0, 8);

    if (!filtered.length) {
      dropdown.classList.add("hidden");
      return;
    }
    activeAcIndex = 0;
    dropdown.innerHTML = "";
    filtered.forEach((it, idx) => {
      const row = document.createElement("div");
      row.className = `ac-item ${idx === 0 ? "active" : ""}`;
      row.innerHTML = `<span>${escapeHtml(it.label)}</span><span class="ac-sub">${escapeHtml(it.sub)}</span>`;
      row.onmousedown = (e) => {
        e.preventDefault();
        dropdown.classList.add("hidden");
        onSelect(it.value);
      };
      dropdown.appendChild(row);
    });
    dropdown.classList.remove("hidden");
  }

  input.addEventListener("input", render);
  input.addEventListener("blur", () => setTimeout(() => dropdown.classList.add("hidden"), 150));
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" && !dropdown.classList.contains("hidden")) {
      e.preventDefault();
      activeAcIndex = (activeAcIndex + 1) % filtered.length;
      updateAcHighlight(dropdown);
    } else if (e.key === "ArrowUp" && !dropdown.classList.contains("hidden")) {
      e.preventDefault();
      activeAcIndex = (activeAcIndex - 1 + filtered.length) % filtered.length;
      updateAcHighlight(dropdown);
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (!dropdown.classList.contains("hidden") && filtered[activeAcIndex]) {
        const chosen = filtered[activeAcIndex].value;
        dropdown.classList.add("hidden");
        onSelect(chosen);
      } else {
        dropdown.classList.add("hidden");
        onSelect(input.value);
      }
    }
  });
}

function updateAcHighlight(dropdown) {
  Array.from(dropdown.children).forEach((el, i) => {
    el.classList.toggle("active", i === activeAcIndex);
  });
}

function submitBorderGuess(val) {
  const clean = (val || "").trim();
  if (!clean) return;
  $("bs-input").value = "";
  sendWs({ action: "guess_border", country: clean });
}

function submitMovieGuess(val) {
  const clean = (val || "").trim();
  if (!clean) return;
  $("ms-input").value = "";
  sendWs({ action: "guess_movie", title: clean });
}

// --- WEBSOCKET ---
function connectAndSend(firstPayload) {
  if (ws) ws.close();
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  ws = new WebSocket(`${proto}//${window.location.host}/ws`);
  ws.onopen = () => ws.send(JSON.stringify(firstPayload));
  ws.onmessage = (ev) => {
    const data = JSON.parse(ev.data);
    if (data.type === "toast") {
      showToast(data.text, data.level);
    } else if (data.type === "error") {
      showToast(data.text, "error");
    } else if (data.type === "room_state") {
      roomState = data;
      renderRoom(data);
    }
  };
  ws.onclose = () => {
    clearInterval(timerInterval);
  };
}

function sendWs(payload) {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify(payload));
  }
}

// --- RENDER ROOM ---
function renderRoom(state) {
  $("home-view").classList.add("hidden");
  $("room-view").classList.remove("hidden");
  history.replaceState({}, "", `/room/${state.code}`);

  const isHost = state.you_id === state.host_id;
  $("room-code-display").textContent = state.code;
  $("streak-badge").textContent = `🔥 ${borderStreak}`;
  $("round-badge").textContent = state.round_number > 0 ? `Manche #${state.round_number}` : "Salon";
  $("btn-reset-scores").classList.toggle("hidden", !isHost);

  document.querySelectorAll(".mode-pill").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.switch === state.game_type);
    btn.disabled = !isHost || state.phase === "playing";
  });

  const showDiff = state.game_type === "borderspot";
  $("difficulty-picker").classList.toggle("hidden", !showDiff);
  document.querySelectorAll(".diff-pill").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.diff === state.difficulty);
    btn.disabled = !isHost;
  });

  // Countdown banner
  if (state.countdown_remaining_sec !== null && state.phase === "playing") {
    $("countdown-banner").classList.remove("hidden");
    $("countdown-sec").textContent = state.countdown_remaining_sec;
  } else {
    $("countdown-banner").classList.add("hidden");
  }

  // Live elapsed timer
  clearInterval(timerInterval);
  if (state.phase === "playing") {
    $("timer-badge").classList.remove("hidden");
    let elapsed = state.elapsed_sec || 0;
    let cd = state.countdown_remaining_sec;
    const tick = () => {
      const m = String(Math.floor(elapsed / 60)).padStart(2, "0");
      const s = String(elapsed % 60).padStart(2, "0");
      $("timer-badge").textContent = `⏱ ${m}:${s}`;
      if (cd !== null && cd > 0) {
        $("countdown-sec").textContent = cd;
        cd--;
      }
      elapsed++;
    };
    tick();
    timerInterval = setInterval(tick, 1000);
  } else {
    $("timer-badge").classList.add("hidden");
  }

  // Panels visibility
  const isLobby = state.phase === "lobby";
  $("lobby-panel").classList.toggle("hidden", !isLobby);
  $("borderspot-panel").classList.toggle("hidden", isLobby || state.game_type !== "borderspot");
  $("moviespot-panel").classList.toggle("hidden", isLobby || state.game_type !== "moviespot");

  if (isLobby) {
    if (state.game_type === "borderspot") {
      $("lobby-game-icon").textContent = "🌍";
      $("lobby-title").textContent = "Borderspot — Course aux frontières";
      $("lobby-desc").textContent = "Reliez le pays de départ à l'arrivée le plus vite possible. Chaque erreur retire -150 pts !";
    } else {
      $("lobby-game-icon").textContent = "🎬";
      $("lobby-title").textContent = "Moviespot — Devine le film";
      $("lobby-desc").textContent = "Affiche floutée + 6 indices progressifs. Le premier qui trouve avec le moins d'essais gagne !";
    }
    $("btn-start-game").classList.toggle("hidden", !isHost);
    $("lobby-wait-hint").classList.toggle("hidden", isHost);
  }

  if (state.borderspot) renderBorderspot(state);
  if (state.moviespot) renderMoviespot(state);
  renderRoundOver(state);
  renderLeaderboard(state);
}

function renderBorderspot(state) {
  const b = state.borderspot;
  $("bs-start").textContent = `${b.start.flag} ${b.start.name_fr}`;
  $("bs-end").textContent = `${b.end.flag} ${b.end.name_fr}`;
  $("bs-optimal-badge").textContent = `Route la plus courte : ${b.optimal_hops} pays`;
  $("bs-errors-badge").textContent = `Essais : ${b.my_visited.length}/${b.max_guesses} • ✕ ${b.my_errors} • ~ ${b.my_detours}`;

  // Update persistent Borderspot streak once per finished round
  const roundKey = `${state.code}_${state.round_number}`;
  if ((b.my_solved || b.my_gave_up) && lastStreakRoundKey !== roundKey) {
    lastStreakRoundKey = roundKey;
    borderStreak = b.my_solved ? borderStreak + 1 : 0;
    localStorage.setItem("gsb_border_streak", String(borderStreak));
    $("streak-badge").textContent = `🔥 ${borderStreak}`;
  }

  const locked = state.phase !== "playing" || b.my_solved || b.my_gave_up;
  $("bs-controls").classList.toggle("hidden", locked);

  // Trail chips with official ✓ / ~ / ✕ icons
  const trail = $("bs-trail");
  trail.innerHTML = "";
  const addChip = (text, cls) => {
    const span = document.createElement("span");
    span.className = `chip ${cls}`;
    span.textContent = text;
    trail.appendChild(span);
  };
  addChip(`${b.start.flag} ${b.start.name_fr}`, "chip-start");
  b.my_visited.forEach((c) => {
    const icon = c.status === "tick" ? "✓" : c.status === "wave" ? "~" : "✕";
    const cls = c.status === "tick" ? "chip-tick" : c.status === "wave" ? "chip-wave" : "chip-cross";
    addChip(`${icon} ${c.flag} ${c.name_fr}`, cls);
  });
  addChip(`${b.end.flag} ${b.end.name_fr}`, "chip-end");

  if (b.optimal_path && b.optimal_path.length) {
    const label = document.createElement("div");
    label.style.width = "100%";
    label.style.marginTop = "8px";
    label.className = "muted-sm";
    label.textContent = "🔵 Route la plus courte : " + b.optimal_path.map((c) => `${c.flag} ${c.name_fr}`).join(" → ");
    trail.appendChild(label);
  }

  const shouldAutoZoom = lastAutoZoomRoundKey !== roundKey;
  if (shouldAutoZoom) lastAutoZoomRoundKey = roundKey;
  updateWorldMapColors(b, shouldAutoZoom);
}

function renderMoviespot(state) {
  const m = state.moviespot;
  $("ms-poster").src = m.poster_url;
  $("ms-stage-badge").textContent = m.stage === 0 ? "🎬 Révélé" : `Indice ${m.stage} / ${m.max_attempts}`;

  // Attempt dots
  const dots = $("ms-attempt-dots");
  dots.innerHTML = "";
  for (let i = 0; i < m.max_attempts; i++) {
    const d = document.createElement("span");
    const att = m.my_attempts[i];
    if (att) d.className = `attempt-dot ${att.correct ? "hit" : "miss"}`;
    else if (i === m.my_attempts.length && !m.my_solved && !m.my_gave_up) d.className = "attempt-dot cur";
    else d.className = "attempt-dot";
    dots.appendChild(d);
  }

  // Progressive clues
  const cluesWrap = $("ms-clues-list");
  cluesWrap.innerHTML = "";
  m.clues.forEach((cl) => {
    const div = document.createElement("div");
    div.className = "clue-box";
    div.innerHTML = `<div class="clue-label">${escapeHtml(cl.label)}</div><div class="clue-val">${escapeHtml(cl.value)}</div>`;
    cluesWrap.appendChild(div);
  });

  // Attempts history
  const attList = $("ms-attempts-list");
  attList.innerHTML = "";
  if (!m.my_attempts.length) {
    attList.innerHTML = `<div class="muted-sm">Aucun essai pour l'instant — tente ta chance !</div>`;
  } else {
    m.my_attempts.forEach((a, idx) => {
      const row = document.createElement("div");
      row.className = `attempt-row ${a.correct ? "ok" : "bad"}`;
      row.textContent = `#${idx + 1} • ${a.correct ? "✅ " : "❌ "}${a.guess}`;
      attList.appendChild(row);
    });
  }

  const locked = state.phase !== "playing" || m.my_solved || m.my_gave_up;
  $("ms-controls").classList.toggle("hidden", locked);
  $("ms-extra-actions").classList.toggle("hidden", locked);

  if (m.answer) {
    $("ms-answer-overlay").classList.remove("hidden");
    $("ms-answer-title").textContent = m.answer.title_fr;
    const enBit = m.answer.title_en !== m.answer.title_fr ? ` (${m.answer.title_en})` : "";
    $("ms-answer-meta").textContent = `${m.answer.year}${enBit} • ${m.answer.director}`;
  } else {
    $("ms-answer-overlay").classList.add("hidden");
  }
}

function renderRoundOver(state) {
  const bar = $("round-over-bar");
  if (state.phase !== "round_over") {
    bar.classList.add("hidden");
    return;
  }
  bar.classList.remove("hidden");
  const solvers = state.players.filter((p) => p.solved).sort((a, b) => b.round_score - a.round_score);
  if (solvers.length) {
    const w = solvers[0];
    const timeStr = w.solve_time_ms ? ` en ${(w.solve_time_ms / 1000).toFixed(1)}s` : "";
    $("round-over-title").textContent = `🏆 ${w.avatar} ${w.name} remporte la manche (+${w.round_score} pts) !`;
    $("round-over-sub").textContent = `Trouvé${timeStr}. Prêts pour la suivante ?`;
  } else {
    $("round-over-title").textContent = "😅 Personne n'a trouvé cette manche !";
    $("round-over-sub").textContent = "Cliquez sur Relancer pour passer direct au prochain défi.";
  }
}

function renderLeaderboard(state) {
  const list = $("players-list");
  list.innerHTML = "";
  state.players.forEach((p, idx) => {
    const row = document.createElement("div");
    row.className = `player-row ${p.id === state.you_id ? "me" : ""} ${p.solved ? "solved" : ""}`;
    let status = "En attente…";
    if (state.phase !== "lobby") {
      if (p.solved) {
        const sec = p.solve_time_ms ? `${(p.solve_time_ms / 1000).toFixed(1)}s` : "";
        status = state.game_type === "borderspot"
          ? `🏁 Fini (${sec} • ${p.errors} err.)`
          : `🎬 Trouvé (${p.attempts_count}/6)`;
      } else if (p.gave_up) {
        status = "🏳️ Abandon / Échoué";
      } else if (state.game_type === "borderspot") {
        status = `${p.steps_count} pays • ${p.errors} err.`;
      } else {
        status = `Essai ${p.attempts_count + 1}/6…`;
      }
    } else {
      status = p.is_host ? "👑 Hôte de la room" : "Prêt";
    }
    const roundGain = p.round_score > 0 ? `<span>+${p.round_score}</span>` : "";
    row.innerHTML = `
      <div class="p-avatar">${escapeHtml(p.avatar)}</div>
      <div class="p-info">
        <div class="p-name">${idx + 1}. ${escapeHtml(p.name)}${p.is_host ? " 👑" : ""}</div>
        <div class="p-status">${escapeHtml(status)}</div>
      </div>
      <div class="p-score">
        <strong>${p.total_score}</strong>
        ${roundGain}
      </div>
    `;
    list.appendChild(row);
  });
}

// --- INTERACTIVE SVG WORLD MAP ---
function projectPoint(lon, lat) {
  const x = ((lon + 180) / 360) * 1000;
  const y = ((90 - lat) / 180) * 500;
  return [x, y];
}

function ringToPath(ring) {
  return ring.map((pt, i) => {
    const [x, y] = projectPoint(pt[0], pt[1]);
    return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(" ") + " Z";
}

function buildBaseWorldSvg() {
  const svg = $("world-svg");
  svg.innerHTML = "";
  if (!worldGeoJson || !worldGeoJson.features) return;

  const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
  g.id = "world-group";
  svg.appendChild(g);

  const pinsGroup = document.createElementNS("http://www.w3.org/2000/svg", "g");
  pinsGroup.id = "pins-group";
  svg.appendChild(pinsGroup);

  for (const feat of worldGeoJson.features) {
    const iso3 = feat.id || feat.properties?.ISO_A3 || "";
    const geom = feat.geometry;
    if (!geom) continue;
    const polys = geom.type === "Polygon" ? [geom.coordinates] : geom.type === "MultiPolygon" ? geom.coordinates : [];
    const dParts = [];
    for (const poly of polys) {
      if (poly[0]) dParts.push(ringToPath(poly[0]));
    }
    if (!dParts.length) continue;

    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", dParts.join(" "));
    path.setAttribute("class", "country-path");
    path.dataset.iso3 = iso3;

    const cInfo = iso3ToCountry[iso3];
    const displayName = cInfo ? `${cInfo.flag} ${cInfo.name_fr}` : (feat.properties?.name || iso3);

    path.addEventListener("mouseenter", () => {
      const tip = $("map-tooltip");
      tip.textContent = displayName;
      tip.classList.remove("hidden");
    });
    path.addEventListener("mouseleave", () => {
      $("map-tooltip").classList.add("hidden");
    });
    path.addEventListener("click", () => {
      if (didDragMove) return;
      if (cInfo && roomState?.phase === "playing" && roomState?.game_type === "borderspot") {
        submitBorderGuess(cInfo.name_fr);
      }
    });

    g.appendChild(path);
  }
}

function applyViewBox(x, y, w, h) {
  const clampedW = Math.max(80, Math.min(1000, w));
  const clampedH = clampedW / 2;
  const clampedX = Math.max(0, Math.min(1000 - clampedW, x));
  const clampedY = Math.max(0, Math.min(500 - clampedH, y));
  mapViewBox = { x: clampedX, y: clampedY, w: clampedW, h: clampedH };
  $("world-svg").setAttribute("viewBox", `${clampedX.toFixed(1)} ${clampedY.toFixed(1)} ${clampedW.toFixed(1)} ${clampedH.toFixed(1)}`);
}

function zoomMap(factor) {
  const cx = mapViewBox.x + mapViewBox.w / 2;
  const cy = mapViewBox.y + mapViewBox.h / 2;
  const nw = mapViewBox.w * factor;
  const nh = nw / 2;
  applyViewBox(cx - nw / 2, cy - nh / 2, nw, nh);
}

function wireMapPanZoom() {
  const svg = $("world-svg");
  svg.addEventListener("wheel", (e) => {
    e.preventDefault();
    zoomMap(e.deltaY > 0 ? 1.2 : 0.82);
  }, { passive: false });

  svg.addEventListener("pointerdown", (e) => {
    isDraggingMap = true;
    didDragMove = false;
    dragStartPt = { x: e.clientX, y: e.clientY };
    dragStartBox = { ...mapViewBox };
    svg.classList.add("dragging");
  });

  window.addEventListener("pointermove", (e) => {
    if (!isDraggingMap) return;
    const dxPx = e.clientX - dragStartPt.x;
    const dyPx = e.clientY - dragStartPt.y;
    if (Math.abs(dxPx) > 4 || Math.abs(dyPx) > 4) didDragMove = true;
    const rect = svg.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const dx = (dxPx / rect.width) * dragStartBox.w;
    const dy = (dyPx / rect.height) * dragStartBox.h;
    applyViewBox(dragStartBox.x - dx, dragStartBox.y - dy, dragStartBox.w, dragStartBox.h);
  });

  window.addEventListener("pointerup", () => {
    if (!isDraggingMap) return;
    isDraggingMap = false;
    svg.classList.remove("dragging");
    setTimeout(() => { didDragMove = false; }, 50);
  });
}

function updateWorldMapColors(b, autoZoom = false) {
  const svg = $("world-svg");
  const statusByIso3 = {};
  b.my_visited.forEach((c) => { statusByIso3[c.iso3] = c.status || "tick"; });
  const optimalIso3 = new Set((b.optimal_path || []).map((c) => c.iso3));
  const focusIso3 = new Set([b.start.iso3, b.end.iso3, ...Object.keys(statusByIso3), ...optimalIso3]);

  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;

  svg.querySelectorAll(".country-path").forEach((el) => {
    const iso = el.dataset.iso3;
    el.classList.remove("state-start", "state-end", "state-tick", "state-wave", "state-cross", "state-optimal");

    if (iso === b.start.iso3) el.classList.add("state-start");
    else if (iso === b.end.iso3) el.classList.add("state-end");
    else if (statusByIso3[iso]) el.classList.add(`state-${statusByIso3[iso]}`);
    else if (optimalIso3.has(iso)) el.classList.add("state-optimal");

    if (autoZoom && focusIso3.has(iso)) {
      try {
        const bb = el.getBBox();
        if (bb.width > 0 && bb.height > 0 && bb.width < 450) {
          minX = Math.min(minX, bb.x);
          minY = Math.min(minY, bb.y);
          maxX = Math.max(maxX, bb.x + bb.width);
          maxY = Math.max(maxY, bb.y + bb.height);
        }
      } catch (_) {}
    }
  });

  // Render pin markers for tiny microstates (Vatican, Monaco, Andorra, San Marino, Liechtenstein)
  const pinsGroup = $("pins-group");
  if (pinsGroup) {
    pinsGroup.innerHTML = "";
    b.my_visited.forEach((c) => {
      if (!c.pin) return;
      const [px, py] = projectPoint(c.pin[0], c.pin[1]);
      const color = c.status === "tick" ? "#10b981" : c.status === "wave" ? "#f59e0b" : "#f43f5e";
      const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      circle.setAttribute("cx", px.toFixed(1));
      circle.setAttribute("cy", py.toFixed(1));
      circle.setAttribute("r", "3.2");
      circle.setAttribute("fill", color);
      circle.setAttribute("stroke", "#ffffff");
      circle.setAttribute("stroke-width", "0.9");
      pinsGroup.appendChild(circle);
    });
  }

  if (autoZoom) {
    if (isFinite(minX) && isFinite(maxX)) {
      const padX = Math.max(40, (maxX - minX) * 0.4);
      const padY = Math.max(25, (maxY - minY) * 0.4);
      const rawW = (maxX - minX) + padX * 2;
      const rawH = (maxY - minY) + padY * 2;
      const w = Math.max(rawW, rawH * 2);
      const h = w / 2;
      const cx = (minX + maxX) / 2;
      const cy = (minY + maxY) / 2;
      applyViewBox(cx - w / 2, cy - h / 2, w, h);
    } else {
      applyViewBox(0, 0, 1000, 500);
    }
  }
}

function escapeHtml(s) {
  return String(s || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

init();
