// Moviespot — Fast pre-buffered, anti-spoiler YouTube IFrame trailer player (1s -> 3s -> 6s -> 10s)

class MoviespotPlayer {
  constructor(opts) {
    this.hostId = opts.hostId;
    this.screenEl = opts.screenEl;
    this.shieldEl = opts.shieldEl;
    this.curtainEl = opts.curtainEl;
    this.curtainTextEl = opts.curtainTextEl;
    this.curtainBtnEl = opts.curtainBtnEl;
    this.curtainBtnLabelEl = opts.curtainBtnLabelEl;
    this.playBtnEl = opts.playBtnEl;
    this.progressFillEl = opts.progressFillEl;
    this.timeLabelEl = opts.timeLabelEl;
    this.muteBtnEl = opts.muteBtnEl;
    this.volumeEl = opts.volumeEl;
    this.errorBoxEl = opts.errorBoxEl;
    this.onBroken = opts.onBroken || (() => {});

    this.player = null;
    this.apiReady = false;
    this.playerReady = false;
    this.loadingApi = false;

    this.roundKey = "";
    this.videoId = "";
    this.startSec = 35;
    this.allowedSec = 1;
    this.revealed = false;

    this.isPrebuffering = false;
    this.prebuffered = false;
    this.prebufferTimer = 0;
    this.rewindTimer = 0;

    this.isPlayingClip = false;
    this.awaitingPlayback = false;
    this.clipAnchorVideoTime = null;
    this.clipAnchorWallTime = 0;
    this.rafId = 0;
    this.hasPlayedOnce = false;
    this.hadError = false;

    const savedVol = parseInt(localStorage.getItem("gsb_mv_vol") || "80", 10);
    this.volume = Number.isFinite(savedVol) ? Math.max(0, Math.min(100, savedVol)) : 80;
    this.muted = localStorage.getItem("gsb_mv_muted") === "1";

    this._bindControls();
    // Preload YouTube IFrame API immediately on page load so round 1 starts faster
    this._ensureYouTubeApi();
  }

  _bindControls() {
    if (this.playBtnEl) {
      this.playBtnEl.onclick = () => this.togglePlay();
    }
    if (this.curtainBtnEl) {
      this.curtainBtnEl.onclick = () => this.togglePlay();
    }
    if (this.shieldEl) {
      this.shieldEl.onclick = () => this.togglePlay();
      this.shieldEl.oncontextmenu = (e) => {
        e.preventDefault();
        return false;
      };
    }
    if (this.curtainEl) {
      this.curtainEl.oncontextmenu = (e) => {
        e.preventDefault();
        return false;
      };
    }
    if (this.volumeEl) {
      this.volumeEl.value = String(this.volume);
      this.volumeEl.oninput = () => {
        this.volume = parseInt(this.volumeEl.value, 10) || 0;
        this.muted = this.volume === 0;
        localStorage.setItem("gsb_mv_vol", String(this.volume));
        localStorage.setItem("gsb_mv_muted", this.muted ? "1" : "0");
        if (!this.isPrebuffering) this._applyAudio();
        this._renderAudioUi();
      };
    }
    if (this.muteBtnEl) {
      this.muteBtnEl.onclick = () => {
        this.muted = !this.muted;
        localStorage.setItem("gsb_mv_muted", this.muted ? "1" : "0");
        if (!this.isPrebuffering) this._applyAudio();
        this._renderAudioUi();
      };
    }
    this._renderAudioUi();
  }

  _ensureYouTubeApi() {
    if (window.YT && window.YT.Player) {
      this.apiReady = true;
      this._createPlayerIfNeeded();
      return;
    }
    if (this.loadingApi) return;
    this.loadingApi = true;

    const prevCb = window.onYouTubeIframeAPIReady;
    window.onYouTubeIframeAPIReady = () => {
      if (typeof prevCb === "function") prevCb();
      this.apiReady = true;
      this._createPlayerIfNeeded();
    };

    if (!document.getElementById("yt-iframe-api-script")) {
      const tag = document.createElement("script");
      tag.id = "yt-iframe-api-script";
      tag.src = "https://www.youtube.com/iframe_api";
      tag.async = true;
      tag.onerror = () => this._handleError("Impossible de charger YouTube (connexion ou bloqueur).");
      document.head.appendChild(tag);
    }
  }

