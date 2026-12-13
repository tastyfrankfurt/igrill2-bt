/*
 * iGrill card for Home Assistant.
 *
 * Shows every probe of a Weber iGrill (from the igrill2_bt integration) as a
 * tile with its temperature and target. Tap a tile to open a graph of that
 * probe over the last hour, built from Home Assistant's history.
 *
 * Shipped with the integration, which loads this file on every dashboard, so
 * there is nothing to install separately. Minimal config:
 *
 *   type: custom:igrill-card
 *
 * Options (all optional):
 *   device:  device id of the iGrill, when you have more than one
 *   title:   card heading (default: the iGrill's device name)
 *   hours:   hours of history in the graph (default 1)
 *   probes:  explicit list instead of auto-discovery, e.g.
 *            - entity: sensor.igrill_v2_probe_1
 *              target: number.igrill_v2_probe_1_target
 *              name: Brisket
 *   battery: battery sensor entity (auto-discovered)
 *   show_unplugged: show tiles for unplugged probes (default true)
 */

const DOMAIN = "igrill2_bt";
const CARD_VERSION = "0.2.0";
const PROBE_COLORS = ["#e8590c", "#1c7ed6", "#2f9e44", "#ae3ec9"];

function probeNumber(entityId, stateObj, fallback) {
  const fromId = /probe_(\d+)/.exec(entityId);
  if (fromId) return Number(fromId[1]);
  const name = stateObj?.attributes?.friendly_name || "";
  const fromName = /(\d+)\s*$/.exec(name);
  return fromName ? Number(fromName[1]) : fallback;
}

function isNumber(value) {
  return value !== null && value !== undefined && value !== "" && !Number.isNaN(Number(value));
}

/** Find the iGrill's entities from the frontend entity registry. */
function discover(hass, deviceId) {
  const entries = Object.values(hass.entities || {}).filter((e) => e.platform === DOMAIN);
  const devices = [...new Set(entries.map((e) => e.device_id).filter(Boolean))];
  const device = deviceId || devices[0];
  const mine = entries.filter((e) => !device || e.device_id === device);

  const sensors = mine.filter((e) => e.entity_id.startsWith("sensor."));
  const numbers = mine.filter((e) => e.entity_id.startsWith("number."));
  const probeSensors = sensors.filter(
    (e) => e.translation_key === "probe" || /probe_\d+$/.test(e.entity_id),
  );
  const targetByNumber = new Map();
  numbers.forEach((e, i) => {
    targetByNumber.set(probeNumber(e.entity_id, hass.states[e.entity_id], i + 1), e.entity_id);
  });

  const probes = probeSensors
    .map((e, i) => {
      const n = probeNumber(e.entity_id, hass.states[e.entity_id], i + 1);
      return { entity: e.entity_id, target: targetByNumber.get(n), number: n };
    })
    .sort((a, b) => a.number - b.number);

  const battery = sensors.find(
    (e) => hass.states[e.entity_id]?.attributes?.device_class === "battery",
  )?.entity_id;

  return {
    device,
    deviceName: device ? hass.devices?.[device]?.name_by_user || hass.devices?.[device]?.name : null,
    probes,
    battery,
  };
}

class IGrillCard extends HTMLElement {
  static getStubConfig() {
    return {};
  }

  static getConfigElement() {
    return document.createElement("igrill-card-editor");
  }

  setConfig(config) {
    if (config.probes && !Array.isArray(config.probes)) {
      throw new Error("probes must be a list");
    }
    this._config = { hours: 1, show_unplugged: true, ...config };
    this._selected = null;
    this._history = {};
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this._built = false;
    this._watched = null;
    if (this._hass) this._render();
  }

  set hass(hass) {
    const old = this._hass;
    this._hass = hass;
    if (!this._config) return;
    // Append fresh readings to an open graph so it keeps moving.
    if (this._selected && old) {
      const id = this._selected;
      const prev = old.states[id];
      const next = hass.states[id];
      if (next && prev !== next && this._history[id]) {
        this._history[id].push({ t: Date.parse(next.last_updated), v: Number(next.state) });
        this._trimHistory(id);
      }
    }
    // Skip the redraw unless one of this card's entities changed.
    const ids = this._watched || [];
    if (old && ids.length && ids.every((id) => old.states[id] === hass.states[id])) return;
    this._render();
  }

