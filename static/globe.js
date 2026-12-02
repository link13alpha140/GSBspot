/**
 * Borderspot 3D Orthographic Globe (Canvas HiDPI, zero external dependencies).
 * - Smooth 3D spherical rotation (drag mouse/touch) + zoom (wheel / pinch / buttons).
 * - NO hover names, NO clickable countries — pure geography skill!
 * - Horizon-clipped polygon rendering + automatic smooth camera flight to Start->Finish midpoint.
 */
class BorderspotGlobe {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.features = []; // [{ iso3, rings: [ [[lonRad, latRad], ...] ], center: [lonDeg, latDeg] }]
    this.centerByIso3 = {};

    // Camera state (degrees)
    this.rotLon = 12;
    this.rotLat = 44;
    this.zoom = 1.45;
    this.minZoom = 0.95;
    this.maxZoom = 7.5;

    // Animation target
    this.animTarget = null;
    this.rafId = null;

    // Game visual state
    this.startIso3 = null;
    this.endIso3 = null;
    this.statusByIso3 = {}; // iso3 -> "tick" | "wave" | "cross"
    this.optimalIso3 = new Set();
    this.pins = []; // [{ lon, lat, color }]

    // Pointer drag / pinch state
    this.pointers = new Map();
    this.isDragging = false;
    this.lastDrag = { x: 0, y: 0 };
    this.lastPinchDist = null;

