// GSBspot — WebSocket client + 3D Globe (Borderspot) + Trailer Player (Moviespot) + Poster Blur (Affichespot)

const COLORS = ["#3b82f6", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#06b6d4", "#ec4899", "#84cc16"];
let selectedColor = localStorage.getItem("gsb_color") || "#3b82f6";
if (!COLORS.includes(selectedColor)) selectedColor = "#3b82f6";

let selectedGame = "shuffle";
let ws = null;
let roomState = null;
let countriesCatalog = [];
let moviesCatalog = [];
let flagsCatalog = [];
let lastFlagUrl = "";
let lastFlagNextRadiusNorm = 0.0375;
let globe = null;
let mvPlayer = null;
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
  mvPlayer = new MoviespotPlayer({
    hostId: "mv-yt-host",
    screenEl: $("mv-screen"),
    shieldEl: $("mv-shield"),
    curtainEl: $("mv-curtain"),
    curtainTextEl: $("mv-curtain-text"),
    curtainBtnEl: $("mv-curtain-btn"),
    curtainBtnLabelEl: $("mv-curtain-btn-label"),
    playBtnEl: $("mv-play-btn"),
    progressFillEl: $("mv-progress-fill"),
    timeLabelEl: $("mv-time-label"),
    muteBtnEl: $("mv-mute-btn"),
    volumeEl: $("mv-volume"),
    errorBoxEl: $("mv-error-box"),
    onBroken: () => sendWs({ action: "skip_broken_trailer" }),
  });

  wireEvents();
  window.ExtraGames?.init({
    sendWs,
    escapeHtml,
    normalize,
    wireAutocomplete,
    getRoomState: () => roomState,
  });

  const [cRes, mRes, fRes, sRes, aRes, gdRes, anRes, gRes] = await Promise.all([
    fetch("/api/catalog/countries").then((r) => r.json()).catch(() => []),
    fetch("/api/catalog/movies").then((r) => r.json()).catch(() => []),
    fetch("/api/catalog/flags").then((r) => r.json()).catch(() => []),
    fetch("/api/catalog/songs").then((r) => r.json()).catch(() => []),
    fetch("/api/catalog/albums").then((r) => r.json()).catch(() => []),
    fetch("/api/catalog/gamedle").then((r) => r.json()).catch(() => []),
    fetch("/api/catalog/animes").then((r) => r.json()).catch(() => []),
    fetch("/static/world.geojson").then((r) => r.json()).catch(() => null),
  ]);
  countriesCatalog = cRes;
  moviesCatalog = mRes;
  flagsCatalog = fRes;
  window.ExtraGames?.setCatalogs(sRes, aRes, gdRes, anRes);
  if (gRes) globe.loadGeoJson(gRes);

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

function movieAutocompleteItems() {
  return moviesCatalog.map((m) => ({
    label: m.title_fr,
    sub: m.title_en !== m.title_fr ? `${m.title_en} (${m.year})` : `${m.year}`,
    value: m.title_fr,
    search: normalize(`${m.title_fr} ${m.title_en}`),
  }));
}

function wireEvents() {
  document.querySelectorAll(".cat-tab").forEach((tab) => {
    tab.onclick = () => {
      const cat = tab.dataset.cat;
      document.querySelectorAll(".cat-tab").forEach((t) => t.classList.toggle("active", t === tab));
      document.querySelectorAll(".game-tile").forEach((tile) => {
        tile.classList.toggle("hidden", cat !== "all" && tile.dataset.cat !== cat);
      });
    };
  });

  document.querySelectorAll(".game-tile").forEach((tile) => {
    tile.onclick = () => {
      selectedGame = tile.dataset.game;
      document.querySelectorAll(".game-tile").forEach((t) => t.classList.toggle("selected", t === tile));
      const label = tile.dataset.title || selectedGame;
      $("btn-create-room").textContent = `Créer une room · ${label}`;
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
    mvPlayer?.stopAndHide();
    window.ExtraGames?.stopAll();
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

  $("mode-select").onchange = () => {
    mvPlayer?.stopAndHide();
    window.ExtraGames?.stopAll();
    sendWs({ action: "switch_game", game_type: $("mode-select").value });
  };

  document.querySelectorAll(".diff-pick-btn").forEach((btn) => {
    btn.onclick = () => sendWs({ action: "set_moviespot_difficulty", difficulty: btn.dataset.mvDiff });
  });

  document.querySelectorAll(".fs-diff-btn").forEach((btn) => {
    btn.onclick = () => sendWs({ action: "set_flag_difficulty", difficulty: btn.dataset.fsDiff });
  });

  document.querySelectorAll(".ad-diff-btn").forEach((btn) => {
    btn.onclick = () => sendWs({ action: "set_animedle_difficulty", difficulty: btn.dataset.adDiff });
  });

  $("btn-start-game").onclick = () => sendWs({ action: "start_round" });
  $("btn-next-round").onclick = () => sendWs({ action: "start_round" });
  $("btn-reset-scores").onclick = () => sendWs({ action: "reset_scores" });

  $("btn-zoom-in").onclick = () => globe?.zoomBy(1.3);
  $("btn-zoom-out").onclick = () => globe?.zoomBy(0.76);
  $("btn-zoom-reset").onclick = () => globe?.focusEndpoints();

  // Borderspot autocomplete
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

  // Moviespot (trailers 1s -> 3s -> 6s -> 10s) autocomplete & controls
  wireAutocomplete(
    $("mv-input"),
    $("mv-dropdown"),
    movieAutocompleteItems,
    (val) => submitMoviespotGuess(val),
  );
  $("mv-submit").onclick = () => submitMoviespotGuess($("mv-input").value);
  $("mv-skip").onclick = () => sendWs({ action: "skip_moviespot_clue" });
  $("mv-giveup").onclick = () => sendWs({ action: "give_up" });
  $("mv-broken-btn").onclick = () => sendWs({ action: "skip_broken_trailer" });
  $("mv-broken-btn-err").onclick = () => sendWs({ action: "skip_broken_trailer" });

  // Spacebar shortcut to play/stop trailer clip when not typing in an input
  document.addEventListener("keydown", (e) => {
    if (e.code !== "Space") return;
    const tag = (document.activeElement?.tagName || "").toUpperCase();
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "BUTTON") return;
    if (roomState && roomState.game_type === "moviespot" && roomState.phase === "playing" && !roomState.moviespot?.reveal) {
      e.preventDefault();
      mvPlayer?.togglePlay();
    }
  });

  // Affichespot autocomplete
  wireAutocomplete(
    $("ms-input"),
    $("ms-dropdown"),
    movieAutocompleteItems,
    (val) => submitAfficheGuess(val),
  );
  $("ms-submit").onclick = () => submitAfficheGuess($("ms-input").value);
  $("ms-skip").onclick = () => sendWs({ action: "skip_affiche_clue" });
  $("ms-giveup").onclick = () => sendWs({ action: "give_up" });

  // Flagspot scratch-off stage & country autocomplete
  wireAutocomplete(
    $("fs-input"),
    $("fs-dropdown"),
    () => flagsCatalog.map((f) => ({
      label: f.name_fr,
      sub: f.name_en !== f.name_fr ? `${f.name_en} · ${f.region}` : f.region,
      value: f.name_fr,
      search: normalize(`${f.name_fr} ${f.name_en} ${f.code}`),
    })),
    (val) => submitFlagGuess(val),
  );
  $("fs-submit").onclick = () => submitFlagGuess($("fs-input").value);
  $("fs-giveup").onclick = () => sendWs({ action: "give_up" });

  const fsStage = $("fs-stage");
  const fsCursor = $("fs-cursor");
  const isFlagPeekable = () => {
    const fs = roomState?.flagspot;
    return Boolean(
      roomState &&
      roomState.game_type === "flagspot" &&
      roomState.phase === "playing" &&
      fs && !fs.reveal && !fs.my_solved && !fs.my_gave_up && !fs.fully_revealed
    );
  };
  const updateCursorAt = (clientX, clientY) => {
    if (!isFlagPeekable()) {
      fsCursor.classList.add("hidden");
      return;
    }
    const rect = fsStage.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    const x = clientX - rect.left;
    const y = clientY - rect.top;
    const diameter = Math.max(18, lastFlagNextRadiusNorm * 2 * rect.width);
    fsCursor.style.width = `${diameter}px`;
    fsCursor.style.height = `${diameter}px`;
    fsCursor.style.left = `${x}px`;
    fsCursor.style.top = `${y}px`;
    fsCursor.classList.remove("hidden");
  };
  fsStage.addEventListener("pointermove", (e) => {
    if (e.pointerType === "mouse") updateCursorAt(e.clientX, e.clientY);
  });
  fsStage.addEventListener("pointerleave", () => fsCursor.classList.add("hidden"));
  fsStage.addEventListener("contextmenu", (e) => e.preventDefault());
  fsStage.addEventListener("click", (e) => {
    if (!isFlagPeekable()) return;
    const rect = fsStage.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    const nx = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const ny = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));
    sendWs({ action: "flag_peek", x: nx, y: ny });
  });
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

function submitMoviespotGuess(val) {
  const clean = (val || "").trim();
  if (!clean) return;
  $("mv-input").value = "";
  sendWs({ action: "guess_moviespot", title: clean });
}

function submitAfficheGuess(val) {
  const clean = (val || "").trim();
  if (!clean) return;
  $("ms-input").value = "";
  sendWs({ action: "guess_affiche", title: clean });
}

function submitFlagGuess(val) {
  const clean = (val || "").trim();
  if (!clean) return;
  $("fs-input").value = "";
  sendWs({ action: "guess_flag", country: clean });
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
  ws.onclose = () => {
    clearInterval(timerInterval);
    mvPlayer?.stopAndHide();
    window.ExtraGames?.stopAll();
  };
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

  $("mode-select").value = state.selected_mode || state.game_type;
  $("mode-select").disabled = !isHost || state.phase === "playing";
  const showShuffleBadge = Boolean(state.shuffle_mode && state.phase !== "lobby");
  $("shuffle-badge").classList.toggle("hidden", !showShuffleBadge);
  if (showShuffleBadge) {
    $("shuffle-badge").textContent = `Shuffle · ${state.game_label || state.game_type}`;
  }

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

  const ALL_ARENAS = [
    "borderspot", "moviespot", "affichespot", "flagspot",
    "songspot", "coverspot", "colorspot", "wordspot", "factspot",
    "cluespot", "countspot", "spellspot", "rankspot", "ricochet",
    "gamedle", "animedle",
  ];
  const isLobby = state.phase === "lobby";
  $("lobby-panel").classList.toggle("hidden", !isLobby);
  ALL_ARENAS.forEach((gt) => {
    const el = $(`${gt}-panel`);
    if (el) el.classList.toggle("hidden", isLobby || state.game_type !== gt);
  });

  if (isLobby || state.game_type !== "moviespot") {
    mvPlayer?.stopAndHide();
  }
  if (isLobby) {
    window.ExtraGames?.stopAll();
  }

  if (isLobby) {
    const modeInfo = {
      shuffle: {
        title: "Mode Shuffle",
        desc: "À chaque manche, un jeu parmi les 16 et une difficulté sont tirés au hasard (sans répétition avant d'avoir fait le tour).",
      },
      borderspot: {
        title: "Borderspot",
        desc: "Tourne le globe 3D et relie le départ à l'arrivée. La difficulté monte automatiquement d'un cran à chaque manche.",
      },
      moviespot: {
        title: "Moviespot",
        desc: "Regarde un extrait de bande-annonce (1s, 3s, 6s puis 10s) et trouve le film avant les autres.",
      },
      affichespot: {
        title: "Affichespot",
        desc: "Identifie le film à partir de son affiche floutée et des indices progressifs.",
      },
      flagspot: {
        title: "Flagspot",
        desc: "Gratte le moins possible de la carte pour identifier le drapeau caché en 5 essais max.",
      },
      songspot: {
        title: "Songspot",
        desc: "Écoute un extrait audio progressif (0.1s, 0.5s, 2s, 4s, 8s, 15s) et devine le morceau avant tes potes.",
      },
      coverspot: {
        title: "Coverspot",
        desc: "Reconnais l'album à partir de sa pochette pixelisée qui se dévoile au fil des essais.",
      },
      colorspot: {
        title: "Colorspot",
        desc: "Mémorise la couleur cible pendant 4 secondes puis recrée-la au plus proche avec les curseurs.",
      },
      wordspot: {
        title: "Wordspot",
        desc: "Crack le mot secret de 5 lettres en 6 essais max avant le reste de la room.",
      },
      factspot: {
        title: "Factspot",
        desc: "5 affirmations insolites : clique vite sur FACT (Vrai) ou CAP (Faux) pour marquer un max de points.",
      },
      cluespot: {
        title: "Cluespot",
        desc: "Trouve le mot secret grâce au thermomètre de proximité sémantique (0° glacé → 100° brûlant).",
      },
      countspot: {
        title: "Countspot",
        desc: "Un bocal, une seule estimation : le joueur le plus proche du nombre exact remporte la manche.",
      },
      spellspot: {
        title: "Spellspot",
        desc: "Écoute le mot piège dicté à l'audio et écris son orthographe exacte (accents inclus) en 3 essais.",
      },
      rankspot: {
        title: "Rankspot",
        desc: "Classe 5 éléments à l'aveugle du #1 au #5 sans savoir ce qui arrive ensuite, puis comparez vos tops !",
      },
      ricochet: {
        title: "Ricochet",
        desc: "Vise les bons angles, rebondis sur les bumpers et détruis tous les blocs en un minimum de tirs.",
      },
      gamedle: {
        title: "Gamedle",
        desc: "Devine le jeu vidéo secret grâce aux colonnes comparatives (Année, Genres, Studio, Plateformes, Mode, Note) et aux flèches ▲ / ▼.",
      },
      animedle: {
        title: "Animedle",
        desc: "Reconnais l'anime secret en 6 screenshots d'épisodes max avec des indices progressifs (année, genres, studio, personnage…).",
      },
    }[state.game_type] || { title: "GSBspot", desc: "" };

    $("lobby-title").textContent = modeInfo.title;
    $("lobby-desc").textContent = modeInfo.desc;
    $("progression-preview").classList.toggle("hidden", state.game_type !== "borderspot");
    $("mv-lobby-options").classList.toggle("hidden", state.game_type !== "moviespot");
    $("fs-lobby-options").classList.toggle("hidden", state.game_type !== "flagspot");
    $("ad-lobby-options").classList.toggle("hidden", state.game_type !== "animedle");

    document.querySelectorAll(".diff-pick-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.mvDiff === (state.moviespot_difficulty_mode || "auto"));
      btn.disabled = !isHost;
    });
    document.querySelectorAll(".fs-diff-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.fsDiff === (state.flag_difficulty_mode || "auto"));
      btn.disabled = !isHost;
    });
    document.querySelectorAll(".ad-diff-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.adDiff === (state.animedle_difficulty_mode || "auto"));
      btn.disabled = !isHost;
    });

    $("btn-start-game").classList.toggle("hidden", !isHost);
    $("lobby-wait-hint").classList.toggle("hidden", isHost);
  }

  if (state.borderspot) renderBorderspot(state);
  if (state.moviespot) renderMoviespot(state);
  if (state.affichespot) renderAffichespot(state);
  if (state.flagspot) renderFlagspot(state);
  window.ExtraGames?.render(state);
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

  const shouldFly = lastGlobeRoundKey !== roundKey;
  if (shouldFly) lastGlobeRoundKey = roundKey;
  requestAnimationFrame(() => {
    globe._resize();
    globe.setRoundState(b, shouldFly);
  });
}