  getCardSize() {
    return this._selected ? 7 : 3;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: this._selected ? 7 : 3 };
  }

  _resolve() {
    const hass = this._hass;
    const found = discover(hass, this._config.device);
    let probes = found.probes;
    if (this._config.probes) {
      probes = this._config.probes.map((p, i) => {
        const entry = typeof p === "string" ? { entity: p } : p;
        return { number: i + 1, ...entry };
      });
    }
    return {
      title: this._config.title ?? found.deviceName ?? "iGrill",
      probes: probes.map((p, i) => ({ ...p, color: p.color || PROBE_COLORS[i % PROBE_COLORS.length] })),
      battery: this._config.battery ?? found.battery,
    };
  }

  _render() {
    const hass = this._hass;
    const root = this.shadowRoot;
    if (!this._built) {
      root.innerHTML = `<style>${STYLES}</style><ha-card><div class="header"><span class="title"></span><span class="battery"></span></div><div class="tiles"></div><div class="graph"></div></ha-card>`;
      root.querySelector(".tiles").addEventListener("click", (ev) => {
        const tile = ev.target.closest(".tile");
        if (tile) this._toggle(tile.dataset.entity);
      });
      root.querySelector(".tiles").addEventListener("keydown", (ev) => {
        const tile = ev.target.closest(".tile");
        if (tile && (ev.key === "Enter" || ev.key === " ")) {
          ev.preventDefault();
          this._toggle(tile.dataset.entity);
        }
      });
      root.querySelector(".graph").addEventListener("click", (ev) => {
        if (ev.target.closest(".more-info")) this._moreInfo(this._selected);
        if (ev.target.closest(".close")) this._toggle(this._selected);
      });
      this._built = true;
    }

    const { title, probes, battery } = this._resolve();
    this._probes = probes;
    this._watched = [battery, ...probes.flatMap((p) => [p.entity, p.target])].filter(Boolean);
    root.querySelector(".title").textContent = title;

    const batt = battery && hass.states[battery];
    root.querySelector(".battery").innerHTML =
      batt && isNumber(batt.state)
        ? `<ha-icon icon="${batteryIcon(Number(batt.state))}"></ha-icon>${Math.round(batt.state)}%`
        : "";

    if (!probes.length) {
      root.querySelector(".tiles").innerHTML =
        `<div class="empty">No iGrill probes found. Is the Weber iGrill Bluetooth integration set up?</div>`;
      root.querySelector(".graph").innerHTML = "";
      return;
    }

    const shown = probes.filter((p) => {
      const s = hass.states[p.entity];
      return this._config.show_unplugged || (s && isNumber(s.state));
    });

    root.querySelector(".tiles").innerHTML = shown
      .map((p) => this._tile(p))
      .join("");
    this._renderGraph();
  }

  _tile(probe) {
    const hass = this._hass;
    const s = hass.states[probe.entity];
    const t = probe.target ? hass.states[probe.target] : null;
    const name = escapeHtml(probe.name || `Probe ${probe.number}`);
    const unit = s?.attributes?.unit_of_measurement || "";
    const plugged = s && isNumber(s.state);
    const temp = plugged ? formatNumber(s.state) : "--";
    const target = t && isNumber(t.state) ? Number(t.state) : null;
    let progress = 0;
    let status = plugged ? "" : "Unplugged";
    if (plugged && target !== null) {
      progress = Math.max(0, Math.min(1, Number(s.state) / target));
      status = Number(s.state) >= target ? "Done" : `Target ${formatNumber(target)}${unit}`;
    } else if (plugged) {
      status = "No target";
    }
    const done = plugged && target !== null && Number(s.state) >= target;
    const selected = this._selected === probe.entity;
    return `
      <div class="tile ${plugged ? "" : "unplugged"} ${done ? "done" : ""} ${selected ? "selected" : ""}"
           data-entity="${escapeHtml(probe.entity)}" role="button" tabindex="0"
           aria-pressed="${selected}" style="--probe-color:${probe.color}">
        <div class="name">${name}</div>
        <div class="temp">${temp}<span class="unit">${plugged ? escapeHtml(unit) : ""}</span></div>
        <div class="bar"><div style="width:${(progress * 100).toFixed(0)}%"></div></div>
        <div class="status">${escapeHtml(status)}</div>
      </div>`;
  }

  async _toggle(entityId) {
    if (!entityId) return;
    this._selected = this._selected === entityId ? null : entityId;
    this._render();
    if (this._selected) await this._loadHistory(this._selected);
  }

  async _loadHistory(entityId) {
    const hours = Number(this._config.hours) || 1;
    const end = new Date();
    const start = new Date(end.getTime() - hours * 3600 * 1000);
    this._loading = true;
    this._renderGraph();
    try {
      const result = await this._hass.callWS({
        type: "history/history_during_period",
        start_time: start.toISOString(),
        end_time: end.toISOString(),
        entity_ids: [entityId],
        minimal_response: true,
        no_attributes: true,
        significant_changes_only: false,
      });
      const rows = result[entityId] || [];
      this._history[entityId] = rows.map((r) => ({
        t: r.lu !== undefined ? r.lu * 1000 : Date.parse(r.last_updated || r.last_changed),
        v: Number(r.s !== undefined ? r.s : r.state),
      }));
      this._error = null;
    } catch (err) {
      this._error = err?.message || String(err);
    }
    this._loading = false;
    if (this._selected === entityId) this._render();
  }

  _trimHistory(entityId) {
    const hours = Number(this._config.hours) || 1;
    const cutoff = Date.now() - hours * 3600 * 1000;
    const points = this._history[entityId];
    // Keep one point before the window so the line starts at the left edge.
    while (points.length > 2 && points[1].t < cutoff) points.shift();
  }

  _renderGraph() {
    const el = this.shadowRoot.querySelector(".graph");
    const probe = this._probes?.find((p) => p.entity === this._selected);
    if (!probe) {
      el.innerHTML = "";
      return;
    }
    const hass = this._hass;
    const s = hass.states[probe.entity];
    const t = probe.target ? hass.states[probe.target] : null;
    const unit = s?.attributes?.unit_of_measurement || "";
    const hours = Number(this._config.hours) || 1;
    const name = escapeHtml(probe.name || `Probe ${probe.number}`);
    const span = hours === 1 ? "last hour" : `last ${hours} hours`;

    let body;
    if (this._error) {
      body = `<div class="empty">Couldn't load history: ${escapeHtml(this._error)}</div>`;
    } else if (this._loading && !this._history[probe.entity]) {
      body = `<div class="empty">Loading…</div>`;
    } else {
      body = chartSvg(
        this._history[probe.entity] || [],
        t && isNumber(t.state) ? Number(t.state) : null,
        hours,
        unit,
        probe.color,
      );
    }

    el.innerHTML = `
      <div class="graph-header" style="--probe-color:${probe.color}">
        <span class="graph-title">${name} · ${span}</span>
        <span class="actions">
          <ha-icon-button class="more-info" label="More info"><ha-icon icon="mdi:information-outline"></ha-icon></ha-icon-button>
          <ha-icon-button class="close" label="Close"><ha-icon icon="mdi:close"></ha-icon></ha-icon-button>
        </span>
      </div>
      ${body}`;
  }

  _moreInfo(entityId) {
    if (!entityId) return;
    this.dispatchEvent(
      new CustomEvent("hass-more-info", { detail: { entityId }, bubbles: true, composed: true }),
    );
  }
}

