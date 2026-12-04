// GSBspot — Frontend engines for the 10 additional Allspot game modes:
// Songspot, Coverspot, Colorspot, Wordspot, Factspot, Cluespot, Countspot, Spellspot, Rankspot, Ricochet.

(function () {
  const $ = (id) => document.getElementById(id);

  let sendWsFn = () => {};
  let escapeHtmlFn = (s) => String(s || "");
  let normalizeFn = (s) => String(s || "").toLowerCase();
  let wireAcFn = () => {};
  let getStateFn = () => null;
  let songsCatalog = [];
  let albumsCatalog = [];
  let gamedleCatalog = [];
  let animesCatalog = [];

  // --- Animedle gallery state ---
  let animeRoundKey = "";
  let animeUnlockedCount = 1;
  let animeViewIdx = 0;
  let animeLastUrl = "";

  // --- Songspot audio state ---
  const songAudio = new Audio();
  songAudio.preload = "auto";
  let songRoundKey = "";
  let songAllowedSec = 0.1;
  let songRaf = 0;
  let songPlaying = false;
  let songRevealed = false;

  // --- Spellspot audio state ---
  const spellAudio = new Audio();
  spellAudio.preload = "auto";
  let spellRoundKey = "";

  // --- Colorspot state ---
  let colorRoundKey = "";
  let colorPreviewTimer = 0;
  let colorPreviewEndAt = 0;
  let colorH = 210;
  let colorS = 65;
  let colorL = 50;

  // --- Wordspot state ---
  let wordDraft = "";
  let wordRoundKey = "";

  // --- Countspot state ---
  let countDrawnKey = "";

  // --- Ricochet physics state ---
  let ricoRoundKey = "";
  let ricoRaf = 0;
  let ricoArena = null;

  function hslToRgb(h, s, l) {
    s /= 100;
    l /= 100;
    const k = (n) => (n + h / 30) % 12;
    const a = s * Math.min(l, 1 - l);
    const f = (n) => l - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1)));
    return [Math.round(255 * f(0)), Math.round(255 * f(8)), Math.round(255 * f(4))];
  }

  function rgbToHex(r, g, b) {
    return "#" + [r, g, b].map((v) => v.toString(16).padStart(2, "0")).join("").toUpperCase();
  }

  function mulberry32(seed) {
    let a = seed >>> 0;
    return function () {
      a |= 0;
      a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function stopAll() {
    // Stop Songspot audio
    cancelAnimationFrame(songRaf);
    songPlaying = false;
    try { songAudio.pause(); } catch (_) {}
    // Stop Spellspot audio
    try { spellAudio.pause(); } catch (_) {}
    // Stop Colorspot timer
    clearInterval(colorPreviewTimer);
    // Stop Ricochet animation loop
    cancelAnimationFrame(ricoRaf);
  }

  function init(ctx) {
    sendWsFn = ctx.sendWs;
    escapeHtmlFn = ctx.escapeHtml;
    normalizeFn = ctx.normalize;
    wireAcFn = ctx.wireAutocomplete;
    getStateFn = ctx.getRoomState;

    const savedVol = parseInt(localStorage.getItem("gsb_audio_vol") || "80", 10);
    const vol = Number.isFinite(savedVol) ? Math.max(0, Math.min(100, savedVol)) : 80;
    songAudio.volume = vol / 100;
    spellAudio.volume = vol / 100;
    if ($("sg-volume")) {
      $("sg-volume").value = String(vol);
      $("sg-volume").oninput = () => {
        const v = parseInt($("sg-volume").value, 10) || 0;
        songAudio.volume = v / 100;
        spellAudio.volume = v / 100;
        localStorage.setItem("gsb_audio_vol", String(v));
      };
    }

    wireSongspot();
    wireCoverspot();
    wireColorspot();
    wireWordspot();
    wireFactspot();
    wireCluespot();
    wireCountspot();
    wireSpellspot();
    wireRicochet();
    wireGamedle();
    wireAnimedle();
  }

  function setCatalogs(songs, albums, gamedle, animes) {
    songsCatalog = songs || [];
    albumsCatalog = albums || [];
    gamedleCatalog = gamedle || [];
    animesCatalog = animes || [];
  }

  // =========================================================================
  // 1. SONGSPOT
  // =========================================================================
  function wireSongspot() {
    wireAcFn(
      $("sg-input"),
      $("sg-dropdown"),
      () => songsCatalog.map((t) => ({
        label: t.title,
        sub: `${t.artist}${t.year ? " · " + t.year : ""}`,
        value: `${t.artist} ${t.title}`,
        search: normalizeFn(`${t.title} ${t.artist} ${t.album}`),
      })),
      (val) => submitSongGuess(val),
    );
    $("sg-submit").onclick = () => submitSongGuess($("sg-input").value);
    $("sg-skip").onclick = () => sendWsFn({ action: "skip_song_clue" });
    $("sg-giveup").onclick = () => sendWsFn({ action: "give_up" });
    $("sg-play-btn").onclick = () => toggleSongPlay();

    songAudio.addEventListener("ended", () => stopSongClip(true));
  }

  function submitSongGuess(val) {
    const clean = (val || "").trim();
    if (!clean) return;
    $("sg-input").value = "";
    sendWsFn({ action: "guess_song", guess: clean });
  }

  function stopSongClip(completed) {
    cancelAnimationFrame(songRaf);
    songPlaying = false;
    try { songAudio.pause(); } catch (_) {}
    $("sg-eq").classList.remove("playing");
    $("sg-play-btn").textContent = songRevealed
      ? "Écouter l'extrait complet"
      : `Écouter (${songAllowedSec}s)`;
    if (completed && !songRevealed) {
      $("sg-progress-fill").style.width = "100%";
      $("sg-time-label").textContent = `${songAllowedSec.toFixed(1)}s / ${songAllowedSec}s`;
    }
  }

  function toggleSongPlay() {
    if (songPlaying) {
      stopSongClip(false);
      return;
    }
    try {
      songAudio.currentTime = 0;
      const p = songAudio.play();
      if (p && p.catch) p.catch(() => {});
      songPlaying = true;
      $("sg-eq").classList.add("playing");
      $("sg-play-btn").textContent = "Arrêter";

      const tick = () => {
        if (!songPlaying) return;
        const cur = songAudio.currentTime || 0;
        const limit = songRevealed ? Math.min(30, songAudio.duration || 30) : songAllowedSec;
        const pct = limit > 0 ? Math.min(100, (cur / limit) * 100) : 0;
        $("sg-progress-fill").style.width = `${pct.toFixed(1)}%`;
        $("sg-time-label").textContent = `${Math.min(cur, limit).toFixed(1)}s / ${limit}s`;
        if (!songRevealed && cur >= songAllowedSec) {
          stopSongClip(true);
          return;
        }
        songRaf = requestAnimationFrame(tick);
      };
      songRaf = requestAnimationFrame(tick);
    } catch (_) {}
  }

  function renderSongspot(state) {
    const sg = state.songspot;
    const rk = `${state.code}_${state.round_number}_${state.round_token}`;
    songAllowedSec = sg.allowed_sec;
    songRevealed = Boolean(sg.reveal);

    if (rk !== songRoundKey) {
      songRoundKey = rk;
      stopSongClip(false);
      songAudio.src = sg.audio_url;
      songAudio.load();
      $("sg-progress-fill").style.width = "0%";
      $("sg-time-label").textContent = `0.0s / ${sg.allowed_sec}s`;
    } else if (!songPlaying) {
      $("sg-play-btn").textContent = songRevealed
        ? "Écouter l'extrait complet"
        : `Écouter (${sg.allowed_sec}s)`;
      $("sg-time-label").textContent = `0.0s / ${sg.allowed_sec}s`;
    }

    $("sg-diff-badge").textContent = sg.difficulty_label || "Moyen";
    document.querySelectorAll("#sg-clue-steps .mv-pill").forEach((pill) => {
      const step = parseInt(pill.dataset.step, 10);
      pill.classList.toggle("active", step === sg.stage && !sg.reveal);
      pill.classList.toggle("unlocked", step <= sg.stage || sg.reveal);
    });

    const locked = state.phase !== "playing" || sg.my_solved || sg.my_gave_up;
    $("sg-controls").classList.toggle("hidden", locked);
    $("sg-extra-actions").classList.toggle("hidden", locked);
    if (sg.next_sec) {
      $("sg-skip").classList.remove("hidden");
      $("sg-skip").textContent = `Indice suivant (${sg.next_sec}s)`;
    } else {
      $("sg-skip").classList.add("hidden");
    }

    renderAttemptDots("sg-attempt-dots", sg.max_attempts, sg.my_attempts, locked);
    renderAttemptsList("sg-attempts-list", sg.my_attempts, `Clique sur Écouter (${sg.allowed_sec}s) puis propose un titre.`);

    if (sg.reveal && sg.answer) {
      $("sg-reveal-card").classList.remove("hidden");
      $("sg-reveal-cover").src = sg.cover_url || "";
      $("sg-reveal-title").textContent = sg.answer.title;
      $("sg-reveal-meta").textContent = `${sg.answer.artist} · ${sg.answer.album} (${sg.answer.year || "?"}) · ${sg.answer.genre}`;
    } else {
      $("sg-reveal-card").classList.add("hidden");
    }
  }

  // =========================================================================
  // 2. COVERSPOT
  // =========================================================================
  function wireCoverspot() {
    wireAcFn(
      $("cv-input"),
      $("cv-dropdown"),
      () => albumsCatalog.map((a) => ({
        label: a.album,
        sub: `${a.artist}${a.year ? " · " + a.year : ""}`,
        value: `${a.artist} ${a.album}`,
        search: normalizeFn(`${a.album} ${a.artist}`),
      })),
      (val) => submitCoverGuess(val),
    );
    $("cv-submit").onclick = () => submitCoverGuess($("cv-input").value);
    $("cv-skip").onclick = () => sendWsFn({ action: "skip_cover_clue" });
    $("cv-giveup").onclick = () => sendWsFn({ action: "give_up" });
  }

  function submitCoverGuess(val) {
    const clean = (val || "").trim();
    if (!clean) return;
    $("cv-input").value = "";
    sendWsFn({ action: "guess_cover", guess: clean });
  }

  function renderCoverspot(state) {
    const cv = state.coverspot;
    $("cv-poster").src = cv.cover_url;
    $("cv-stage-badge").textContent = cv.stage === 0 ? "Révélé" : `${cv.stage} / ${cv.max_attempts}`;
    $("cv-diff-badge").textContent = cv.difficulty_label || "Moyen";

    const locked = state.phase !== "playing" || cv.my_solved || cv.my_gave_up;
    $("cv-controls").classList.toggle("hidden", locked);
    $("cv-extra-actions").classList.toggle("hidden", locked);

    const cluesWrap = $("cv-clues-list");
    cluesWrap.innerHTML = "";
    if (!cv.clues.length) {
      cluesWrap.innerHTML = `<div class="muted-sm">Débloque le palier 2 pour le premier indice textuel.</div>`;
    } else {
      cv.clues.forEach((cl) => {
        const div = document.createElement("div");
        div.className = "clue-row";
        div.innerHTML = `<div class="clue-k">${escapeHtmlFn(cl.label)}</div><div class="clue-v">${escapeHtmlFn(cl.value)}</div>`;
        cluesWrap.appendChild(div);
      });
    }

    renderAttemptDots("cv-attempt-dots", cv.max_attempts, cv.my_attempts, locked);
    renderAttemptsList("cv-attempts-list", cv.my_attempts, "Aucun essai pour l'instant.");

    if (cv.reveal && cv.answer) {
      $("cv-answer-overlay").classList.remove("hidden");
      $("cv-answer-title").textContent = cv.answer.album;
      $("cv-answer-meta").textContent = `${cv.answer.artist} · ${cv.answer.year || "?"} · ${cv.answer.genre}`;
    } else {
      $("cv-answer-overlay").classList.add("hidden");
    }
  }

  // =========================================================================
  // 3. COLORSPOT
  // =========================================================================
  function wireColorspot() {
    const updateSwatch = () => {
      colorH = parseInt($("cl-hue").value, 10) || 0;
      colorS = parseInt($("cl-sat").value, 10) || 0;
      colorL = parseInt($("cl-lig").value, 10) || 0;
      const [r, g, b] = hslToRgb(colorH, colorS, colorL);
      const hex = rgbToHex(r, g, b);
      $("cl-user-swatch").style.backgroundColor = hex;
      $("cl-user-hex").textContent = hex;
      $("cl-hue-val").textContent = `${colorH}°`;
      $("cl-sat-val").textContent = `${colorS}%`;
      $("cl-lig-val").textContent = `${colorL}%`;
      $("cl-sat").style.background = `linear-gradient(90deg, hsl(${colorH}, 0%, ${colorL}%), hsl(${colorH}, 100%, ${colorL}%))`;
      $("cl-lig").style.background = `linear-gradient(90deg, #000000, hsl(${colorH}, ${colorS}%, 50%), #ffffff)`;
    };
    ["cl-hue", "cl-sat", "cl-lig"].forEach((id) => {
      $(id).addEventListener("input", updateSwatch);
    });
    updateSwatch();

    $("cl-submit").onclick = () => {
      const [r, g, b] = hslToRgb(colorH, colorS, colorL);
      sendWsFn({ action: "submit_color", r, g, b });
    };
  }

  function renderColorspot(state) {
    const cl = state.colorspot;
    const rk = `${state.code}_${state.round_number}_${state.round_token}`;
    $("cl-name").textContent = cl.name;

    if (rk !== colorRoundKey) {
      colorRoundKey = rk;
      clearInterval(colorPreviewTimer);
      colorH = 180;
      colorS = 50;
      colorL = 50;
      $("cl-hue").value = "180";
      $("cl-sat").value = "50";
      $("cl-lig").value = "50";
      $("cl-hue").dispatchEvent(new Event("input"));

      if (!cl.reveal && cl.target_hex && cl.preview_remaining > 0) {
        colorPreviewEndAt = performance.now() + cl.preview_remaining * 1000;
        $("cl-target-swatch").style.backgroundColor = cl.target_hex;
        $("cl-target-swatch").classList.remove("masked");
        $("cl-picker-wrap").classList.add("hidden");
        $("cl-preview-banner").classList.remove("hidden");

        colorPreviewTimer = setInterval(() => {
          const left = Math.max(0, (colorPreviewEndAt - performance.now()) / 1000);
          $("cl-preview-sec").textContent = left.toFixed(1);
          if (left <= 0) {
            clearInterval(colorPreviewTimer);
            const cur = getStateFn()?.colorspot;
            if (cur && !cur.reveal) {
              $("cl-target-swatch").style.backgroundColor = "#161a24";
              $("cl-target-swatch").classList.add("masked");
              $("cl-preview-banner").classList.add("hidden");
              if (!cur.my_solved) $("cl-picker-wrap").classList.remove("hidden");
            }
          }
        }, 80);
      } else if (!cl.reveal) {
        $("cl-target-swatch").style.backgroundColor = "#161a24";
        $("cl-target-swatch").classList.add("masked");
        $("cl-preview-banner").classList.add("hidden");
        $("cl-picker-wrap").classList.toggle("hidden", cl.my_solved || cl.my_gave_up);
      }
    }

    if (cl.reveal && cl.target_hex) {
      clearInterval(colorPreviewTimer);
      $("cl-target-swatch").style.backgroundColor = cl.target_hex;
      $("cl-target-swatch").classList.remove("masked");
      $("cl-target-hex").textContent = cl.target_hex;
      $("cl-preview-banner").classList.add("hidden");
      $("cl-picker-wrap").classList.add("hidden");

      const comp = $("cl-compare-list");
      comp.classList.remove("hidden");
      comp.innerHTML = "";
      (cl.all_guesses || []).forEach((g) => {
        const row = document.createElement("div");
        row.className = "cl-compare-row";
        row.innerHTML = `
          <span class="cl-mini-swatch" style="background:${escapeHtmlFn(g.guess_hex || "#1e2433")}"></span>
          <strong>${escapeHtmlFn(g.name)}</strong>
          <span class="mono muted-sm">${escapeHtmlFn(g.guess_hex || "—")}</span>
          <span class="cl-acc mono">${g.accuracy != null ? g.accuracy.toFixed(1) + "%" : "—"} · +${g.score} pts</span>
        `;
        comp.appendChild(row);
      });
    } else {
      $("cl-target-hex").textContent = "???";
      $("cl-compare-list").classList.add("hidden");
      if (cl.my_solved || cl.my_gave_up) {
        $("cl-picker-wrap").classList.add("hidden");
      }
    }
  }

  // =========================================================================
  // 4. WORDSPOT
  // =========================================================================
  const AZERTY_ROWS = [
    ["A", "Z", "E", "R", "T", "Y", "U", "I", "O", "P"],
    ["Q", "S", "D", "F", "G", "H", "J", "K", "L", "M"],
    ["ENTER", "W", "X", "C", "V", "B", "N", "BACK"],
  ];

  function wireWordspot() {
    const kb = $("ws-keyboard");
    kb.innerHTML = "";
    AZERTY_ROWS.forEach((rowLetters) => {
      const row = document.createElement("div");
      row.className = "ws-kb-row";
      rowLetters.forEach((k) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `ws-key ${k.length > 1 ? "wide" : ""}`;
        btn.dataset.key = k;
        btn.textContent = k === "ENTER" ? "Entrer" : (k === "BACK" ? "⌫" : k);
        btn.onclick = () => handleWordKey(k);
        row.appendChild(btn);
      });
      kb.appendChild(row);
    });

    document.addEventListener("keydown", (e) => {
      const st = getStateFn();
      if (!st || st.game_type !== "wordspot" || st.phase !== "playing") return;
      const ws = st.wordspot;
      if (!ws || ws.my_solved || ws.my_gave_up) return;
      const tag = (document.activeElement?.tagName || "").toUpperCase();
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.ctrlKey || e.metaKey || e.altKey) return;

      if (e.key === "Enter") {
        e.preventDefault();
        handleWordKey("ENTER");
      } else if (e.key === "Backspace") {
        e.preventDefault();
        handleWordKey("BACK");
      } else if (/^[a-zA-Z]$/.test(e.key)) {
        e.preventDefault();
        handleWordKey(e.key.toUpperCase());
      }
    });

    $("ws-giveup").onclick = () => sendWsFn({ action: "give_up" });
  }

  function handleWordKey(k) {
    const st = getStateFn();
    if (!st || st.game_type !== "wordspot" || st.phase !== "playing") return;
    const ws = st.wordspot;
    if (!ws || ws.my_solved || ws.my_gave_up) return;

    if (k === "BACK") {
      wordDraft = wordDraft.slice(0, -1);
      renderWordGrid(ws);
    } else if (k === "ENTER") {
      if (wordDraft.length === 5) {
        const toSend = wordDraft;
        wordDraft = "";
        sendWsFn({ action: "guess_word", word: toSend });
      }
    } else if (wordDraft.length < 5 && /^[A-Z]$/.test(k)) {
      wordDraft += k;
      renderWordGrid(ws);
    }
  }

  function renderWordGrid(ws) {
    const grid = $("ws-grid");
    grid.innerHTML = "";
    const curRowIdx = ws.rows.length;
    for (let r = 0; r < ws.max_attempts; r++) {
      const rowEl = document.createElement("div");
      rowEl.className = "ws-row";
      const submitted = ws.rows[r];
      for (let c = 0; c < 5; c++) {
        const cell = document.createElement("div");
        if (submitted) {
          cell.className = `ws-cell ${submitted[c].state}`;
          cell.textContent = submitted[c].letter;
        } else if (r === curRowIdx && !ws.my_solved && !ws.my_gave_up) {
          const ch = wordDraft[c] || "";
          cell.className = `ws-cell ${ch ? "filled" : ""}`;
          cell.textContent = ch;
        } else {
          cell.className = "ws-cell";
        }
        rowEl.appendChild(cell);
      }
      grid.appendChild(rowEl);
    }
  }

  function renderWordspot(state) {
    const ws = state.wordspot;
    const rk = `${state.code}_${state.round_number}_${state.round_token}`;
    if (rk !== wordRoundKey) {
      wordRoundKey = rk;
      wordDraft = "";
    }
    renderWordGrid(ws);
    document.querySelectorAll("#ws-keyboard .ws-key").forEach((btn) => {
      const k = btn.dataset.key;
      btn.classList.remove("correct", "present", "absent");
      if (ws.key_states && ws.key_states[k]) {
        btn.classList.add(ws.key_states[k]);
      }
    });
    const locked = state.phase !== "playing" || ws.my_solved || ws.my_gave_up;
    $("ws-giveup").classList.toggle("hidden", locked);

    if (ws.reveal && ws.secret) {
      $("ws-reveal").classList.remove("hidden");
      $("ws-reveal-word").textContent = ws.secret;
    } else {
      $("ws-reveal").classList.add("hidden");
    }
  }

  // =========================================================================
  // 5. FACTSPOT
  // =========================================================================
  function wireFactspot() {
    $("fc-btn-fact").onclick = () => sendWsFn({ action: "answer_fact", choice: true });
    $("fc-btn-cap").onclick = () => sendWsFn({ action: "answer_fact", choice: false });
  }

  function renderFactspot(state) {
    const fc = state.factspot;
    $("fc-progress").textContent = `${Math.min(fc.current_index + 1, fc.total)} / ${fc.total}`;
    $("fc-score-live").textContent = `${fc.correct_count} / ${fc.my_answers.length} exact(s)`;

    if (fc.current_question && state.phase === "playing" && !fc.my_solved) {
      $("fc-card").classList.remove("hidden");
      $("fc-cat").textContent = fc.current_question.category;
      $("fc-statement").textContent = fc.current_question.statement;
    } else {
      $("fc-card").classList.add("hidden");
    }

    const hist = $("fc-history");
    hist.innerHTML = "";
    const list = fc.my_answers || [];
    if (!list.length) {
      hist.innerHTML = `<div class="muted-sm">Choisis FACT (Vrai) ou CAP (Faux) pour chaque affirmation !</div>`;
    } else {
      list.slice().reverse().forEach((a) => {
        const div = document.createElement("div");
        div.className = `fc-hist-row ${a.correct ? "ok" : "bad"}`;
        div.innerHTML = `
          <div class="fc-hist-head">
            <strong>${a.is_fact ? "FACT (Vrai)" : "CAP (Faux)"}</strong>
            <span>${a.correct ? "✓ Correct" : "✕ Raté"}</span>
          </div>
          <div class="fc-hist-stmt">${escapeHtmlFn(a.statement)}</div>
          <div class="muted-sm">${escapeHtmlFn(a.explanation)}</div>
        `;
        hist.appendChild(div);
      });
    }
  }

  // =========================================================================
  // 6. CLUESPOT
  // =========================================================================
  function wireCluespot() {
    const submit = () => {
      const val = ($("cs-input").value || "").trim();
      if (!val) return;
      $("cs-input").value = "";
      sendWsFn({ action: "guess_clue", word: val });
    };
    $("cs-submit").onclick = submit;
    $("cs-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        submit();
      }
    });
    $("cs-hint-btn").onclick = () => sendWsFn({ action: "use_clue_hint" });
    $("cs-giveup").onclick = () => sendWsFn({ action: "give_up" });
  }

  function renderCluespot(state) {
    const cs = state.cluespot;
    $("cs-cat-badge").textContent = `Thème : ${cs.category}`;
    $("cs-count-badge").textContent = `${cs.guesses_count} essai(s)`;

    const locked = state.phase !== "playing" || cs.my_solved || cs.my_gave_up;
    $("cs-controls").classList.toggle("hidden", locked);
    $("cs-extra-actions").classList.toggle("hidden", locked);
    $("cs-hint-btn").disabled = cs.hints_used >= cs.max_hints;
    $("cs-hint-btn").textContent = cs.hints_used >= cs.max_hints
      ? "Tous les indices débloqués"
      : `Indice (${cs.hints_used}/${cs.max_hints}, -120 pts)`;

    const hintsBox = $("cs-hints-list");
    hintsBox.innerHTML = "";
    const hintsToShow = cs.reveal ? (cs.all_hints || cs.hints) : cs.hints;
    hintsBox.classList.toggle("hidden", !hintsToShow.length);
    hintsToShow.forEach((h, i) => {
      const row = document.createElement("div");
      row.className = "clue-row";
      row.innerHTML = `<div class="clue-k">Indice ${i + 1}</div><div class="clue-v">${escapeHtmlFn(h)}</div>`;
      hintsBox.appendChild(row);
    });

    if (cs.last_guess) {
      $("cs-last").classList.remove("hidden");
      const w = cs.last_guess.warmth;
      $("cs-last").innerHTML = `Dernier mot : <strong>${escapeHtmlFn(cs.last_guess.word)}</strong> — <span class="mono">${w.toFixed(1)}° (${escapeHtmlFn(cs.last_guess.label)})</span>`;
    } else {
      $("cs-last").classList.add("hidden");
    }

    const list = $("cs-guesses-list");
    list.innerHTML = "";
    if (!cs.guesses.length) {
      list.innerHTML = `<div class="muted-sm">Tape n'importe quel mot pour tester sa proximité sémantique (0° glacé → 100° trouvé).</div>`;
    } else {
      cs.guesses.forEach((g) => {
        const w = Math.max(0, Math.min(100, Number(g.warmth) || 0));
        const hue = w >= 85 ? 8 : (w >= 65 ? 28 : (w >= 45 ? 45 : (w >= 25 ? 195 : 215)));
        const row = document.createElement("div");
        row.className = "cs-row";
        row.innerHTML = `
          <div class="cs-row-bar" style="width:${w.toFixed(1)}%; background:hsl(${hue}, 78%, 48%, 0.25)"></div>
          <span class="cs-word">${escapeHtmlFn(g.word)}</span>
          <span class="cs-label">${escapeHtmlFn(g.label)}</span>
          <span class="cs-temp mono">${w.toFixed(1)}°</span>
        `;
        list.appendChild(row);
      });
    }

    if (cs.reveal && cs.secret) {
      $("cs-reveal").classList.remove("hidden");
      $("cs-reveal-word").textContent = cs.secret;
    } else {
      $("cs-reveal").classList.add("hidden");
    }
  }

  // =========================================================================
  // 7. COUNTSPOT (Deterministic seeded jar packing)
  // =========================================================================
  function wireCountspot() {
    const submit = () => {
      const val = parseInt($("ct-input").value, 10);
      if (!Number.isFinite(val) || val < 1) return;
      $("ct-input").value = "";
      sendWsFn({ action: "submit_count", guess: val });
    };
    $("ct-submit").onclick = submit;
    $("ct-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        submit();
      }
    });
  }

  function drawCountJar(ct) {
    const canvas = $("ct-canvas");
    if (!canvas) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const W = 560;
    const H = 340;
    canvas.width = W * dpr;
    canvas.height = H * dpr;
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    // Background
    const bg = ctx.createRadialGradient(W / 2, H * 0.45, 20, W / 2, H * 0.5, W * 0.65);
    bg.addColorStop(0, "#151b2a");
    bg.addColorStop(1, "#090b11");
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);

    // Cup geometry (trapezoid glass jar)
    const topY = 38;
    const botY = 310;
    const topHalfW = 148;
    const botHalfW = 118;
    const cx = W / 2;

    const halfWidthAtY = (y) => {
      const t = Math.max(0, Math.min(1, (y - topY) / (botY - topY)));
      return topHalfW + (botHalfW - topHalfW) * t;
    };

    // Clip to cup interior
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(cx - topHalfW, topY);
    ctx.lineTo(cx + topHalfW, topY);
    ctx.lineTo(cx + botHalfW, botY);
    ctx.lineTo(cx - botHalfW, botY);
    ctx.closePath();
    ctx.fillStyle = "rgba(18, 25, 40, 0.72)";
    ctx.fill();
    ctx.clip();

    // Deterministic layered packing of exact render_count items
    const rng = mulberry32(ct.seed);
    const count = ct.render_count || 100;
    const baseR = count > 180 ? 11.5 : (count > 120 ? 13.5 : (count > 75 ? 16 : 19));
    const items = [];
    // Fill from bottom up in organic rows with slight jitter so items overlap realistically like a 3D cup
    const usableH = botY - topY - 26;
    const fillRatio = Math.min(0.95, 0.42 + (count / 260) * 0.52);
    const fillTopY = botY - usableH * fillRatio;

    for (let i = 0; i < count; i++) {
      // Stratified Y from bottom to fillTopY with subtle randomness for depth
      const layerT = i / Math.max(1, count - 1);
      const y = botY - baseR - layerT * (botY - baseR - fillTopY) + (rng() - 0.5) * baseR * 0.7;
      const hw = Math.max(20, halfWidthAtY(y) - baseR - 4);
      const x = cx + (rng() * 2 - 1) * hw;
      const r = baseR * (0.86 + rng() * 0.24);
      const col = ct.palette[Math.floor(rng() * ct.palette.length)];
      const rot = rng() * Math.PI * 2;
      items.push({ x, y, r, col, rot, depth: rng() });
    }
    // Sort by depth for natural overlapping
    items.sort((a, b) => a.depth - b.depth);

    items.forEach((it) => {
      ctx.save();
      ctx.translate(it.x, it.y);
      ctx.rotate(it.rot);
      if (ct.shape === "star") {
        ctx.beginPath();
        for (let p = 0; p < 10; p++) {
          const rad = p % 2 === 0 ? it.r : it.r * 0.46;
          const ang = (p * Math.PI) / 5;
          if (p === 0) ctx.moveTo(Math.cos(ang) * rad, Math.sin(ang) * rad);
          else ctx.lineTo(Math.cos(ang) * rad, Math.sin(ang) * rad);
        }
        ctx.closePath();
        ctx.fillStyle = it.col;
        ctx.fill();
        ctx.strokeStyle = "rgba(0,0,0,0.35)";
        ctx.lineWidth = 1.2;
        ctx.stroke();
      } else if (ct.shape === "gem") {
        ctx.beginPath();
        ctx.moveTo(0, -it.r);
        ctx.lineTo(it.r * 0.82, 0);
        ctx.lineTo(0, it.r);
        ctx.lineTo(-it.r * 0.82, 0);
        ctx.closePath();
        ctx.fillStyle = it.col;
        ctx.fill();
        ctx.strokeStyle = "rgba(255,255,255,0.35)";
        ctx.lineWidth = 1.2;
        ctx.stroke();
      } else if (ct.shape === "candy") {
        ctx.beginPath();
        ctx.ellipse(0, 0, it.r * 1.15, it.r * 0.72, 0, 0, Math.PI * 2);
        ctx.fillStyle = it.col;
        ctx.fill();
        ctx.strokeStyle = "rgba(0,0,0,0.32)";
        ctx.lineWidth = 1.2;
        ctx.stroke();
      } else {
        // Glossy orb / coin
        const grad = ctx.createRadialGradient(-it.r * 0.3, -it.r * 0.3, it.r * 0.12, 0, 0, it.r);
        grad.addColorStop(0, "#ffffff");
        grad.addColorStop(0.28, it.col);
        grad.addColorStop(1, "#090d16");
        ctx.beginPath();
        ctx.arc(0, 0, it.r, 0, Math.PI * 2);
        ctx.fillStyle = grad;
        ctx.fill();
        ctx.strokeStyle = "rgba(255,255,255,0.18)";
        ctx.lineWidth = 1;
        ctx.stroke();
      }
      ctx.restore();
    });

    // Glass vertical highlight
    const sheen = ctx.createLinearGradient(cx - topHalfW, 0, cx - topHalfW + 46, 0);
    sheen.addColorStop(0, "rgba(255,255,255,0.16)");
    sheen.addColorStop(1, "rgba(255,255,255,0)");
    ctx.fillStyle = sheen;
    ctx.fillRect(cx - topHalfW, topY, 46, botY - topY);
    ctx.restore();

    // Cup glass outline & rim
    ctx.beginPath();
    ctx.moveTo(cx - topHalfW, topY);
    ctx.lineTo(cx - botHalfW, botY);
    ctx.lineTo(cx + botHalfW, botY);
    ctx.lineTo(cx + topHalfW, topY);
    ctx.strokeStyle = "rgba(148, 163, 184, 0.55)";
    ctx.lineWidth = 3;
    ctx.stroke();

    ctx.beginPath();
    ctx.ellipse(cx, topY, topHalfW, 8, 0, 0, Math.PI * 2);
    ctx.strokeStyle = "rgba(203, 213, 225, 0.65)";
    ctx.lineWidth = 2.5;
    ctx.stroke();
  }

  function renderCountspot(state) {
    const ct = state.countspot;
    const rk = `${state.code}_${state.round_number}_${state.round_token}`;
    $("ct-title").textContent = ct.theme_label;
    $("ct-prompt").textContent = `Combien y a-t-il de ${ct.item_label} ? Une seule estimation !`;

    if (rk !== countDrawnKey) {
      countDrawnKey = rk;
      requestAnimationFrame(() => drawCountJar(ct));
    }

    const locked = state.phase !== "playing" || ct.my_solved || ct.my_gave_up;
    $("ct-controls").classList.toggle("hidden", locked);
    $("ct-locked-msg").classList.toggle("hidden", !ct.my_solved || ct.reveal);
    if (ct.my_guess != null) {
      $("ct-locked-msg").textContent = `Estimation verrouillée : ${ct.my_guess} ${ct.item_label}. En attente des autres joueurs…`;
    }

    if (ct.reveal && ct.target_count != null) {
      $("ct-reveal").classList.remove("hidden");
      $("ct-exact").textContent = `${ct.target_count} ${ct.item_label}`;
      const list = $("ct-results-list");
      list.innerHTML = "";
      (ct.all_guesses || []).forEach((g) => {
        const row = document.createElement("div");
        row.className = "attempt-row ok";
        const diffTxt = g.diff === 0 ? "Exact !" : `écart ${g.diff}`;
        row.innerHTML = `<strong>${escapeHtmlFn(g.name)}</strong><span>${g.guess ?? "—"} (${diffTxt})</span><span class="attempt-stage-tag mono">+${g.score} pts</span>`;
        list.appendChild(row);
      });
    } else {
      $("ct-reveal").classList.add("hidden");
    }
  }

  // =========================================================================
  // 8. SPELLSPOT
  // =========================================================================
  function wireSpellspot() {
    const playRate = (rate) => {
      try {
        spellAudio.pause();
        spellAudio.currentTime = 0;
        spellAudio.playbackRate = rate;
        const p = spellAudio.play();
        if (p && p.catch) p.catch(() => {});
      } catch (_) {}
    };
    $("sp-play-btn").onclick = () => playRate(1.0);
    $("sp-slow-btn").onclick = () => playRate(0.75);

    const submit = () => {
      const val = ($("sp-input").value || "").trim();
      if (!val) return;
      $("sp-input").value = "";
      sendWsFn({ action: "guess_spell", word: val });
    };
    $("sp-submit").onclick = submit;
    $("sp-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        submit();
      }
    });
    $("sp-giveup").onclick = () => sendWsFn({ action: "give_up" });
  }

  function renderSpellspot(state) {
    const sp = state.spellspot;
    const rk = `${state.code}_${state.round_number}_${state.round_token}`;
    if (rk !== spellRoundKey) {
      spellRoundKey = rk;
      spellAudio.src = sp.audio_url;
      spellAudio.load();
    }

    $("sp-diff-badge").textContent = sp.difficulty_label || "Moyen";
    $("sp-len-badge").textContent = `${sp.word_length} lettres`;
    $("sp-def").textContent = sp.definition;
    $("sp-example").textContent = sp.example_masked;

    const locked = state.phase !== "playing" || sp.my_solved || sp.my_gave_up;
    $("sp-controls").classList.toggle("hidden", locked);
    renderAttemptDots("sp-attempt-dots", sp.max_attempts, sp.my_attempts, locked);
    renderAttemptsList("sp-attempts-list", sp.my_attempts, "Écoute le mot puis écris son orthographe exacte (accents inclus).");

    if (sp.reveal && sp.answer) {
      $("sp-reveal").classList.remove("hidden");
      $("sp-reveal-word").textContent = sp.answer;
    } else {
      $("sp-reveal").classList.add("hidden");
    }
  }

  // =========================================================================
  // 9. RANKSPOT
  // =========================================================================
  function renderRankspot(state) {
    const rk = state.rankspot;
    $("rk-cat").textContent = rk.category_title;
    $("rk-step").textContent = `${rk.placed_count} / 5 placés`;

    if (rk.current_item && state.phase === "playing" && !rk.my_solved) {
      $("rk-current-box").classList.remove("hidden");
      $("rk-current-item").textContent = rk.current_item;
    } else {
      $("rk-current-box").classList.add("hidden");
    }

    const slotsEl = $("rk-slots");
    slotsEl.innerHTML = "";
    (rk.slots || [null, null, null, null, null]).forEach((item, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `rk-slot ${item ? "filled" : "empty"}`;
      btn.disabled = Boolean(item) || state.phase !== "playing" || rk.my_solved;
      btn.innerHTML = `<span class="rk-num mono">#${idx + 1}</span><span class="rk-val">${escapeHtmlFn(item || "Cliquer pour placer ici")}</span>`;
      btn.onclick = () => sendWsFn({ action: "place_rank", slot: idx });
      slotsEl.appendChild(btn);
    });

    const compare = $("rk-compare");
    if (rk.reveal && rk.all_rankings) {
      compare.classList.remove("hidden");
      compare.innerHTML = `<div class="section-label">Top 5 de la room</div>`;
      const grid = document.createElement("div");
      grid.className = "rk-compare-grid";
      rk.all_rankings.forEach((p) => {
        const card = document.createElement("div");
        card.className = "rk-player-card";
        const rowsHtml = (p.slots || []).map((it, i) => `<div><span class="mono">#${i + 1}</span> ${escapeHtmlFn(it || "—")}</div>`).join("");
        card.innerHTML = `
          <div class="rk-p-head"><strong>${escapeHtmlFn(p.name)}</strong><span class="mono">+${p.score} pts</span></div>
          <div class="rk-p-list">${rowsHtml}</div>
        `;
        grid.appendChild(card);
      });
      compare.appendChild(grid);
    } else {
      compare.classList.add("hidden");
    }
  }

  // =========================================================================
  // 10. RICOCHET (60 FPS angle brick-breaker)
  // =========================================================================
  function wireRicochet() {
    const canvas = $("rc-canvas");
    if (!canvas) return;

    const getPos = (e) => {
      const rect = canvas.getBoundingClientRect();
      return {
        x: ((e.clientX - rect.left) / rect.width) * (ricoArena?.w || 540),
        y: ((e.clientY - rect.top) / rect.height) * (ricoArena?.h || 440),
      };
    };

    canvas.addEventListener("pointermove", (e) => {
      if (!ricoArena || ricoArena.shooting || ricoArena.done) return;
      const p = getPos(e);
      const dx = p.x - ricoArena.launcherX;
      const dy = p.y - ricoArena.launcherY;
      if (dy < -18) {
        ricoArena.aimAngle = Math.atan2(dy, dx);
      }
    });

    canvas.addEventListener("click", (e) => {
      if (!ricoArena || ricoArena.shooting || ricoArena.done) return;
      const p = getPos(e);
      const dx = p.x - ricoArena.launcherX;
      const dy = p.y - ricoArena.launcherY;
      if (dy < -14) {
        ricoArena.aimAngle = Math.atan2(dy, dx);
        fireRicochetShot();
      }
    });

    $("rc-giveup").onclick = () => sendWsFn({ action: "give_up" });
  }

  function fireRicochetShot() {
    if (!ricoArena || ricoArena.shooting || ricoArena.done) return;
    ricoArena.shots += 1;
    ricoArena.shooting = true;
    ricoArena.balls = [];
    ricoArena.toSpawn = ricoArena.ballsPerShot;
    ricoArena.spawnTick = 0;
    ricoArena.shotAngle = ricoArena.aimAngle;
    ricoArena.nextLauncherX = null;
    $("rc-shots-badge").textContent = `${ricoArena.shots} tir(s) · Par ${ricoArena.par}`;
  }

  function startRicochetEngine(rc) {
    cancelAnimationFrame(ricoRaf);
    const canvas = $("rc-canvas");
    if (!canvas) return;
    const W = rc.arena_w || 540;
    const H = rc.arena_h || 440;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = W * dpr;
    canvas.height = H * dpr;
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    ricoArena = {
      w: W,
      h: H,
      par: rc.par_shots,
      ballsPerShot: rc.balls_per_shot || 6,
      blocks: rc.blocks.map((b) => ({ ...b })),
      bumpers: rc.bumpers.map((p) => ({ ...p })),
      launcherX: W / 2,
      launcherY: H - 22,
      aimAngle: -Math.PI / 2,
      shooting: false,
      balls: [],
      particles: [],
      toSpawn: 0,
      spawnTick: 0,
      shotAngle: -Math.PI / 2,
      nextLauncherX: null,
      shots: rc.my_shots || 0,
      done: Boolean(rc.my_solved || rc.my_gave_up || rc.reveal),
    };

    const HP_COLORS = { 1: "#3b82f6", 2: "#f59e0b", 3: "#ef4444", 4: "#8b5cf6" };

    const step = () => {
      if (!ricoArena) return;
      const a = ricoArena;

      // Spawn staggered volley
      if (a.shooting && a.toSpawn > 0) {
        a.spawnTick++;
        if (a.spawnTick >= 5) {
          a.spawnTick = 0;
          a.toSpawn--;
          const speed = 7.4;
          a.balls.push({
            x: a.launcherX,
            y: a.launcherY,
            vx: Math.cos(a.shotAngle) * speed,
            vy: Math.sin(a.shotAngle) * speed,
            r: 5.5,
            bounces: 0,
          });
        }
      }

      // Physics substeps (2x for crisp collisions)
      for (let sub = 0; sub < 2; sub++) {
        for (let i = a.balls.length - 1; i >= 0; i--) {
          const b = a.balls[i];
          b.x += b.vx * 0.5;
          b.y += b.vy * 0.5;

          // Walls
          if (b.x - b.r < 0) { b.x = b.r; b.vx = Math.abs(b.vx); b.bounces++; }
          if (b.x + b.r > a.w) { b.x = a.w - b.r; b.vx = -Math.abs(b.vx); b.bounces++; }
          if (b.y - b.r < 0) { b.y = b.r; b.vy = Math.abs(b.vy); b.bounces++; }

          // Bottom return
          if (b.y > a.h + 10 || b.bounces > 80) {
            if (a.nextLauncherX === null) {
              a.nextLauncherX = Math.max(36, Math.min(a.w - 36, b.x));
            }
            a.balls.splice(i, 1);
            continue;
          }

          // Circular bumpers
          for (const bm of a.bumpers) {
            const dx = b.x - bm.x;
            const dy = b.y - bm.y;
            const dist = Math.hypot(dx, dy);
            const minD = b.r + bm.r;
            if (dist > 0.001 && dist < minD) {
              const nx = dx / dist;
              const ny = dy / dist;
              const dot = b.vx * nx + b.vy * ny;
              b.vx -= 2 * dot * nx;
              b.vy -= 2 * dot * ny;
              // Slight downward nudge if almost horizontal to avoid infinite loops
              if (Math.abs(b.vy) < 0.6) b.vy += 0.5;
              b.x = bm.x + nx * (minD + 0.5);
              b.y = bm.y + ny * (minD + 0.5);
              b.bounces++;
            }
          }

          // Blocks AABB collision
          for (let j = a.blocks.length - 1; j >= 0; j--) {
            const bl = a.blocks[j];
            const closestX = Math.max(bl.x, Math.min(b.x, bl.x + bl.w));
            const closestY = Math.max(bl.y, Math.min(b.y, bl.y + bl.h));
            const dx = b.x - closestX;
            const dy = b.y - closestY;
            if (dx * dx + dy * dy <= b.r * b.r) {
              if (Math.abs(dx) > Math.abs(dy)) b.vx = -b.vx;
              else b.vy = -b.vy;
              bl.hp -= 1;
              b.bounces++;
              for (let k = 0; k < 4; k++) {
                a.particles.push({
                  x: closestX, y: closestY,
                  vx: (Math.random() - 0.5) * 4, vy: (Math.random() - 0.5) * 4,
                  life: 16, col: bl.color,
                });
              }
              if (bl.hp <= 0) {
                a.blocks.splice(j, 1);
              } else {
                bl.color = HP_COLORS[bl.hp] || "#3b82f6";
              }
              break;
            }
          }
        }
      }

      // Check shot end or clear
      if (a.shooting && a.blocks.length === 0 && !a.done) {
        a.done = true;
        a.shooting = false;
        a.balls = [];
        $("rc-left-badge").textContent = "0 blocs restants";
        sendWsFn({ action: "finish_ricochet", shots: a.shots });
      } else if (a.shooting && a.toSpawn === 0 && a.balls.length === 0) {
        a.shooting = false;
        if (a.nextLauncherX !== null) a.launcherX = a.nextLauncherX;
        $("rc-left-badge").textContent = `${a.blocks.length} bloc(s) restant(s)`;
        sendWsFn({ action: "ricochet_progress", shots: a.shots, blocks_left: a.blocks.length });
      }

      // Render frame
      ctx.fillStyle = "#080b12";
      ctx.fillRect(0, 0, a.w, a.h);

      // Subtle arena grid
      ctx.strokeStyle = "rgba(255,255,255,0.03)";
      ctx.lineWidth = 1;
      for (let gx = 45; gx < a.w; gx += 45) {
        ctx.beginPath(); ctx.moveTo(gx, 0); ctx.lineTo(gx, a.h); ctx.stroke();
      }
      for (let gy = 45; gy < a.h; gy += 45) {
        ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(a.w, gy); ctx.stroke();
      }

      // Blocks
      for (const bl of a.blocks) {
        ctx.fillStyle = bl.color;
        ctx.beginPath();
        ctx.roundRect(bl.x, bl.y, bl.w, bl.h, 6);
        ctx.fill();
        ctx.strokeStyle = "rgba(255,255,255,0.22)";
        ctx.lineWidth = 1;
        ctx.stroke();
        ctx.fillStyle = "#ffffff";
        ctx.font = "700 13px 'JetBrains Mono', monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(String(bl.hp), bl.x + bl.w / 2, bl.y + bl.h / 2 + 1);
      }

      // Bumpers
      for (const bm of a.bumpers) {
        ctx.beginPath();
        ctx.arc(bm.x, bm.y, bm.r, 0, Math.PI * 2);
        ctx.fillStyle = "#1e293b";
        ctx.fill();
        ctx.strokeStyle = "#94a3b8";
        ctx.lineWidth = 2.5;
        ctx.stroke();
      }

      // Aiming ray with 1st wall bounce preview
      if (!a.shooting && !a.done) {
        ctx.save();
        ctx.setLineDash([6, 6]);
        ctx.strokeStyle = "rgba(147, 197, 253, 0.72)";
        ctx.lineWidth = 2;
        ctx.beginPath();
        let rx = a.launcherX;
        let ry = a.launcherY;
        let rvx = Math.cos(a.aimAngle);
        let rvy = Math.sin(a.aimAngle);
        ctx.moveTo(rx, ry);
        let totalLen = 0;
        let bounces = 0;
        while (totalLen < 340 && bounces < 2) {
          rx += rvx * 6;
          ry += rvy * 6;
          totalLen += 6;
          if (rx <= 6 || rx >= a.w - 6) {
            ctx.lineTo(rx, ry);
            rvx = -rvx;
            bounces++;
          } else if (ry <= 6) {
            ctx.lineTo(rx, ry);
            rvy = -rvy;
            bounces++;
          }
        }
        ctx.lineTo(rx, ry);
        ctx.stroke();
        ctx.restore();
      }

      // Launcher dot
      ctx.beginPath();
      ctx.arc(a.launcherX, a.launcherY, 9, 0, Math.PI * 2);
      ctx.fillStyle = "#3b82f6";
      ctx.fill();
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 2;
      ctx.stroke();

      // Balls
      for (const b of a.balls) {
        ctx.beginPath();
        ctx.arc(b.x, b.y, b.r, 0, Math.PI * 2);
        ctx.fillStyle = "#e0f2fe";
        ctx.fill();
      }

      // Particles
      for (let i = a.particles.length - 1; i >= 0; i--) {
        const pt = a.particles[i];
        pt.x += pt.vx;
        pt.y += pt.vy;
        pt.life--;
        ctx.globalAlpha = Math.max(0, pt.life / 16);
        ctx.fillStyle = pt.col;
        ctx.fillRect(pt.x - 2, pt.y - 2, 4, 4);
        ctx.globalAlpha = 1;
        if (pt.life <= 0) a.particles.splice(i, 1);
      }

      ricoRaf = requestAnimationFrame(step);
    };
    ricoRaf = requestAnimationFrame(step);
  }

  function renderRicochet(state) {
    const rc = state.ricochet;
    const rk = `${state.code}_${state.round_number}_${state.round_token}`;
    $("rc-level-badge").textContent = rc.level_name;
    $("rc-shots-badge").textContent = `${rc.my_shots} tir(s) · Par ${rc.par_shots}`;
    $("rc-left-badge").textContent = `${rc.my_blocks_left} bloc(s) restant(s)`;

    const locked = state.phase !== "playing" || rc.my_solved || rc.my_gave_up;
    $("rc-giveup").classList.toggle("hidden", locked);

    if (rk !== ricoRoundKey) {
      ricoRoundKey = rk;
      startRicochetEngine(rc);
    } else if (ricoArena && locked) {
      ricoArena.done = true;
    }
  }

  // --- Shared small helpers ---
  function renderAttemptDots(elId, maxAttempts, attempts, locked) {
    const dots = $(elId);
    if (!dots) return;
    dots.innerHTML = "";
    for (let i = 0; i < maxAttempts; i++) {
      const d = document.createElement("span");
      const att = attempts[i];
      if (att) d.className = `attempt-dot ${att.correct ? "hit" : "miss"}`;
      else if (i === attempts.length && !locked) d.className = "attempt-dot cur";
      else d.className = "attempt-dot";
      dots.appendChild(d);
    }
  }

  function renderAttemptsList(elId, attempts, emptyText) {
    const wrap = $(elId);
    if (!wrap) return;
    wrap.innerHTML = "";
    if (!attempts || !attempts.length) {
      wrap.innerHTML = `<div class="muted-sm">${escapeHtmlFn(emptyText)}</div>`;
      return;
    }
    attempts.forEach((a, idx) => {
      const row = document.createElement("div");
      row.className = `attempt-row ${a.correct ? "ok" : "bad"}`;
      const secTag = a.stage_sec != null ? `<span class="attempt-stage-tag mono">${a.stage_sec}s</span>` : "";
      row.innerHTML = `<span class="mono">${idx + 1}.</span><span>${escapeHtmlFn(a.guess)}</span>${secTag}`;
      wrap.appendChild(row);
    });
  }

  // =========================================================================
  // 11. GAMEDLE (Video Game -dle comparative grid)
  // =========================================================================
  function wireGamedle() {
    wireAcFn(
      $("gd-input"),
      $("gd-dropdown"),
      () => {
        const guessed = new Set(getStateFn()?.gamedle?.guessed_ids || []);
        return gamedleCatalog
          .filter((g) => !guessed.has(g.id))
          .map((g) => ({
            label: g.title,
            sub: "",
            value: g.title,
            search: normalizeFn([g.title, ...(g.aliases || [])].join(" ")),
          }));
      },
      (val) => submitGamedleGuess(val),
    );
    $("gd-submit").onclick = () => submitGamedleGuess($("gd-input").value);
    $("gd-giveup").onclick = () => sendWsFn({ action: "give_up" });
  }

  function submitGamedleGuess(val) {
    const clean = (val || "").trim();
    if (!clean) return;
    $("gd-input").value = "";
    sendWsFn({ action: "guess_gamedle", title: clean });
  }

  function renderGamedle(state) {
    const gd = state.gamedle;
    const locked = state.phase !== "playing" || gd.my_solved || gd.my_gave_up;
    const att = gd.attempts_count || 0;

    $("gd-attempts-badge").textContent = `${att} essai${att > 1 ? "s" : ""}`;
    if (gd.reveal || gd.next_hint_at == null) {
      $("gd-hint-progress").textContent = "Tous les indices débloqués";
    } else {
      const rem = Math.max(1, gd.next_hint_at - att);
      const which = gd.next_hint_at === 4 ? "Indice 1 (pays)" : "Indice 2 (description)";
      $("gd-hint-progress").textContent = `${which} dans ${rem} essai${rem > 1 ? "s" : ""}`;
    }

    $("gd-controls").classList.toggle("hidden", locked);

    const hintsBox = $("gd-hints-box");
    hintsBox.innerHTML = "";
    const hints = gd.hints || [];
    hintsBox.classList.toggle("hidden", !hints.length);
    hints.forEach((h) => {
      const row = document.createElement("div");
      row.className = "clue-row";
      row.innerHTML = `<div class="clue-k">${escapeHtmlFn(h.label)}</div><div class="clue-v">${escapeHtmlFn(h.value)}</div>`;
      hintsBox.appendChild(row);
    });

    if (gd.reveal && gd.answer) {
      const ans = gd.answer;
      $("gd-reveal").classList.remove("hidden");
      $("gd-reveal-title").textContent = ans.title;
      const genres = (ans.genres || []).join(", ");
      const plats = (ans.platforms || []).join(", ");
      $("gd-reveal-meta").textContent = `${ans.year} · ${ans.studio} (${ans.country}) · ${genres} · ${plats} · ${ans.mode} · Note ${ans.metacritic}`;
      $("gd-reveal-clue").textContent = ans.clue || "";
    } else {
      $("gd-reveal").classList.add("hidden");
    }

    const grid = $("gd-grid");
    grid.innerHTML = "";

    const headRow = document.createElement("div");
    headRow.className = "gd-row gd-head-row";
    headRow.innerHTML = `<div class="gd-head-cell gd-head-title">Jeu</div>` +
      (gd.columns || []).map((col) => `<div class="gd-head-cell">${escapeHtmlFn(col.label)}</div>`).join("");
    grid.appendChild(headRow);

    const rows = gd.rows || [];
    if (!rows.length) {
      const empty = document.createElement("div");
      empty.className = "gd-empty";
      empty.textContent = "Propose un premier jeu vidéo pour révéler les indices par colonne (Année, Genres, Studio, Plateformes, Mode, Note).";
      grid.appendChild(empty);
      return;
    }

    rows.forEach((r) => {
      const rowEl = document.createElement("div");
      rowEl.className = "gd-row";
      const titleCls = r.correct ? "gd-cell gd-title-cell exact" : "gd-cell gd-title-cell";
      let html = `<div class="${titleCls}">${escapeHtmlFn(r.title)}</div>`;
      (r.cells || []).forEach((cell) => {
        const stCls = cell.state === "exact" ? "exact" : (cell.state === "partial" ? "partial" : "miss");
        const arrowHtml = cell.arrow === "up"
          ? `<span class="gd-arrow">▲</span>`
          : (cell.arrow === "down" ? `<span class="gd-arrow">▼</span>` : "");
        html += `<div class="gd-cell ${stCls}"><span>${escapeHtmlFn(cell.display)}</span>${arrowHtml}</div>`;
      });
      rowEl.innerHTML = html;
      grid.appendChild(rowEl);
    });
  }

  // =========================================================================
  // 12. ANIMEDLE (Anime Screenshots + Progressive Clues)
  // =========================================================================
  function wireAnimedle() {
    wireAcFn(
      $("ad-input"),
      $("ad-dropdown"),
      () => animesCatalog.map((a) => ({
        label: a.title,
        sub: a.title_romaji && a.title_romaji.toLowerCase() !== a.title.toLowerCase() ? a.title_romaji : "",
        value: a.title,
        search: normalizeFn([a.title, a.title_romaji || "", ...(a.aliases || [])].join(" ")),
      })),
      (val) => submitAnimedleGuess(val),
    );
    $("ad-submit").onclick = () => submitAnimedleGuess($("ad-input").value);
    $("ad-skip").onclick = () => sendWsFn({ action: "skip_animedle_clue" });
    $("ad-giveup").onclick = () => sendWsFn({ action: "give_up" });

    document.querySelectorAll("#ad-stage-pills .ad-pill").forEach((pill) => {
      pill.onclick = () => {
        const slot = parseInt(pill.dataset.slot, 10) || 1;
        setAnimedleViewIndex(slot - 1);
      };
    });
    $("ad-prev-btn").onclick = () => setAnimedleViewIndex(animeViewIdx - 1);
    $("ad-next-btn").onclick = () => setAnimedleViewIndex(animeViewIdx + 1);

    document.addEventListener("keydown", (e) => {
      const st = getStateFn();
      if (!st || st.game_type !== "animedle" || !st.animedle) return;
      const tag = (document.activeElement?.tagName || "").toUpperCase();
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.key === "ArrowLeft") {
        e.preventDefault();
        setAnimedleViewIndex(animeViewIdx - 1);
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        setAnimedleViewIndex(animeViewIdx + 1);
      }
    });
  }

  function submitAnimedleGuess(val) {
    const clean = (val || "").trim();
    if (!clean) return;
    $("ad-input").value = "";
    sendWsFn({ action: "guess_animedle", title: clean });
  }

  function setAnimedleViewIndex(idx) {
    const ad = getStateFn()?.animedle;
    if (!ad || !ad.still_urls || !ad.still_urls.length) return;
    const maxIdx = ad.still_urls.length - 1;
    animeViewIdx = Math.max(0, Math.min(maxIdx, idx));
    updateAnimedleGallery(ad);
  }

  function updateAnimedleGallery(ad) {
    const urls = ad.still_urls || [];
    const totalUnlocked = urls.length;
    if (!totalUnlocked) return;
    if (animeViewIdx >= totalUnlocked) animeViewIdx = totalUnlocked - 1;
    if (animeViewIdx < 0) animeViewIdx = 0;

    const targetUrl = urls[animeViewIdx];
    if (targetUrl && targetUrl !== animeLastUrl) {
      animeLastUrl = targetUrl;
      const pre = new Image();
      pre.onload = () => {
        if (animeLastUrl === targetUrl) {
          $("ad-still-img").src = targetUrl;
        }
      };
      pre.src = targetUrl;
    }

    $("ad-still-counter").textContent = `Screen ${animeViewIdx + 1} / ${ad.max_attempts}`;
    $("ad-prev-btn").classList.toggle("hidden", totalUnlocked <= 1 || animeViewIdx <= 0);
    $("ad-next-btn").classList.toggle("hidden", totalUnlocked <= 1 || animeViewIdx >= totalUnlocked - 1);

    document.querySelectorAll("#ad-stage-pills .ad-pill").forEach((pill) => {
      const slot = parseInt(pill.dataset.slot, 10) || 1;
      const unlocked = slot <= totalUnlocked;
      pill.disabled = !unlocked;
      pill.classList.toggle("unlocked", unlocked);
      pill.classList.toggle("active", unlocked && slot === animeViewIdx + 1);
    });
  }

  function renderAnimedle(state) {
    const ad = state.animedle;
    const rk = `${state.code}_${state.round_number}_${state.round_token}`;
    if (rk !== animeRoundKey) {
      animeRoundKey = rk;
      animeUnlockedCount = ad.unlocked_count || 1;
      animeViewIdx = 0;
      animeLastUrl = "";
    } else if ((ad.unlocked_count || 1) > animeUnlockedCount) {
      // Automatically jump to the newly unlocked screenshot (unless jumping straight to full reveal)
      if (!ad.reveal) {
        animeViewIdx = (ad.unlocked_count || 1) - 1;
      }
      animeUnlockedCount = ad.unlocked_count || 1;
    }

    $("ad-diff-badge").textContent = ad.difficulty_label || "Facile";
    updateAnimedleGallery(ad);

    const locked = state.phase !== "playing" || ad.my_solved || ad.my_gave_up;
    $("ad-controls").classList.toggle("hidden", locked);
    $("ad-extra-actions").classList.toggle("hidden", locked);
    if (!locked) {
      if (ad.stage < ad.max_attempts) {
        $("ad-skip").classList.remove("hidden");
        $("ad-skip").textContent = `Screen suivant (${ad.stage + 1}/${ad.max_attempts})`;
      } else {
        $("ad-skip").classList.add("hidden");
      }
    }

    const cluesWrap = $("ad-clues-list");
    cluesWrap.innerHTML = "";
    if (!ad.clues || !ad.clues.length) {
      cluesWrap.innerHTML = `<div class="muted-sm">Débloque le screen 2 pour le premier indice textuel (année, genres, studio…).</div>`;
    } else {
      ad.clues.forEach((cl) => {
        const div = document.createElement("div");
        div.className = "clue-row";
        div.innerHTML = `<div class="clue-k">${escapeHtmlFn(cl.label)}</div><div class="clue-v">${escapeHtmlFn(cl.value)}</div>`;
        cluesWrap.appendChild(div);
      });
    }

    renderAttemptDots("ad-attempt-dots", ad.max_attempts, ad.my_attempts, locked);
    renderAttemptsList("ad-attempts-list", ad.my_attempts, "Observe le screenshot et propose un anime, ou passe au screen suivant.");

    if (ad.reveal && ad.answer) {
      const ans = ad.answer;
      $("ad-reveal-card").classList.remove("hidden");
      $("ad-reveal-cover").src = ad.cover_url || "";
      $("ad-reveal-title").textContent = ans.title;
      const romBit = ans.title_romaji && ans.title_romaji.toLowerCase() !== ans.title.toLowerCase()
        ? `${ans.title_romaji} · `
        : "";
      const genres = (ans.genres || []).join(", ");
      const epBit = ans.episodes ? `${ans.episodes} ép.` : "";
      const scBit = ans.score ? `Note ${ans.score}/100` : "";
      $("ad-reveal-meta").textContent = [romBit + (ans.year || "?"), epBit, ans.studio, genres, scBit].filter(Boolean).join(" · ");
      $("ad-reveal-char").textContent = ans.main_character ? `Personnage principal : ${ans.main_character}` : "";
    } else {
      $("ad-reveal-card").classList.add("hidden");
    }
  }

  function render(state) {
    if (state.songspot) renderSongspot(state);
    if (state.coverspot) renderCoverspot(state);
    if (state.colorspot) renderColorspot(state);
    if (state.wordspot) renderWordspot(state);
    if (state.factspot) renderFactspot(state);
    if (state.cluespot) renderCluespot(state);
    if (state.countspot) renderCountspot(state);
    if (state.spellspot) renderSpellspot(state);
    if (state.rankspot) renderRankspot(state);
    if (state.ricochet) renderRicochet(state);
    if (state.gamedle) renderGamedle(state);
    if (state.animedle) renderAnimedle(state);
  }

  window.ExtraGames = { init, setCatalogs, render, stopAll };
})();