    this._bindEvents();
    this._resize();
    window.addEventListener("resize", () => this._resize());
  }

  loadGeoJson(geoJson) {
    if (!geoJson || !geoJson.features) return;
    const DEG = Math.PI / 180;
    this.features = [];
    this.centerByIso3 = {};

    for (const feat of geoJson.features) {
      const iso3 = feat.id || feat.properties?.ISO_A3 || "";
      const geom = feat.geometry;
      if (!geom) continue;
      const polys = geom.type === "Polygon" ? [geom.coordinates] : geom.type === "MultiPolygon" ? geom.coordinates : [];
      const rings = [];
      let bestRing = null;
      let bestLen = 0;

      for (const poly of polys) {
        if (!poly[0] || poly[0].length < 3) continue;
        const ring = poly[0].map(([lon, lat]) => [lon * DEG, lat * DEG]);
        rings.push(ring);
        if (poly[0].length > bestLen) {
          bestLen = poly[0].length;
          bestRing = poly[0];
        }
      }
      if (!rings.length) continue;

      // Approximate representative centroid from largest polygon ring
      let sumLon = 0, sumLat = 0;
      for (const [lon, lat] of bestRing) {
        sumLon += lon;
        sumLat += lat;
      }
      const center = [sumLon / bestRing.length, sumLat / bestRing.length];
      this.centerByIso3[iso3] = center;
      this.features.push({ iso3, rings, center });
    }
    this.render();
  }

  setRoundState(borderData, flyToTarget = false) {
    this.startIso3 = borderData.start.iso3;
    this.endIso3 = borderData.end.iso3;
    this.statusByIso3 = {};
    this.pins = [];

    (borderData.my_visited || []).forEach((c) => {
      this.statusByIso3[c.iso3] = c.status || "tick";
      if (c.pin) {
        const color = c.status === "tick" ? "#22c55e" : c.status === "wave" ? "#f59e0b" : "#ef4444";
        this.pins.push({ lon: c.pin[0], lat: c.pin[1], color });
      }
    });

    this.optimalIso3 = new Set((borderData.optimal_path || []).map((c) => c.iso3));

    if (flyToTarget) {
      this.focusEndpoints();
    } else {
      this.render();
    }
  }

  focusEndpoints() {
    const c1 = this.centerByIso3[this.startIso3];
    const c2 = this.centerByIso3[this.endIso3];
    if (!c1 || !c2) {
      this.animateTo(12, 42, 1.3);
      return;
    }
    // Spherical midpoint on unit sphere
    const D = Math.PI / 180;
    const toVec = ([lon, lat]) => [
      Math.cos(lat * D) * Math.cos(lon * D),
      Math.cos(lat * D) * Math.sin(lon * D),
      Math.sin(lat * D),
    ];
    const v1 = toVec(c1);
    const v2 = toVec(c2);
    const mx = v1[0] + v2[0];
    const my = v1[1] + v2[1];
    const mz = v1[2] + v2[2];
    const mag = Math.hypot(mx, my, mz) || 1;
    const midLat = Math.asin(Math.max(-1, Math.min(1, mz / mag))) / D;
    const midLon = Math.atan2(my, mx) / D;

    // Angular separation determines ideal zoom
    const dot = Math.max(-1, Math.min(1, v1[0] * v2[0] + v1[1] * v2[1] + v1[2] * v2[2]));
    const sepDeg = Math.acos(dot) / D;
    const targetZoom = Math.max(1.15, Math.min(3.4, 72 / Math.max(18, sepDeg)));
    this.animateTo(midLon, midLat, targetZoom);
  }

  animateTo(targetLon, targetLat, targetZoom) {
    this.animTarget = {
      lon: targetLon,
      lat: Math.max(-75, Math.min(75, targetLat)),
      zoom: Math.max(this.minZoom, Math.min(this.maxZoom, targetZoom)),
    };
    if (!this.rafId) {
      const step = () => {
        if (!this.animTarget) {
          this.rafId = null;
          return;
        }
        // Shortest longitudinal delta across +/-180
        let dLon = this.animTarget.lon - this.rotLon;
        while (dLon > 180) dLon -= 360;
        while (dLon < -180) dLon += 360;
        const dLat = this.animTarget.lat - this.rotLat;
        const dZoom = this.animTarget.zoom - this.zoom;

        this.rotLon = this._wrapLon(this.rotLon + dLon * 0.16);
        this.rotLat += dLat * 0.16;
        this.zoom += dZoom * 0.16;
        this.render();

        if (Math.abs(dLon) < 0.15 && Math.abs(dLat) < 0.15 && Math.abs(dZoom) < 0.01) {
          this.rotLon = this._wrapLon(this.animTarget.lon);
          this.rotLat = this.animTarget.lat;
          this.zoom = this.animTarget.zoom;
          this.animTarget = null;
          this.rafId = null;
          this.render();
        } else {
          this.rafId = requestAnimationFrame(step);
        }
      };
      this.rafId = requestAnimationFrame(step);
    }
  }

  zoomBy(factor) {
    this.animTarget = null;
    this.zoom = Math.max(this.minZoom, Math.min(this.maxZoom, this.zoom * factor));
    this.render();
  }

  _wrapLon(lon) {
    let v = lon;
    while (v > 180) v -= 360;
    while (v < -180) v += 360;
    return v;
  }

  _resize() {
    const rect = this.canvas.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.canvas.width = Math.round(rect.width * dpr);
    this.canvas.height = Math.round(rect.height * dpr);
    this.width = rect.width;
    this.height = rect.height;
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this.render();
  }

  _bindEvents() {
    this.canvas.addEventListener("wheel", (e) => {
      e.preventDefault();
      this.zoomBy(e.deltaY > 0 ? 0.86 : 1.16);
    }, { passive: false });

    this.canvas.addEventListener("pointerdown", (e) => {
      this.animTarget = null;
      this.canvas.setPointerCapture(e.pointerId);
      this.pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (this.pointers.size === 1) {
        this.isDragging = true;
        this.lastDrag = { x: e.clientX, y: e.clientY };
        this.canvas.classList.add("dragging");
      } else if (this.pointers.size === 2) {
        this.isDragging = false;
        this.lastPinchDist = this._pinchDistance();
      }
    });

    this.canvas.addEventListener("pointermove", (e) => {
      if (!this.pointers.has(e.pointerId)) return;
      this.pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });

      if (this.pointers.size === 2) {
        const dist = this._pinchDistance();
        if (this.lastPinchDist && dist > 10) {
          this.zoomBy(dist / this.lastPinchDist);
        }
        this.lastPinchDist = dist;
        return;
      }

      if (!this.isDragging) return;
      const dx = e.clientX - this.lastDrag.x;
      const dy = e.clientY - this.lastDrag.y;
      this.lastDrag = { x: e.clientX, y: e.clientY };

      const sensitivity = 0.28 / Math.sqrt(this.zoom);
      this.rotLon = this._wrapLon(this.rotLon - dx * sensitivity);
      this.rotLat = Math.max(-80, Math.min(80, this.rotLat + dy * sensitivity));
      this.render();
    });

    const endPtr = (e) => {
      this.pointers.delete(e.pointerId);
      if (this.pointers.size < 2) this.lastPinchDist = null;
      if (this.pointers.size === 0) {
        this.isDragging = false;
        this.canvas.classList.remove("dragging");
      }
    };
    this.canvas.addEventListener("pointerup", endPtr);
    this.canvas.addEventListener("pointercancel", endPtr);
  }

  _pinchDistance() {
    const pts = Array.from(this.pointers.values());
    if (pts.length < 2) return 0;
    return Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
  }

  render() {
    const ctx = this.ctx;
    const w = this.width || this.canvas.clientWidth;
    const h = this.height || this.canvas.clientHeight;
    if (!w || !h) return;

    ctx.clearRect(0, 0, w, h);

    const cx = w / 2;
    const cy = h / 2;
    const baseR = Math.min(w, h) * 0.44;
    const R = baseR * this.zoom;

    const DEG = Math.PI / 180;
    const lam0 = this.rotLon * DEG;
    const phi0 = this.rotLat * DEG;
    const sinPhi0 = Math.sin(phi0);
    const cosPhi0 = Math.cos(phi0);

    // Subtle outer atmosphere halo
    const halo = ctx.createRadialGradient(cx, cy, R * 0.94, cx, cy, R * 1.12);
    halo.addColorStop(0, "rgba(59, 130, 246, 0.16)");
    halo.addColorStop(1, "rgba(59, 130, 246, 0)");
    ctx.fillStyle = halo;
    ctx.beginPath();
    ctx.arc(cx, cy, R * 1.12, 0, Math.PI * 2);
    ctx.fill();

    // Ocean sphere with crisp shading
    const ocean = ctx.createRadialGradient(cx - R * 0.25, cy - R * 0.25, R * 0.1, cx, cy, R);
    ocean.addColorStop(0, "#152338");
    ocean.addColorStop(0.65, "#0d1726");
    ocean.addColorStop(1, "#080f1a");

    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, R, 0, Math.PI * 2);
    ctx.fillStyle = ocean;
    ctx.fill();
    ctx.clip();

    // Subtle graticule lines (every 30 deg)
    ctx.strokeStyle = "rgba(148, 163, 184, 0.08)";
    ctx.lineWidth = 0.8;
    for (let latDeg = -60; latDeg <= 60; latDeg += 30) {
      const phi = latDeg * DEG;
      const sinP = Math.sin(phi);
      const cosP = Math.cos(phi);
      ctx.beginPath();
      let started = false;
      for (let lonDeg = -180; lonDeg <= 180; lonDeg += 5) {
        const dLam = lonDeg * DEG - lam0;
        const cosC = sinPhi0 * sinP + cosPhi0 * cosP * Math.cos(dLam);
        if (cosC >= 0) {
          const x = cx + R * cosP * Math.sin(dLam);
          const y = cy - R * (cosPhi0 * sinP - sinPhi0 * cosP * Math.cos(dLam));
          if (!started) { ctx.moveTo(x, y); started = true; }
          else ctx.lineTo(x, y);
        } else {
          started = false;
        }
      }
      ctx.stroke();
    }
    for (let lonDeg = -180; lonDeg < 180; lonDeg += 30) {
      const dLam = lonDeg * DEG - lam0;
      const sinDL = Math.sin(dLam);
      const cosDL = Math.cos(dLam);
      ctx.beginPath();
      let started = false;
      for (let latDeg = -85; latDeg <= 85; latDeg += 5) {
        const phi = latDeg * DEG;
        const sinP = Math.sin(phi);
        const cosP = Math.cos(phi);
        const cosC = sinPhi0 * sinP + cosPhi0 * cosP * cosDL;
        if (cosC >= 0) {
          const x = cx + R * cosP * sinDL;
          const y = cy - R * (cosPhi0 * sinP - sinPhi0 * cosP * cosDL);
          if (!started) { ctx.moveTo(x, y); started = true; }
          else ctx.lineTo(x, y);
        } else {
          started = false;
        }
      }
      ctx.stroke();
    }

    // Draw all countries with clean horizon clamping
    const borderWidth = Math.max(0.5, Math.min(1.25, 0.65 * Math.sqrt(this.zoom)));
    for (const feat of this.features) {
      let fill = "#232c3d";
      let stroke = "#0d131f";
      if (feat.iso3 === this.startIso3) {
        fill = "#f8fafc";
        stroke = "#0f172a";
      } else if (feat.iso3 === this.endIso3) {
        fill = "#facc15";
        stroke = "#422006";
      } else if (this.statusByIso3[feat.iso3]) {
        const st = this.statusByIso3[feat.iso3];
        if (st === "tick") { fill = "#16a34a"; stroke = "#bbf7d0"; }
        else if (st === "wave") { fill = "#d97706"; stroke = "#fde68a"; }
        else { fill = "#dc2626"; stroke = "#fecaca"; }
      } else if (this.optimalIso3.has(feat.iso3)) {
        fill = "#2563eb";
        stroke = "#bfdbfe";
      }

      ctx.beginPath();
      let hasVisible = false;

      for (const ring of feat.rings) {
        // Quick visibility test: skip rings wholly on the back hemisphere
        let anyFront = false;
        for (let i = 0; i < ring.length; i += 2) {
          const [lon, lat] = ring[i];
          const cosC = sinPhi0 * Math.sin(lat) + cosPhi0 * Math.cos(lat) * Math.cos(lon - lam0);
          if (cosC > -0.15) { anyFront = true; break; }
        }
        if (!anyFront) continue;

        let ringStarted = false;
        for (let i = 0; i < ring.length; i++) {
          const [lon, lat] = ring[i];
          const dLam = lon - lam0;
          const sinP = Math.sin(lat);
          const cosP = Math.cos(lat);
          const cosC = sinPhi0 * sinP + cosPhi0 * cosP * Math.cos(dLam);

          let x = cosP * Math.sin(dLam);
          let y = cosPhi0 * sinP - sinPhi0 * cosP * Math.cos(dLam);

          if (cosC < 0) {
            // Project back-hemisphere vertex cleanly onto the horizon rim so polygons never break
            const len = Math.hypot(x, y) || 1;
            x = (x / len) * 1.002;
            y = (y / len) * 1.002;
          } else {
            hasVisible = true;
          }

          const sx = cx + R * x;
          const sy = cy - R * y;
          if (!ringStarted) {
            ctx.moveTo(sx, sy);
            ringStarted = true;
          } else {
            ctx.lineTo(sx, sy);
          }
        }
        if (ringStarted) ctx.closePath();
      }

      if (hasVisible) {
        ctx.fillStyle = fill;
        ctx.fill();
        ctx.strokeStyle = stroke;
        ctx.lineWidth = borderWidth;
        ctx.stroke();
      }
    }

    // Draw microstate pins (ONLY for tiny countries already guessed!)
    for (const pin of this.pins) {
      const lon = pin.lon * DEG;
      const lat = pin.lat * DEG;
      const dLam = lon - lam0;
      const cosC = sinPhi0 * Math.sin(lat) + cosPhi0 * Math.cos(lat) * Math.cos(dLam);
      if (cosC <= 0.02) continue;
      const sx = cx + R * Math.cos(lat) * Math.sin(dLam);
      const sy = cy - R * (cosPhi0 * Math.sin(lat) - sinPhi0 * Math.cos(lat) * Math.cos(dLam));

      ctx.beginPath();
      ctx.arc(sx, sy, 5.5, 0, Math.PI * 2);
      ctx.fillStyle = pin.color;
      ctx.fill();
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 1.6;
      ctx.stroke();
    }

    ctx.restore();

    // Crisp rim outline on the globe
    ctx.beginPath();
    ctx.arc(cx, cy, R, 0, Math.PI * 2);
    ctx.strokeStyle = "rgba(148, 163, 184, 0.22)";
    ctx.lineWidth = 1.2;
    ctx.stroke();
  }
}