/** Build an SVG line chart of [{t, v}] over the last `hours`. */
function chartSvg(points, target, hours, unit, color) {
  const W = 600;
  const H = 220;
  const pad = { l: 44, r: 12, t: 12, b: 24 };
  const end = Date.now();
  const start = end - hours * 3600 * 1000;
  const valid = points.filter((p) => Number.isFinite(p.v));
  if (!valid.length) {
    return `<div class="empty">No readings in this period yet.</div>`;
  }

  const values = valid.map((p) => p.v);
  if (target !== null) values.push(target);
  let lo = Math.min(...values);
  let hi = Math.max(...values);
  const margin = Math.max(2, (hi - lo) * 0.1);
  lo = Math.floor(lo - margin);
  hi = Math.ceil(hi + margin);

  const x = (t) => pad.l + ((Math.max(t, start) - start) / (end - start)) * (W - pad.l - pad.r);
  const y = (v) => pad.t + (1 - (v - lo) / (hi - lo)) * (H - pad.t - pad.b);

  // Split the line where the probe was unplugged (non-numeric states).
  const segments = [];
  let current = [];
  for (const p of points) {
    if (Number.isFinite(p.v)) {
      current.push(p);
    } else if (current.length) {
      segments.push(current);
      current = [];
    }
  }
  if (current.length) segments.push(current);
  // Hold the last reading out to "now".
  const lastSeg = segments[segments.length - 1];
  if (lastSeg && Number.isFinite(points[points.length - 1].v)) {
    lastSeg.push({ t: end, v: lastSeg[lastSeg.length - 1].v });
  }

  const lines = segments
    .map((seg) => {
      // Step line: a reading holds until the next one arrives.
      let d = "";
      seg.forEach((p, i) => {
        const px = x(p.t).toFixed(1);
        const py = y(p.v).toFixed(1);
        d += i === 0 ? `M${px},${py}` : `H${px}V${py}`;
      });
      return `<path d="${d}" fill="none" stroke="${color}" stroke-width="2" stroke-linejoin="round"/>`;
    })
    .join("");

  const ticks = [];
  const steps = 4;
  for (let i = 0; i <= steps; i++) {
    const v = lo + ((hi - lo) * i) / steps;
    ticks.push(
      `<line class="grid" x1="${pad.l}" x2="${W - pad.r}" y1="${y(v)}" y2="${y(v)}"/>` +
        `<text class="axis" x="${pad.l - 6}" y="${y(v) + 4}" text-anchor="end">${Math.round(v)}</text>`,
    );
  }

  const timeLabels = [];
  for (let i = 0; i <= 4; i++) {
    const t = start + ((end - start) * i) / 4;
    const label = i === 4 ? "now" : formatTime(new Date(t));
    const anchor = i === 0 ? "start" : i === 4 ? "end" : "middle";
    timeLabels.push(`<text class="axis" x="${x(t)}" y="${H - 6}" text-anchor="${anchor}">${label}</text>`);
  }

  const targetLine =
    target !== null
      ? `<line class="target" x1="${pad.l}" x2="${W - pad.r}" y1="${y(target)}" y2="${y(target)}"/>` +
        `<text class="target-label" x="${W - pad.r - 4}" y="${y(target) - 4}" text-anchor="end">target ${formatNumber(target)}${escapeHtml(unit)}</text>`
      : "";

  const nums = valid.map((p) => p.v);
  const last = valid[valid.length - 1];
  const summary = `
    <div class="summary">
      <span>Now <b>${formatNumber(last.v)}${escapeHtml(unit)}</b></span>
      <span>Min <b>${formatNumber(Math.min(...nums))}${escapeHtml(unit)}</b></span>
      <span>Max <b>${formatNumber(Math.max(...nums))}${escapeHtml(unit)}</b></span>
      ${rateText(valid, unit)}
    </div>`;

  return `
    <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Temperature graph">
      ${ticks.join("")}${targetLine}${lines}${timeLabels.join("")}
      <circle cx="${x(end)}" cy="${y(last.v)}" r="3.5" fill="${color}"/>
    </svg>
    ${summary}`;
}