  _createPlayerIfNeeded() {
    if (this.player || !this.apiReady || !this.videoId) return;
    const host = document.getElementById(this.hostId);
    if (!host) return;

    this.player = new window.YT.Player(this.hostId, {
      videoId: this.videoId,
      playerVars: {
        autoplay: 0,
        controls: 0,
        modestbranding: 1,
        rel: 0,
        iv_load_policy: 3,
        fs: 0,
        disablekb: 1,
        playsinline: 1,
        start: this.startSec,
        origin: window.location.origin,
      },
      events: {
        onReady: () => {
          this.playerReady = true;
          if (this.awaitingPlayback) {
            this._startPlaybackNow();
          } else if (!this.revealed && this.videoId) {
            this._prebufferCurrentVideo();
          }
        },
        onStateChange: (ev) => this._onStateChange(ev.data),
        onError: () => {
          this._handleError("Ce trailer YouTube est bloqué ou indisponible dans ta région.");
        },
      },
    });
  }

  setRoundState(roundKey, videoId, startSec, allowedSec, revealed) {
    const isNewRound = roundKey !== this.roundKey || videoId !== this.videoId;
    const durationIncreased = !isNewRound && allowedSec > this.allowedSec;

    this.roundKey = roundKey;
    this.videoId = videoId;
    this.startSec = Number(startSec) || 35;
    this.allowedSec = Number(allowedSec) || 1;
    this.revealed = Boolean(revealed);

    this._ensureYouTubeApi();

    if (isNewRound) {
      this._stopLoop();
      clearTimeout(this.prebufferTimer);
      clearTimeout(this.rewindTimer);
      this.isPlayingClip = false;
      this.awaitingPlayback = false;
      this.isPrebuffering = false;
      this.prebuffered = false;
      this.hasPlayedOnce = false;
      this.hadError = false;
      this.clipAnchorVideoTime = null;
      if (this.errorBoxEl) this.errorBoxEl.classList.add("hidden");
      this._setProgress(0);

      if (this.player && this.playerReady) {
        if (this.revealed) {
          this._cueCurrentVideo();
        } else {
          this._prebufferCurrentVideo();
        }
      } else if (this.apiReady) {
        this._createPlayerIfNeeded();
      }
    } else if (durationIncreased && !this.isPlayingClip) {
      this._setProgress(0);
    }

    if (this.revealed) {
      this._stopLoop();
      clearTimeout(this.prebufferTimer);
      clearTimeout(this.rewindTimer);
      this.isPrebuffering = false;
      this.isPlayingClip = false;
      this.awaitingPlayback = false;
      this._applyAudio();
      this.screenEl?.classList.add("revealed");
      this.curtainEl?.classList.add("hidden");
    } else {
      this.screenEl?.classList.remove("revealed");
      this.curtainEl?.classList.remove("hidden");
      if (!this.isPlayingClip) {
        this.curtainEl?.classList.remove("open");
      }
    }

    this._renderPlayUi();
  }

  stopAndHide() {
    this._stopLoop();
    clearTimeout(this.prebufferTimer);
    clearTimeout(this.rewindTimer);
    this.isPrebuffering = false;
    this.isPlayingClip = false;
    this.awaitingPlayback = false;
    this.curtainEl?.classList.remove("open");
    if (this.player && this.playerReady) {
      try {
        this.player.pauseVideo();
      } catch (_) {}
    }
  }

  _cueCurrentVideo() {
    if (!this.player || !this.playerReady || !this.videoId) return;
    try {
      this.player.cueVideoById({
        videoId: this.videoId,
        startSeconds: this.startSec,
      });
    } catch (_) {}
  }

  _prebufferCurrentVideo() {
    if (!this.player || !this.playerReady || !this.videoId || this.revealed) return;
    clearTimeout(this.prebufferTimer);
    clearTimeout(this.rewindTimer);
    this.isPrebuffering = true;
    this.prebuffered = false;
    this.curtainEl?.classList.remove("open");
    this._renderPlayUi();

    try {
      // Muted pre-buffer behind the opaque curtain so clicking Play starts instantaneously
      this.player.mute();
      this.player.loadVideoById({
        videoId: this.videoId,
        startSeconds: this.startSec,
        suggestedQuality: "medium",
      });
    } catch (_) {
      this.isPrebuffering = false;
      this._cueCurrentVideo();
      this._renderPlayUi();
      return;
    }

    this.prebufferTimer = setTimeout(() => {
      if (this.isPrebuffering) {
        this.isPrebuffering = false;
        try {
          this.player.pauseVideo();
        } catch (_) {}
        this._renderPlayUi();
      }
    }, 3500);
  }

