// GSBspot — Clean WebSocket client + 3D Orthographic Globe + Affichespot

const COLORS = ["#3b82f6", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#06b6d4", "#ec4899", "#84cc16"];
let selectedColor = localStorage.getItem("gsb_color") || "#3b82f6";
if (!COLORS.includes(selectedColor)) selectedColor = "#3b82f6";

let selectedGame = "borderspot";
let ws = null;
let roomState = null;
let countriesCatalog = [];
let moviesCatalog = [];
let globe = null;
let timerInterval = null;
let activeAcIndex = -1;
let borderStreak = parseInt(localStorage.getItem("gsb_border_streak") || "0", 10) || 0;
let lastStreakRoundKey = "";
let lastGlobeRoundKey = "";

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

function initialsOf(name) {
  const parts = String(name || "?").trim().split(/\s+/).filter(Boolean);
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
  return String(name || "?").trim().slice(0, 2).toUpperCase();
}

function showToast(text, level = "info") {
  const box = document.createElement("div");
  box.className = `toast ${level}`;
  box.textContent = text;
  $("toast-container").appendChild(box);
  setTimeout(() => box.remove(), 3200);
}

async function init() {
  $("player-name").value = localStorage.getItem("gsb_name") || "";
  renderColorPicker();

  const match = window.location.pathname.match(/^\/room\/([A-Za-z0-9]+)/);
  if (match) {
    $("join-code").value = match[1].toUpperCase();
  }

  globe = new BorderspotGlobe($("globe-canvas"));

  const [cRes, mRes, gRes] = await Promise.all([
    fetch("/api/catalog/countries").then((r) => r.json()).catch(() => []),
    fetch("/api/catalog/movies").then((r) => r.json()).catch(() => []),
    fetch("/static/world.geojson").then((r) => r.json()).catch(() => null),
  ]);
  countriesCatalog = cRes;
  moviesCatalog = mRes;
  if (gRes) globe.loadGeoJson(gRes);

  wireEvents();

  if (match && $("player-name").value.trim()) {
    connectAndSend({
      action: "join_room",
      code: match[1].toUpperCase(),
      name: getPlayerName(),
      color: selectedColor,
    });
  }
}

function renderColorPicker() {
  const wrap = $("color-picker");
  wrap.innerHTML = "";
  COLORS.forEach((hex) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `color-dot ${hex === selectedColor ? "selected" : ""}`;
    btn.style.backgroundColor = hex;
    btn.title = hex;
    btn.onclick = () => {
      selectedColor = hex;
      localStorage.setItem("gsb_color", hex);
      renderColorPicker();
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
  document.querySelectorAll(".game-tile").forEach((tile) => {
    tile.onclick = () => {
      selectedGame = tile.dataset.game;
      document.querySelectorAll(".game-tile").forEach((t) => t.classList.toggle("selected", t === tile));
    };
  });

  $("btn-create-room").onclick = () => {
    connectAndSend({
      action: "create_room",
      name: getPlayerName(),
      color: selectedColor,
      game_type: selectedGame,
    });
  };

  $("btn-join-room").onclick = () => {
    const code = $("join-code").value.trim().toUpperCase();
    if (!code) {
      showToast("Entre un code de room", "warn");
      return;
    }
    connectAndSend({
      action: "join_room",
      code,
      name: getPlayerName(),
      color: selectedColor,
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

  document.querySelectorAll(".mode-btn").forEach((btn) => {
    btn.onclick = () => sendWs({ action: "switch_game", game_type: btn.dataset.switch });
  });

  $("btn-start-game").onclick = () => sendWs({ action: "start_round" });
  $("btn-next-round").onclick = () => sendWs({ action: "start_round" });
  $("btn-reset-scores").onclick = () => sendWs({ action: "reset_scores" });

  $("btn-zoom-in").onclick = () => globe?.zoomBy(1.3);
  $("btn-zoom-out").onclick = () => globe?.zoomBy(0.76);
  $("btn-zoom-reset").onclick = () => globe?.focusEndpoints();

  // Borderspot autocomplete (pure text/list input, zero map hover/click spoilers)
  wireAutocomplete(
    $("bs-input"),
    $("bs-dropdown"),
    () => countriesCatalog.map((c) => ({
      label: c.name_fr,
      sub: c.name_en !== c.name_fr ? c.name_en : c.region,
      value: c.name_fr,
      search: normalize(`${c.name_fr} ${c.name_en} ${c.code}`),
    })),
    (val) => submitBorderGuess(val),
  );
  $("bs-submit").onclick = () => submitBorderGuess($("bs-input").value);
  $("bs-giveup").onclick = () => sendWs({ action: "give_up" });

  // Affichespot autocomplete
  wireAutocomplete(
    $("ms-input"),
    $("ms-dropdown"),
    () => moviesCatalog.map((m) => ({
      label: m.title_fr,
      sub: m.title_en !== m.title_fr ? `${m.title_en} (${m.year})` : `${m.year}`,
      value: m.title_fr,
      search: normalize(`${m.title_fr} ${m.title_en}`),
    })),
    (val) => submitAfficheGuess(val),
  );
  $("ms-submit").onclick = () => submitAfficheGuess($("ms-input").value);
  $("ms-skip").onclick = () => sendWs({ action: "skip_affiche_clue" });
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
      .sort((a, b) => (a.search.startsWith(q) ? 0 : 1) - (b.search.startsWith(q) ? 0 : 1))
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
      Array.from(dropdown.children).forEach((el, i) => el.classList.toggle("active", i === activeAcIndex));
    } else if (e.key === "ArrowUp" && !dropdown.classList.contains("hidden")) {
      e.preventDefault();
      activeAcIndex = (activeAcIndex - 1 + filtered.length) % filtered.length;
      Array.from(dropdown.children).forEach((el, i) => el.classList.toggle("active", i === activeAcIndex));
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

function submitBorderGuess(val) {
  const clean = (val || "").trim();
  if (!clean) return;
  $("bs-input").value = "";
  sendWs({ action: "guess_border", country: clean });
}

function submitAfficheGuess(val) {
  const clean = (val || "").trim();
  if (!clean) return;
  $("ms-input").value = "";
  sendWs({ action: "guess_affiche", title: clean });
}

function connectAndSend(firstPayload) {
  if (ws) ws.close();
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  ws = new WebSocket(`${proto}//${window.location.host}/ws`);
  ws.onopen = () => ws.send(JSON.stringify(firstPayload));
  ws.onmessage = (ev) => {
    const data = JSON.parse(ev.data);
    if (data.type === "toast") showToast(data.text, data.level);
    else if (data.type === "error") showToast(data.text, "error");
    else if (data.type === "room_state") {
      roomState = data;
      renderRoom(data);
    }
  };
  ws.onclose = () => clearInterval(timerInterval);
}

function sendWs(payload) {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify(payload));
  }
}

function renderRoom(state) {
  $("home-view").classList.add("hidden");
  $("room-view").classList.remove("hidden");
  history.replaceState({}, "", `/room/${state.code}`);

  const isHost = state.you_id === state.host_id;
  $("room-code-display").textContent = state.code;
  $("streak-badge").textContent = `Série ${borderStreak}`;
  $("streak-badge").classList.toggle("hidden", state.game_type !== "borderspot");
  $("round-badge").textContent = state.round_number > 0 ? `Manche ${state.round_number}` : "Salon";
  $("btn-reset-scores").classList.toggle("hidden", !isHost);

  document.querySelectorAll(".mode-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.switch === state.game_type);
    btn.disabled = !isHost || state.phase === "playing";
  });

  if (state.countdown_remaining_sec !== null && state.phase === "playing") {
    $("countdown-banner").classList.remove("hidden");
    $("countdown-sec").textContent = state.countdown_remaining_sec;
  } else {
    $("countdown-banner").classList.add("hidden");
  }

  clearInterval(timerInterval);
  if (state.phase === "playing") {
    $("timer-badge").classList.remove("hidden");
    let elapsed = state.elapsed_sec || 0;
    let cd = state.countdown_remaining_sec;
    const tick = () => {
      const m = String(Math.floor(elapsed / 60)).padStart(2, "0");
      const s = String(elapsed % 60).padStart(2, "0");
      $("timer-badge").textContent = `${m}:${s}`;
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

  const isLobby = state.phase === "lobby";
  $("lobby-panel").classList.toggle("hidden", !isLobby);
  $("borderspot-panel").classList.toggle("hidden", isLobby || state.game_type !== "borderspot");
  $("affichespot-panel").classList.toggle("hidden", isLobby || state.game_type !== "affichespot");

  if (isLobby) {
    const isBorder = state.game_type === "borderspot";
    $("lobby-title").textContent = isBorder ? "Borderspot" : "Affichespot";
    $("lobby-desc").textContent = isBorder
      ? "Tourne le globe 3D et relie le départ à l'arrivée. La difficulté monte automatiquement d'un cran à chaque manche."
      : "Identifie le film à partir de son affiche floutée et des indices progressifs. Le premier qui trouve avec le moins d'essais gagne.";
    $("progression-preview").classList.toggle("hidden", !isBorder);
    $("btn-start-game").classList.toggle("hidden", !isHost);
    $("lobby-wait-hint").classList.toggle("hidden", isHost);
  }

  if (state.borderspot) renderBorderspot(state);
  if (state.affichespot) renderAffichespot(state);
  renderRoundOver(state);
  renderLeaderboard(state);
}

function renderBorderspot(state) {
  const b = state.borderspot;
  $("bs-start").textContent = b.start.name_fr;
  $("bs-end").textContent = b.end.name_fr;
  $("bs-diff-badge").textContent = state.difficulty_label || "Facile";
  $("bs-optimal-badge").textContent = `Route la plus courte : ${b.optimal_hops} pays`;
  $("bs-errors-badge").textContent = `${b.my_visited.length}/${b.max_guesses} essais · ✕ ${b.my_errors} · ~ ${b.my_detours}`;

  const roundKey = `${state.code}_${state.round_number}`;
  if ((b.my_solved || b.my_gave_up) && lastStreakRoundKey !== roundKey) {
    lastStreakRoundKey = roundKey;
    borderStreak = b.my_solved ? borderStreak + 1 : 0;
    localStorage.setItem("gsb_border_streak", String(borderStreak));
    $("streak-badge").textContent = `Série ${borderStreak}`;
  }

  const locked = state.phase !== "playing" || b.my_solved || b.my_gave_up;
  $("bs-controls").classList.toggle("hidden", locked);

  const trail = $("bs-trail");
  trail.innerHTML = "";
  const addChip = (text, cls) => {
    const span = document.createElement("span");
    span.className = `chip ${cls}`;
    span.textContent = text;
    trail.appendChild(span);
  };
  addChip(b.start.name_fr, "chip-start");
  b.my_visited.forEach((c) => {
    const icon = c.status === "tick" ? "✓" : c.status === "wave" ? "~" : "✕";
    const cls = c.status === "tick" ? "chip-tick" : c.status === "wave" ? "chip-wave" : "chip-cross";
    addChip(`${icon} ${c.name_fr}`, cls);
  });
  addChip(b.end.name_fr, "chip-end");

  if (b.optimal_path && b.optimal_path.length) {
    const line = document.createElement("div");
    line.className = "solution-line";
    line.textContent = "Route la plus courte : " + b.optimal_path.map((c) => c.name_fr).join(" → ");
    trail.appendChild(line);
  }

  // Ensure canvas has valid dimensions right after unhiding
  const shouldFly = lastGlobeRoundKey !== roundKey;
  if (shouldFly) lastGlobeRoundKey = roundKey;
  requestAnimationFrame(() => {
    globe._resize();
    globe.setRoundState(b, shouldFly);
  });
}

function renderAffichespot(state) {
  const m = state.affichespot;
  $("ms-poster").src = m.poster_url;
  $("ms-stage-badge").textContent = m.stage === 0 ? "Révélé" : `${m.stage} / ${m.max_attempts}`;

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

  const cluesWrap = $("ms-clues-list");
  cluesWrap.innerHTML = "";
  m.clues.forEach((cl) => {
    const div = document.createElement("div");
    div.className = "clue-row";
    div.innerHTML = `<div class="clue-k">${escapeHtml(cl.label)}</div><div class="clue-v">${escapeHtml(cl.value)}</div>`;
    cluesWrap.appendChild(div);
  });

  const attList = $("ms-attempts-list");
  attList.innerHTML = "";
  if (!m.my_attempts.length) {
    attList.innerHTML = `<div class="muted-sm">Aucun essai pour l'instant.</div>`;
  } else {
    m.my_attempts.forEach((a, idx) => {
      const row = document.createElement("div");
      row.className = `attempt-row ${a.correct ? "ok" : "bad"}`;
      row.innerHTML = `<span class="mono">${idx + 1}.</span><span>${escapeHtml(a.guess)}</span>`;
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
    $("ms-answer-meta").textContent = `${m.answer.year}${enBit} · ${m.answer.director}`;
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
    $("round-over-title").textContent = `${w.name} remporte la manche (+${w.round_score} pts)`;
    const nextHint = state.game_type === "borderspot"
      ? `Prochaine difficulté : ${state.next_difficulty_label}`
      : "Prêts pour le prochain film ?";
    $("round-over-sub").textContent = `Trouvé${timeStr}. ${nextHint}`;
  } else {
    $("round-over-title").textContent = "Personne n'a trouvé cette manche";
    const nextHint = state.game_type === "borderspot"
      ? `Prochaine manche : ${state.next_difficulty_label}`
      : "Relancez directement une nouvelle affiche.";
    $("round-over-sub").textContent = nextHint;
  }
  $("btn-next-round").textContent = state.game_type === "borderspot"
    ? `Manche suivante (${state.next_difficulty_label})`
    : "Relancer une manche";
}

function renderLeaderboard(state) {
  const list = $("players-list");
  list.innerHTML = "";
  state.players.forEach((p, idx) => {
    const row = document.createElement("div");
    row.className = `player-row ${p.id === state.you_id ? "me" : ""} ${p.solved ? "solved" : ""}`;
    let status = "En attente";
    if (state.phase !== "lobby") {
      if (p.solved) {
        const sec = p.solve_time_ms ? `${(p.solve_time_ms / 1000).toFixed(1)}s` : "";
        status = state.game_type === "borderspot"
          ? `Terminé · ${sec} · ${p.errors} err.`
          : `Trouvé · ${p.attempts_count}/6`;
      } else if (p.gave_up) {
        status = "Abandon";
      } else if (state.game_type === "borderspot") {
        status = `${p.steps_count} essai(s) · ${p.errors} err.`;
      } else {
        status = `Essai ${p.attempts_count + 1}/6`;
      }
    } else {
      status = p.is_host ? "Hôte" : "Prêt";
    }
    const roundGain = p.round_score > 0 ? `<span>+${p.round_score}</span>` : "";
    const hostTag = p.is_host ? `<span class="p-host">HÔTE</span>` : "";
    row.innerHTML = `
      <div class="p-badge" style="background:${escapeHtml(p.color || "#3b82f6")}">${escapeHtml(initialsOf(p.name))}</div>
      <div class="p-info">
        <div class="p-name">${idx + 1}. ${escapeHtml(p.name)}${hostTag}</div>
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

function escapeHtml(s) {
  return String(s || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

init();