function renderMoviespot(state) {
  const mv = state.moviespot;
  $("mv-diff-badge").textContent = mv.difficulty_label || "Moyen";

  document.querySelectorAll("#mv-clue-steps .mv-pill").forEach((pill) => {
    const step = parseInt(pill.dataset.step, 10);
    pill.classList.toggle("active", step === mv.stage && !mv.reveal);
    pill.classList.toggle("unlocked", step <= mv.stage || mv.reveal);
  });

  const roundKey = `${state.code}_${state.round_number}_${state.round_token}`;
  mvPlayer?.setRoundState(roundKey, mv.youtube_id, mv.start_seconds, mv.allowed_sec, mv.reveal);

  $("mv-controls-bar").classList.toggle("hidden", mv.reveal);
  $("mv-broken-btn").classList.toggle("hidden", !mv.can_replace_broken);
  $("mv-broken-btn-err").classList.toggle("hidden", !mv.can_replace_broken);

  const locked = state.phase !== "playing" || mv.my_solved || mv.my_gave_up;
  $("mv-guess-controls").classList.toggle("hidden", locked);
  $("mv-extra-actions").classList.toggle("hidden", locked);

  if (mv.next_sec) {
    $("mv-skip").classList.remove("hidden");
    $("mv-skip").textContent = `Indice suivant (${mv.next_sec}s)`;
  } else {
    $("mv-skip").classList.add("hidden");
  }

  // Attempt dots (4 clues)
  const dots = $("mv-attempt-dots");
  dots.innerHTML = "";
  for (let i = 0; i < mv.max_attempts; i++) {
    const d = document.createElement("span");
    const att = mv.my_attempts[i];
    if (att) d.className = `attempt-dot ${att.correct ? "hit" : "miss"}`;
    else if (i === mv.my_attempts.length && !mv.my_solved && !mv.my_gave_up) d.className = "attempt-dot cur";
    else d.className = "attempt-dot";
    dots.appendChild(d);
  }

  const attList = $("mv-attempts-list");
  attList.innerHTML = "";
  if (!mv.my_attempts.length) {
    attList.innerHTML = `<div class="muted-sm">Clique sur Lire pour regarder l'extrait d'${mv.allowed_sec}s puis propose un titre.</div>`;
  } else {
    mv.my_attempts.forEach((a, idx) => {
      const row = document.createElement("div");
      row.className = `attempt-row ${a.correct ? "ok" : "bad"}`;
      const secTag = a.stage_sec ? `<span class="attempt-stage-tag mono">${a.stage_sec}s</span>` : "";
      row.innerHTML = `<span class="mono">${idx + 1}.</span><span>${escapeHtml(a.guess)}</span>${secTag}`;
      attList.appendChild(row);
    });
  }

  if (mv.reveal && mv.answer) {
    $("mv-reveal-card").classList.remove("hidden");
    $("mv-reveal-poster").src = mv.poster_url || "";
    $("mv-reveal-title").textContent = mv.answer.title_fr;
    const enBit = mv.answer.title_en !== mv.answer.title_fr ? ` (${mv.answer.title_en})` : "";
    const genres = (mv.answer.genres || []).join(", ");
    $("mv-reveal-meta").textContent = `${mv.answer.year}${enBit} · ${mv.answer.director} · ${mv.answer.runtime} · ${genres}`;
    $("mv-reveal-cast").textContent = mv.answer.cast ? `Casting : ${mv.answer.cast}` : "";
    $("mv-reveal-tagline").textContent = mv.answer.tagline ? `« ${mv.answer.tagline} »` : "";
  } else {
    $("mv-reveal-card").classList.add("hidden");
  }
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

function renderFlagspot(state) {
  const fs = state.flagspot;
  lastFlagNextRadiusNorm = fs.next_radius_norm || 0.0375;

  $("fs-diff-badge").textContent = fs.difficulty_label || "Facile";
  $("fs-score-badge").textContent = fs.reveal ? "Manche terminée" : `${fs.potential_score} pts potentiels`;
  $("fs-peeks-badge").textContent = fs.peeks_count === 0
    ? "1er clic gratuit"
    : `${fs.peeks_count} clic${fs.peeks_count > 1 ? "s" : ""}`;
  $("fs-pct-badge").textContent = `${Number(fs.revealed_pct || 0).toFixed(1)}% révélé`;

  // Smooth flicker-free image swap
  if (fs.flag_url && fs.flag_url !== lastFlagUrl) {
    lastFlagUrl = fs.flag_url;
    const pre = new Image();
    pre.onload = () => {
      if (lastFlagUrl === fs.flag_url) {
        $("fs-flag-img").src = fs.flag_url;
      }
    };
    pre.src = fs.flag_url;
  }

  const locked = state.phase !== "playing" || fs.my_solved || fs.my_gave_up || fs.reveal;
  $("fs-stage").classList.toggle("locked", locked || fs.fully_revealed);
  $("fs-empty-hint").classList.toggle("hidden", fs.peeks_count > 0 || locked);
  if (locked || fs.fully_revealed) {
    $("fs-cursor").classList.add("hidden");
  } else if (!$("fs-cursor").classList.contains("hidden")) {
    const rect = $("fs-stage").getBoundingClientRect();
    if (rect.width > 0) {
      const d = Math.max(18, lastFlagNextRadiusNorm * 2 * rect.width);
      $("fs-cursor").style.width = `${d}px`;
      $("fs-cursor").style.height = `${d}px`;
    }
  }

  if (locked) {
    $("fs-next-size-hint").textContent = fs.my_solved ? "Bien joué !" : "Drapeau révélé";
  } else if (fs.fully_revealed) {
    $("fs-next-size-hint").textContent = "Drapeau entièrement découvert — propose le pays !";
  } else if (fs.first_peek_free) {
    $("fs-next-size-hint").textContent = "Prochain point : rayon 24px (1er clic gratuit)";
  } else {
    $("fs-next-size-hint").textContent = `Prochain point : rayon ${fs.next_radius_px}px (plus grand à chaque clic)`;
  }

  const dots = $("fs-attempt-dots");
  dots.innerHTML = "";
  for (let i = 0; i < fs.max_attempts; i++) {
    const d = document.createElement("span");
    const att = fs.my_attempts[i];
    if (att) d.className = `attempt-dot ${att.correct ? "hit" : "miss"}`;
    else if (i === fs.my_attempts.length && !locked) d.className = "attempt-dot cur";
    else d.className = "attempt-dot";
    dots.appendChild(d);
  }

  $("fs-controls").classList.toggle("hidden", locked);

  const attList = $("fs-attempts-list");
  attList.innerHTML = "";
  if (!fs.my_attempts.length) {
    attList.innerHTML = `<div class="muted-sm">Clique sur la carte pour gratter un premier morceau, puis propose le pays.</div>`;
  } else {
    fs.my_attempts.forEach((a, idx) => {
      const row = document.createElement("div");
      row.className = `attempt-row ${a.correct ? "ok" : "bad"}`;
      row.innerHTML = `<span class="mono">${idx + 1}.</span><span>${escapeHtml(a.guess)}</span>`;
      attList.appendChild(row);
    });
  }

  if (fs.reveal && fs.answer) {
    $("fs-reveal-box").classList.remove("hidden");
    const enBit = fs.answer.name_en && fs.answer.name_en !== fs.answer.name_fr ? ` (${fs.answer.name_en})` : "";
    $("fs-reveal-title").textContent = `${fs.answer.name_fr}${enBit}`;
    const bits = [fs.answer.region, fs.answer.capital ? `Capitale : ${fs.answer.capital}` : ""].filter(Boolean);
    $("fs-reveal-meta").textContent = bits.join(" · ");
  } else {
    $("fs-reveal-box").classList.add("hidden");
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
  const hasDiffCycle = !state.shuffle_mode && (
    state.game_type === "borderspot" || state.game_type === "moviespot" ||
    state.game_type === "flagspot" || state.game_type === "animedle"
  );

  if (solvers.length) {
    const w = solvers[0];
    const timeStr = w.solve_time_ms ? ` en ${(w.solve_time_ms / 1000).toFixed(1)}s` : "";
    $("round-over-title").textContent = `${w.name} remporte la manche (+${w.round_score} pts)`;
    const nextHint = state.shuffle_mode
      ? "Prochain jeu et difficulté tirés au hasard."
      : (hasDiffCycle ? `Prochaine difficulté : ${state.next_difficulty_label}` : "Prêts pour la manche suivante ?");
    $("round-over-sub").textContent = `Trouvé${timeStr}. ${nextHint}`;
  } else {
    $("round-over-title").textContent = "Personne n'a trouvé cette manche";
    const nextHint = state.shuffle_mode
      ? "Lance la manche suivante pour un nouveau jeu au hasard."
      : (hasDiffCycle ? `Prochaine manche : ${state.next_difficulty_label}` : "Relancez directement une nouvelle manche.");
    $("round-over-sub").textContent = nextHint;
  }

  $("btn-next-round").textContent = state.shuffle_mode
    ? "Manche suivante (Aléatoire)"
    : (hasDiffCycle ? `Manche suivante (${state.next_difficulty_label})` : "Relancer une manche");
}

function renderLeaderboard(state) {
  const list = $("players-list");
  list.innerHTML = "";
  const mvStageSec = [1, 3, 6, 10];

  state.players.forEach((p, idx) => {
    const row = document.createElement("div");
    row.className = `player-row ${p.id === state.you_id ? "me" : ""} ${p.solved ? "solved" : ""}`;
    const ex = p.extra_summary || {};
    let status = "En attente";
    if (state.phase !== "lobby") {
      if (p.solved) {
        const sec = p.solve_time_ms ? `${(p.solve_time_ms / 1000).toFixed(1)}s` : "";
        if (state.game_type === "borderspot") {
          status = `Terminé · ${sec} · ${p.errors} err.`;
        } else if (state.game_type === "moviespot") {
          const clueSec = mvStageSec[Math.min(Math.max((p.clue_stage || 1) - 1, 0), 3)];
          status = `Trouvé · extrait ${clueSec}s`;
        } else if (state.game_type === "flagspot") {
          status = `Trouvé · ${Number(p.revealed_pct || 0).toFixed(1)}% révélé`;
        } else if (state.game_type === "colorspot") {
          status = `Validé · ${ex.color_accuracy != null ? ex.color_accuracy.toFixed(1) + "%" : ""}`;
        } else if (state.game_type === "factspot") {
          status = `Terminé · ${ex.fact_ok || 0}/5 exact(s)`;
        } else if (state.game_type === "countspot") {
          status = ex.count_diff != null ? `Écart ${ex.count_diff}` : "Estimation verrouillée";
        } else if (state.game_type === "rankspot") {
          status = "Top 5 verrouillé";
        } else if (state.game_type === "ricochet") {
          status = `Nettoyé · ${ex.ricochet_shots || 1} tir(s)`;
        } else if (state.game_type === "wordspot") {
          status = `Trouvé · ${ex.word_rows || 1}/6`;
        } else if (state.game_type === "cluespot" || state.game_type === "gamedle") {
          status = `Trouvé · ${p.attempts_count} essai${p.attempts_count > 1 ? "s" : ""}`;
        } else if (state.game_type === "animedle") {
          status = `Trouvé · screen ${p.clue_stage || 1}/6`;
        } else {
          status = `Trouvé · ${sec}`;
        }
      } else if (p.gave_up) {
        status = "Abandon";
      } else if (state.game_type === "borderspot") {
        status = `${p.steps_count} essai(s) · ${p.errors} err.`;
      } else if (state.game_type === "moviespot") {
        const clueSec = mvStageSec[Math.min(Math.max((p.clue_stage || 1) - 1, 0), 3)];
        status = `Indice ${clueSec}s · ${p.attempts_count}/4`;
      } else if (state.game_type === "flagspot") {
        status = `${p.peeks_count || 0} clic(s) · ${Number(p.revealed_pct || 0).toFixed(1)}% · ${p.attempts_count}/5`;
      } else if (state.game_type === "songspot") {
        status = `Palier ${p.clue_stage || 1}/6 · ${p.attempts_count} err.`;
      } else if (state.game_type === "wordspot") {
        status = `Essai ${(ex.word_rows || 0) + 1}/6`;
      } else if (state.game_type === "factspot") {
        status = `Question ${(ex.fact_done || 0) + 1}/5`;
      } else if (state.game_type === "cluespot") {
        status = `Meilleur : ${Number(ex.clue_best || 0).toFixed(1)}°`;
      } else if (state.game_type === "rankspot") {
        status = `${ex.rank_placed || 0}/5 placés`;
      } else if (state.game_type === "ricochet") {
        status = ex.ricochet_blocks_left != null
          ? `${ex.ricochet_blocks_left} blocs · ${ex.ricochet_shots || 0} tirs`
          : "En train de viser…";
      } else if (state.game_type === "colorspot" || state.game_type === "countspot") {
        status = "Réfléchit…";
      } else if (state.game_type === "spellspot") {
        status = `Essai ${p.attempts_count + 1}/3`;
      } else if (state.game_type === "gamedle") {
        status = `${p.attempts_count} essai${p.attempts_count > 1 ? "s" : ""}`;
      } else if (state.game_type === "animedle") {
        status = `Screen ${p.clue_stage || 1}/6 · ${p.attempts_count} err.`;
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