  _applyAudio() {
    if (!this.player || !this.playerReady) return;
    try {
      this.player.setVolume(this.volume);
      if (this.muted) this.player.mute();
      else this.player.unMute();
    } catch (_) {}
  }

  _renderAudioUi() {
    if (this.muteBtnEl) {
      this.muteBtnEl.classList.toggle("muted", this.muted || this.volume === 0);
      this.muteBtnEl.title = this.muted ? "Réactiver le son" : "Couper le son";
    }
  }

  _renderPlayUi() {
    if (this.revealed) return;
    const secWord = `seconde${this.allowedSec > 1 ? "s" : ""}`;
    if (this.awaitingPlayback) {
      if (this.playBtnEl) this.playBtnEl.textContent = "Chargement…";
      if (this.curtainTextEl) this.curtainTextEl.textContent = "Démarrage de l'extrait…";
      if (this.curtainBtnLabelEl) this.curtainBtnLabelEl.textContent = "Chargement…";
    } else if (this.isPlayingClip) {
      if (this.playBtnEl) this.playBtnEl.textContent = "Arrêter";
    } else {
      const verb = this.hasPlayedOnce ? "Revoir" : "Lire";
      if (this.playBtnEl) this.playBtnEl.textContent = `${verb} (${this.allowedSec}s)`;
      if (this.curtainBtnLabelEl) {
        this.curtainBtnLabelEl.textContent = `${verb} l'extrait (${this.allowedSec}s)`;
      } else if (this.curtainBtnEl) {
        this.curtainBtnEl.textContent = `${verb} l'extrait (${this.allowedSec}s)`;
      }
      if (this.curtainTextEl) {
        if (this.hasPlayedOnce) {
          this.curtainTextEl.textContent = `Extrait de ${this.allowedSec}s terminé — clique pour revoir ou propose un film`;
        } else if (this.isPrebuffering) {
          this.curtainTextEl.textContent = `Préchargement de l'extrait (${this.allowedSec} ${secWord})…`;
        } else if (this.prebuffered) {
          this.curtainTextEl.textContent = `Extrait prêt — ${this.allowedSec} ${secWord}`;
        } else {
          this.curtainTextEl.textContent = `Indice disponible : ${this.allowedSec} ${secWord}`;
        }
      }
    }
    if (!this.isPlayingClip) {
      this._setProgress(0);
    }
  }

  _setProgress(elapsedSec) {
    const clamped = Math.max(0, Math.min(this.allowedSec, elapsedSec));
    const pct = this.allowedSec > 0 ? (clamped / this.allowedSec) * 100 : 0;
    if (this.progressFillEl) {
      this.progressFillEl.style.width = `${pct.toFixed(1)}%`;
    }
    if (this.timeLabelEl) {
      this.timeLabelEl.textContent = `${clamped.toFixed(1)}s / ${this.allowedSec}s`;
    }
  }

  togglePlay() {
    if (this.revealed || this.hadError) return;
    if (this.isPlayingClip || this.awaitingPlayback) {
      this._finishClip(false);
      return;
    }

    clearTimeout(this.rewindTimer);

    // If silent pre-buffer is already running, promote it directly to live playback
    if (this.isPrebuffering) {
      clearTimeout(this.prebufferTimer);
      this.isPrebuffering = false;
      this.awaitingPlayback = true;
      this.clipAnchorVideoTime = null;
      this.clipAnchorWallTime = performance.now();
      this._renderPlayUi();
      this._applyAudio();
      try {
        this.player?.playVideo();
      } catch (_) {}
      return;
    }

    this.awaitingPlayback = true;
    this._renderPlayUi();

    if (!this.player || !this.playerReady) {
      this._ensureYouTubeApi();
      return;
    }
    this._startPlaybackNow();
  }

  _startPlaybackNow() {
    if (!this.player || !this.playerReady) return;
    this.clipAnchorVideoTime = null;
    this.clipAnchorWallTime = performance.now();
    this._applyAudio();
    try {
      const cur = typeof this.player.getCurrentTime === "function" ? this.player.getCurrentTime() : 0;
      // If already pre-buffered right at startSec, skip redundant seekTo for instant playback!
      if (!this.prebuffered || Math.abs(cur - this.startSec) > 0.45) {
        this.player.seekTo(this.startSec, true);
      }
      this.player.playVideo();
    } catch (_) {
      this._handleError("Lecture bloquée — essaie de relancer ou changer de film.");
    }
  }