/** How fast the probe rose over the last 10 minutes. */
function rateText(points, unit) {
  const last = points[points.length - 1];
  const from = last.t - 10 * 60 * 1000;
  const first = points.find((p) => p.t >= from) || points[0];
  if (!first || first === last || last.t - first.t < 60 * 1000) return "";
  const per10 = ((last.v - first.v) / (last.t - first.t)) * 10 * 60 * 1000;
  const sign = per10 > 0 ? "+" : "";
  return `<span>Rate <b>${sign}${per10.toFixed(1)}${escapeHtml(unit)}/10 min</b></span>`;
}

function batteryIcon(level) {
  const rounded = Math.max(1, Math.min(10, Math.round(level / 10))) * 10;
  return rounded === 100 ? "mdi:battery" : `mdi:battery-${rounded}`;
}

function formatNumber(value) {
  const n = Number(value);
  return Number.isInteger(n) ? String(n) : n.toFixed(1);
}

function formatTime(date) {
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function escapeHtml(value) {
  return String(value).replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
}

const STYLES = `
  ha-card { padding: 16px; }
  .header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
  .title { font-size: 1.2em; font-weight: 500; }
  .battery { display: flex; align-items: center; gap: 2px; color: var(--secondary-text-color); font-size: 0.9em; }
  .battery ha-icon { --mdc-icon-size: 18px; }
  .tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(110px, 1fr)); gap: 8px; }
  .tile {
    position: relative; cursor: pointer; border-radius: 12px; padding: 10px 12px;
    background: var(--secondary-background-color, rgba(127,127,127,0.1));
    border: 2px solid transparent; outline: none; transition: border-color 0.15s;
  }
  .tile:hover, .tile:focus-visible { border-color: color-mix(in srgb, var(--probe-color) 50%, transparent); }
  .tile.selected { border-color: var(--probe-color); }
  .tile.unplugged { opacity: 0.5; }
  .tile .name { font-size: 0.85em; color: var(--secondary-text-color); display: flex; align-items: center; gap: 6px; }
  .tile .name::before { content: ""; width: 8px; height: 8px; border-radius: 50%; background: var(--probe-color); }
  .tile .temp { font-size: 2em; font-weight: 500; line-height: 1.2; margin: 2px 0 6px; }
  .tile .unit { font-size: 0.5em; font-weight: 400; margin-left: 2px; color: var(--secondary-text-color); }
  .tile .bar { height: 4px; border-radius: 2px; background: var(--divider-color, rgba(127,127,127,0.25)); overflow: hidden; }
  .tile .bar div { height: 100%; background: var(--probe-color); transition: width 0.3s; }
  .tile .status { font-size: 0.8em; color: var(--secondary-text-color); margin-top: 4px; }
  .tile.done .status { color: var(--success-color, #2f9e44); font-weight: 600; }
  .graph:empty { display: none; }
  .graph { margin-top: 12px; }
  .graph-header { display: flex; justify-content: space-between; align-items: center; }
  .graph-title { font-weight: 500; }
  .graph-title::before { content: ""; display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 6px; background: var(--probe-color); }
  .actions { display: flex; color: var(--secondary-text-color); }
  svg { width: 100%; height: auto; display: block; }
  .grid { stroke: var(--divider-color, rgba(127,127,127,0.25)); stroke-width: 1; vector-effect: non-scaling-stroke; }
  .axis { fill: var(--secondary-text-color); font-size: 13px; }
  .target { stroke: var(--error-color, #c92a2a); stroke-dasharray: 6 4; stroke-width: 1.5; vector-effect: non-scaling-stroke; }
  .target-label { fill: var(--error-color, #c92a2a); font-size: 13px; }
  path { vector-effect: non-scaling-stroke; }
  .summary { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 0.9em; color: var(--secondary-text-color); margin-top: 6px; }
  .summary b { color: var(--primary-text-color); font-weight: 500; }
  .empty { color: var(--secondary-text-color); padding: 16px 0; text-align: center; }
`;

/** Visual editor: pick the iGrill and a title. Anything else goes in YAML. */
class IGrillCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = config;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  _render() {
    if (!this._hass || !this._config) return;
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (s) =>
        ({ device: "iGrill", title: "Title", hours: "Hours of history in the graph" })[s.name];
      this._form.addEventListener("value-changed", (ev) => {
        const config = { ...this._config, ...ev.detail.value };
        Object.keys(config).forEach((k) => (config[k] === "" || config[k] === undefined) && delete config[k]);
        this._config = config;
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.data = { hours: 1, ...this._config };
    this._form.schema = [
      { name: "device", selector: { device: { integration: DOMAIN } } },
      { name: "title", selector: { text: {} } },
      { name: "hours", selector: { number: { min: 1, max: 24, mode: "box" } } },
    ];
  }
}

if (!customElements.get("igrill-card")) {
  customElements.define("igrill-card", IGrillCard);
  customElements.define("igrill-card-editor", IGrillCardEditor);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "igrill-card",
    name: "iGrill",
    description: "Weber iGrill probes. Tap a probe to see its last hour.",
    preview: true,
    documentationURL: "https://github.com/tastyfrankfurt/igrill2-bt#dashboard-card",
  });
  console.info(`%c IGRILL-CARD %c ${CARD_VERSION} `, "background:#e8590c;color:#fff", "");
}