  _onStateChange(state) {
    if (this.revealed) return;
    const YTState = window.YT?.PlayerState;
    if (!YTState) return;

    // Silent pre-buffer completion: pause immediately right at startSec behind the curtain
    if (this.isPrebuffering && state === YTState.PLAYING) {
      let cur = 0;
      try {
        cur = this.player.getCurrentTime();
      } catch (_) {}
      if (cur < this.startSec - 1.5) {
        try {
          this.player.seekTo(this.startSec, true);
        } catch (_) {}
        return;
      }
      clearTimeout(this.prebufferTimer);
      this.isPrebuffering = false;
      this.prebuffered = true;
      try {
        this.player.pauseVideo();
        this.player.seekTo(this.startSec, true);
      } catch (_) {}
      this._renderPlayUi();
      return;
    }

    // Guard: if YouTube resumes spontaneously (e.g. after background seekTo) while idle behind the curtain, force pause!
    if (state === YTState.PLAYING && !this.awaitingPlayback && !this.isPlayingClip && !this.isPrebuffering) {
      try {
        this.player.pauseVideo();
      } catch (_) {}
      return;
    }

    if (state === YTState.PLAYING && (this.awaitingPlayback || this.isPlayingClip)) {
      let cur = this.startSec;
      try {
        cur = this.player.getCurrentTime();
      } catch (_) {}

      if (cur < this.startSec - 1.5) {
        try {
          this.player.seekTo(this.startSec, true);
        } catch (_) {}
        return;
      }

      this.awaitingPlayback = false;
      this.isPlayingClip = true;
      this.hasPlayedOnce = true;
      this.prebuffered = true;

      if (this.clipAnchorVideoTime === null) {
        this.clipAnchorVideoTime = cur;
        this.clipAnchorWallTime = performance.now();
      }

      this._applyAudio();
      this.curtainEl?.classList.add("open");
      this._renderPlayUi();
      this._startLoop();
    } else if (state === YTState.ENDED && this.isPlayingClip) {
      this._finishClip(true);
    }
  }

  _startLoop() {
    this._stopLoop();
    const step = () => {
      if (!this.isPlayingClip || this.revealed) return;
      let cur = this.clipAnchorVideoTime ?? this.startSec;
      try {
        cur = this.player.getCurrentTime();
      } catch (_) {}

      const videoElapsed = Math.max(0, cur - (this.clipAnchorVideoTime ?? this.startSec));
      const wallElapsed = (performance.now() - this.clipAnchorWallTime) / 1000;
      const elapsed = Math.max(videoElapsed, Math.min(wallElapsed, videoElapsed + 0.25));
      this._setProgress(elapsed);

      if (videoElapsed >= this.allowedSec || wallElapsed >= this.allowedSec + 0.45) {
        this._finishClip(true);
        return;
      }
      this.rafId = requestAnimationFrame(step);
    };
    this.rafId = requestAnimationFrame(step);
  }

  _stopLoop() {
    if (this.rafId) {
      cancelAnimationFrame(this.rafId);
      this.rafId = 0;
    }
  }

  _finishClip(completed) {
    this._stopLoop();
    this.isPlayingClip = false;
    this.awaitingPlayback = false;
    this.curtainEl?.classList.remove("open");
    if (this.player && this.playerReady) {
      try {
        this.player.pauseVideo();
      } catch (_) {}
      // Silently rewind back to startSec behind the closed curtain so replay / next clue is instant!
      clearTimeout(this.rewindTimer);
      this.rewindTimer = setTimeout(() => {
        if (!this.isPlayingClip && !this.awaitingPlayback && !this.revealed && this.player && this.playerReady) {
          try {
            this.player.mute();
            this.player.seekTo(this.startSec, true);
            this.player.pauseVideo();
          } catch (_) {}
        }
      }, 90);
    }
    this._renderPlayUi();
    if (completed) {
      this._setProgress(this.allowedSec);
    }
  }

  _handleError(msg) {
    this._stopLoop();
    clearTimeout(this.prebufferTimer);
    clearTimeout(this.rewindTimer);
    this.isPrebuffering = false;
    this.isPlayingClip = false;
    this.awaitingPlayback = false;
    this.hadError = true;
    this.curtainEl?.classList.remove("open");
    if (this.curtainTextEl) this.curtainTextEl.textContent = msg;
    if (this.errorBoxEl) this.errorBoxEl.classList.remove("hidden");
  }
}

window.MoviespotPlayer = MoviespotPlayer;
