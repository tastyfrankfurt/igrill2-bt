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
const CARD_VERSION = "0.3.0";
const COLORS = { red: "#e03131", blue: "#1c7ed6", green: "#5c9e31", yellow: "#f2b705" };
const PROBE_COLORS = Object.values(COLORS);

// Core temperatures from the grill guide in Weber's iGrill app (5.8.1):
// [doneness, [min, goal, max] in °C, the same in °F].
const PRESETS = [
  { en: "Red meat", de: "Rind / rotes Fleisch", levels: [
    ["rare", [49, 49, 52], [120, 120, 125]],
    ["mediumRare", [52, 55, 58], [125, 130, 135]],
    ["medium", [58, 60, 63], [135, 140, 145]],
    ["mediumWell", [63, 66, 69], [145, 150, 155]],
    ["wellDone", [69, 69, 75], [155, 155, 165]],
    ["wellDoneLowAndSlow", [88, 91, 95], [190, 195, 203]],
  ] },
  { en: "Pork", de: "Schwein", levels: [
    ["medium", [63, 63, 66], [145, 145, 150]],
    ["mediumWell", [69, 69, 72], [155, 155, 160]],
    ["wellDone", [72, 72, 75], [160, 160, 165]],
    ["wellDoneLowAndSlow", [85, 88, 95], [185, 190, 203]],
  ] },
  { en: "Poultry", de: "Geflügel", levels: [
    ["wellDone", [75, 75, 77], [165, 165, 170]],
  ] },
  { en: "Lamb", de: "Lamm", levels: [
    ["rare", [49, 49, 52], [120, 120, 125]],
    ["mediumRare", [52, 55, 58], [125, 130, 135]],
    ["medium", [58, 60, 63], [135, 140, 145]],
    ["mediumWell", [63, 66, 69], [145, 150, 155]],
    ["wellDone", [69, 69, 75], [155, 155, 165]],
  ] },
  { en: "Fish", de: "Fisch", levels: [
    ["mediumWell", [58, 58, 63], [135, 135, 145]],
    ["wellDone", [63, 63, 66], [145, 145, 150]],
  ] },
];
const DONENESS = { rare: "Rare", mediumRare: "Medium rare", medium: "Medium", mediumWell: "Medium well", wellDone: "Well done", wellDoneLowAndSlow: "Well done (low & slow)" };

const STRINGS = {
  en: {
    probe: "Probe", color: "Color", colors: { red: "Red", blue: "Blue", green: "Green", yellow: "Yellow" }, unplugged: "Unplugged", done: "Done", target: "Target",
    noTarget: "No target", rangeTab: "Temperature range", fixedTab: "Temperature",
    min: "Min.", max: "Max.", set: "Set", clear: "Clear", saved: "Saved", saving: "Saving…",
    invalid: "Enter whole degrees from 0 to {max}.", order: "Min. must be below Max.",
    offline: "Not connected, limits cannot be changed.", reached: "Target reached",
    ack: "Acknowledge", preset: "Choose meat and doneness", presetFilled: "Filled in. Tap Set to send it to the iGrill.", soundOn: "Turn alarm sound on", soundOff: "Turn alarm sound off", soundBlocked: "Tap the card to hear the alarm sound.", acked: "Acknowledged", connectionToggle: "Bluetooth connection", connecting: "Connecting…", range: "Range", inRange: "In range", above: "Above range", below: "Below range", disconnected: "Disconnected", lastHour: "last hour", lastHours: "last {hours} hours",
    historyError: "Couldn't load history", loading: "Loading…",
    noProbes: "No iGrill probes found. Is the Weber iGrill Bluetooth integration set up?",
    moreInfo: "More info", close: "Close", noReadings: "No readings in this period yet.",
    targetLine: "target", now: "now", current: "Now", rate: "Rate", graph: "Temperature graph",
    title: "Title", hours: "Hours of history in the graph",
    description: "Weber iGrill probes. Tap a probe to see its last hour.",
  },
  de: {
    probe: "Fühler", color: "Farbe", colors: { red: "Rot", blue: "Blau", green: "Grün", yellow: "Gelb" }, unplugged: "Nicht eingesteckt", done: "Fertig", target: "Ziel",
    noTarget: "Kein Ziel", rangeTab: "Temperaturbereich", fixedTab: "Temperatur",
    min: "Min.", max: "Max.", set: "Einstellen", clear: "Löschen", saved: "Gespeichert", saving: "Speichert…",
    invalid: "Bitte ganze Grad von 0 bis {max} eingeben.", order: "Min. muss kleiner als Max. sein.",
    offline: "Nicht verbunden, Grenzen können nicht geändert werden.", reached: "Ziel erreicht",
    ack: "Quittieren", preset: "Fleischart und Garstufe wählen", presetFilled: "Übernommen. Mit „Einstellen“ ans iGrill senden.", soundOn: "Alarmton einschalten", soundOff: "Alarmton ausschalten", soundBlocked: "Auf die Karte tippen, damit der Alarmton zu hören ist.", acked: "Quittiert", connectionToggle: "Bluetooth-Verbindung", connecting: "Verbindung wird aufgebaut…", range: "Bereich", inRange: "Im Bereich", above: "Über Bereich", below: "Unter Bereich", disconnected: "Getrennt", lastHour: "letzte Stunde", lastHours: "letzte {hours} Stunden",
    historyError: "Verlauf konnte nicht geladen werden", loading: "Lädt…",
    noProbes: "Keine iGrill-Fühler gefunden. Ist die Integration Weber iGrill Bluetooth eingerichtet?",
    moreInfo: "Mehr Infos", close: "Schließen", noReadings: "Noch keine Messwerte in diesem Zeitraum.",
    targetLine: "Ziel", now: "jetzt", current: "Aktuell", rate: "Anstieg", graph: "Temperaturverlauf",
    title: "Titel", hours: "Stunden Verlauf im Diagramm",
    description: "Weber-iGrill-Fühler. Antippen zeigt den Verlauf der letzten Stunde.",
  },
};

let lang = "en";
let T = STRINGS.en;

/** Follow the user's Home Assistant language; English is the fallback. */
function setLanguage(value) {
  lang = String(value || "en").split("-")[0];
  if (!STRINGS[lang]) lang = "en";
  T = STRINGS[lang];
}

function probeNumber(entityId, stateObj, fallback) {
  const fromId = /(?:probe|fuhler|fuehler)_(\d+)/.exec(entityId);
  if (fromId) return Number(fromId[1]);
  const name = stateObj?.attributes?.friendly_name || "";
  const fromName = /(?:probe|fühler)\s*(\d+)/i.exec(name) || /(\d+)\s*$/.exec(name);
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
    (e) => e.translation_key === "probe" || /(?:probe|fuhler|fuehler)_\d+$/.test(e.entity_id),
  );
  const byProbe = (list) =>
    new Map(list.map((e, i) => [probeNumber(e.entity_id, hass.states[e.entity_id], i + 1), e.entity_id]));
  const targetByNumber = byProbe(numbers.filter((e) => e.translation_key !== "low"));
  const lowByNumber = byProbe(numbers.filter((e) => e.translation_key === "low"));

  const probes = probeSensors
    .map((e, i) => {
      const n = probeNumber(e.entity_id, hass.states[e.entity_id], i + 1);
      return { entity: e.entity_id, target: targetByNumber.get(n), low: lowByNumber.get(n), number: n };
    })
    .sort((a, b) => a.number - b.number);

  const battery = sensors.find(
    (e) => hass.states[e.entity_id]?.attributes?.device_class === "battery",
  )?.entity_id;

  const connection = mine.find(
    (e) => e.entity_id.startsWith("switch.") && e.translation_key === "connection",
  )?.entity_id;

  const alarmByNumber = byProbe(mine.filter((e) => e.entity_id.startsWith("binary_sensor.")));
  probes.forEach((p) => (p.alarm = alarmByNumber.get(p.number)));

  const colorByNumber = byProbe(mine.filter((e) => e.entity_id.startsWith("select.") && e.translation_key === "color"));
  probes.forEach((p) => (p.colorSelect = colorByNumber.get(p.number)));

  const buttons = mine.filter((e) => e.entity_id.startsWith("button."));
  const clearByNumber = byProbe(buttons.filter((e) => e.translation_key === "clear_target"));
  probes.forEach((p) => (p.clear = clearByNumber.get(p.number)));
  const ack = buttons.find((e) => e.translation_key === "acknowledge")?.entity_id;

  return {
    ack,
    connection,
    device,
    deviceName: device ? hass.devices?.[device]?.name_by_user || hass.devices?.[device]?.name : null,
    probes,
    battery,
  };
}

// The alarm sound is a choice per browser or phone, so it is not part of the card config.
const SOUND_KEY = "igrill-card-sound";
let audio = null;

function soundWanted() {
  try {
    return localStorage.getItem(SOUND_KEY) === "on";
  } catch {
    return false;
  }
}

/** Browsers only start audio after a tap, so this is called from tap handlers. */
function unlockAudio() {
  const Context = window.AudioContext || window.webkitAudioContext;
  if (!Context) return Promise.resolve();
  audio ||= new Context();
  return audio.state === "running" ? Promise.resolve() : audio.resume().catch(() => {});
}

/** Three short beeps. */
function beep() {
  if (audio?.state !== "running") return;
  for (let i = 0; i < 3; i++) {
    const osc = audio.createOscillator();
    const gain = audio.createGain();
    const start = audio.currentTime + i * 0.22;
    osc.type = "square";
    osc.frequency.value = 2000;
    gain.gain.setValueAtTime(0.25, start);
    gain.gain.setValueAtTime(0, start + 0.12);
    osc.connect(gain).connect(audio.destination);
    osc.start(start);
    osc.stop(start + 0.13);
  }
}

class IGrillCard extends HTMLElement {
  connectedCallback() {
    this._syncSound();
  }

  disconnectedCallback() {
    this._stopSound();
  }

  _stopSound() {
    clearInterval(this._beeper);
    this._beeper = null;
  }

  /** Beep for as long as an alarm is not acknowledged and the sound is on. */
  _syncSound() {
    if (!this._alarmOpen || !this._soundOn || !this.isConnected) return this._stopSound();
    if (this._beeper) return undefined;
    beep();
    this._beeper = setInterval(beep, 2000);
    return undefined;
  }

  async _toggleSound() {
    this._soundOn = !this._soundOn;
    try {
      localStorage.setItem(SOUND_KEY, this._soundOn ? "on" : "off");
    } catch {
      // Private window: the choice lasts until the page is closed.
    }
    this._stopSound();
    if (this._soundOn) {
      await unlockAudio();
      // A first beep confirms it works.
      if (!this._alarmOpen) beep();
    }
    this._render();
  }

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
    this._draft = null;
    this._acked = new Set();
    this._connecting = false;
    this._soundOn = soundWanted();
    this._alarmOpen = false;
    this._stopSound();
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
    return this._selected ? 11 : 4;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  _resolve() {
    const hass = this._hass;
    const found = discover(hass, this._config.device);
    let probes = found.probes;
    if (this._config.probes) {
      probes = this._config.probes.map((p, i) => {
        const entry = typeof p === "string" ? { entity: p } : p;
        // Fill in what was not listed from the discovered entities of that probe.
        const known = found.probes.find((f) => f.entity === entry.entity);
        return { ...known, number: i + 1, ...entry };
      });
    }
    return {
      title: this._config.title ?? found.deviceName ?? "iGrill",
      probes: probes.map((p, i) => ({
        ...p,
        // A colour in the card config wins over the one picked in the card.
        fixedColor: Boolean(p.color),
        color: p.color || COLORS[hass.states[p.colorSelect]?.state] || PROBE_COLORS[i % PROBE_COLORS.length],
      })),
      battery: this._config.battery ?? found.battery,
      connection: found.connection,
      ack: found.ack,
    };
  }

  _render() {
    const hass = this._hass;
    const root = this.shadowRoot;
    setLanguage(hass.locale?.language || hass.language);
    if (!this._built) {
      root.innerHTML = `<style>${STYLES}</style><ha-card><div class="header"><span class="title"></span><span class="tools"><span class="battery"></span><button class="icon sound" type="button"><ha-icon></ha-icon></button><button class="icon bell" type="button"><ha-icon icon="mdi:bell-off"></ha-icon></button><button class="icon bt" type="button"><ha-icon icon="mdi:bluetooth"></ha-icon></button></span></div><div class="banner"></div><div class="tiles"></div><div class="editor"></div><div class="graph"></div></ha-card>`;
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
      root.querySelector(".sound").addEventListener("click", () => this._toggleSound());
      root.addEventListener("pointerdown", (ev) => {
        // After a reload the browser needs one tap before it lets the card beep.
        if (!this._soundOn || audio?.state === "running" || ev.target.closest(".sound")) return;
        unlockAudio().then(() => {
          this._stopSound();
          this._render();
        });
      });
      root.querySelector(".bell").addEventListener("click", () => this._acknowledge());
      root.querySelector(".bt").addEventListener("click", () => this._toggleConnection());
      root.querySelector(".banner").addEventListener("click", (ev) => {
        if (ev.target.closest(".ack")) this._acknowledge();
      });
      const editor = root.querySelector(".editor");
      editor.addEventListener("click", (ev) => {
        const tab = ev.target.closest(".tab");
        if (tab) {
          this._readDraft();
          this._draft.mode = tab.dataset.mode;
          this._draft.message = "";
          this._applyPreset();
          this._renderEditor();
        } else if (ev.target.closest(".swatch")) {
          const { colorSelect } = this._selectedProbe();
          this._call("select", "select_option", colorSelect, { option: ev.target.closest(".swatch").dataset.color })
            .catch((err) => this._fail(err));
        } else if (ev.target.closest(".set")) this._save();
        else if (ev.target.closest(".clear")) this._clearLimits();
      });
      editor.addEventListener("change", (ev) => {
        if (!ev.target.matches(".preset")) return;
        this._draft.preset = ev.target.value;
        this._applyPreset();
        this._renderEditor();
      });
      editor.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" && ev.target.matches("input")) this._save();
      });
      this._built = true;
    }

    const { title, probes, battery, connection, ack } = this._resolve();
    this._connection = connection;
    this._ack = ack;
    const bell = root.querySelector(".bell");
    bell.hidden = !ack;
    bell.title = bell.ariaLabel = T.ack;
    const sound = root.querySelector(".sound");
    sound.querySelector("ha-icon").setAttribute("icon", this._soundOn ? "mdi:volume-high" : "mdi:volume-off");
    sound.title = sound.ariaLabel = this._soundOn ? T.soundOff : T.soundOn;
    sound.classList.toggle("on", this._soundOn);
    const bt = root.querySelector(".bt");
    bt.hidden = !connection;
    const on = hass.states[connection]?.state === "on";
    // The targets only exist while the iGrill is actually connected.
    const linked = probes.some((p) => p.target && !this._offline(p));
    bt.title = bt.ariaLabel = this._connecting ? T.connecting : T.connectionToggle;
    bt.classList.toggle("connecting", this._connecting);
    bt.classList.toggle("on", !this._connecting && on);
    // Switched on, but the iGrill is off or out of range.
    bt.classList.toggle("waiting", !this._connecting && on && !linked && probes.some((p) => p.target));
    this._released = hass.states[connection]?.state === "off";
    this._probes = probes;
    this._watched = [ack, connection, battery, ...probes.flatMap((p) => [p.entity, p.target, p.low, p.alarm, p.colorSelect])].filter(Boolean);
    root.querySelector(".title").textContent = title;

    const batt = battery && hass.states[battery];
    root.querySelector(".battery").innerHTML =
      batt && isNumber(batt.state)
        ? `<ha-icon icon="${batteryIcon(Number(batt.state))}"></ha-icon>${Math.round(batt.state)}%`
        : "";

    if (!probes.length) {
      root.querySelector(".tiles").innerHTML =
        `<div class="empty">${T.noProbes}</div>`;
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
    this._renderBanner();
    // The editor is not rebuilt on every reading, so typing is not interrupted.
    const offline = this._offline(this._selectedProbe());
    if (!this._selected || !root.querySelector(".editor").firstChild || offline !== this._wasOffline) {
      if (this._draft) this._readDraft();
      this._renderEditor();
    }
    this._markColor();
    this._renderGraph();
  }

  _limits(probe) {
    const states = this._hass.states;
    const value = (id) => (isNumber(states[id]?.state) ? Number(states[id].state) : null);
    return { low: value(probe.low), target: value(probe.target) };
  }

  _alarm(probe) {
    const state = this._hass.states[probe.alarm];
    return state?.state === "on" ? state.attributes.reason || "reached" : null;
  }

  _tile(probe) {
    const s = this._hass.states[probe.entity];
    const name = escapeHtml(probe.name || `${T.probe} ${probe.number}`);
    const unit = s?.attributes?.unit_of_measurement || "°C";
    const plugged = s && isNumber(s.state);
    const value = plugged ? Number(s.state) : null;
    const { low, target } = this._limits(probe);
    const alarm = this._alarm(probe);

    let status = this._released ? T.disconnected : T.unplugged;
    if (plugged && target === null) status = T.noTarget;
    else if (plugged && low === null) status = `${T.target} ${formatNumber(target)}${unit}`;
    else if (plugged) status = `${T.range} ${formatNumber(low)}–${formatNumber(target)}${unit}`;
    if (alarm) status = { above: T.above, below: T.below, reached: T.reached }[alarm];

    const selected = this._selected === probe.entity;
    const classes = [
      "tile",
      plugged ? "" : "unplugged",
      alarm ? "alarm" : "",
      alarm && this._acked.has(probe.alarm) ? "acked" : "",
      selected ? "selected" : "",
    ].join(" ");
    return `
      <div class="${classes}" data-entity="${escapeHtml(probe.entity)}" role="button" tabindex="0"
           aria-pressed="${selected}" style="--probe-color:${probe.color}">
        <div class="name">${name}</div>
        ${dialSvg(value, low, target, unit, probe.color)}
        <div class="status">${escapeHtml(status)}</div>
      </div>`;
  }

  _renderBanner() {
    const rows = [];
    let open = false;
    for (const probe of this._probes) {
      const reason = this._alarm(probe);
      if (!reason) {
        this._acked.delete(probe.alarm);
        continue;
      }
      const acked = this._acked.has(probe.alarm);
      open ||= !acked;
      const text = { above: T.above, below: T.below, reached: T.reached }[reason];
      rows.push(
        `<div>${escapeHtml(probe.name || `${T.probe} ${probe.number}`)}: ${text}${acked ? ` (${T.acked})` : ""}</div>`,
      );
    }
    this._alarmOpen = open;
    this._syncSound();
    if (open && this._soundOn && audio?.state !== "running") rows.push(`<div>${T.soundBlocked}</div>`);
    this.shadowRoot.querySelector(".banner").innerHTML = rows.length
      ? `<div class="alert ${open ? "" : "quiet"}"><ha-icon icon="mdi:bell-ring"></ha-icon><span>${rows.join("")}</span>${
          this._ack && open ? `<button type="button" class="ack">${T.ack}</button>` : ""
        }</div>`
      : "";
  }

  _call(domain, service, entityId, data = {}) {
    return this._hass.callService(domain, service, { entity_id: entityId, ...data });
  }

  _fail(err) {
    this.dispatchEvent(
      new CustomEvent("hass-notification", {
        detail: { message: err?.message || String(err) },
        bubbles: true,
        composed: true,
      }),
    );
  }

  /** Connecting takes a few seconds, and the switch only reports "on" once it is done. */
  async _toggleConnection() {
    // A second tap while connecting would disconnect again, so it is ignored.
    if (this._connecting) return;
    const turnOn = this._hass.states[this._connection]?.state !== "on";
    this._connecting = turnOn;
    if (turnOn) this._render();
    try {
      await this._call("switch", turnOn ? "turn_on" : "turn_off", this._connection);
    } catch (err) {
      this._fail(err);
    }
    this._connecting = false;
    this._render();
  }

  async _acknowledge() {
    if (!this._ack) return;
    try {
      await this._call("button", "press", this._ack);
      this._probes.filter((p) => this._alarm(p)).forEach((p) => this._acked.add(p.alarm));
      this._render();
    } catch (err) {
      this._fail(err);
    }
  }

  _selectedProbe() {
    return this._probes?.find((p) => p.entity === this._selected);
  }

  _newDraft() {
    const probe = this._selectedProbe();
    if (!probe) return null;
    const { low, target } = this._limits(probe);
    return {
      mode: low === null ? "fixed" : "range",
      low: low ?? "",
      target: target ?? "",
      message: "",
    };
  }

  _readDraft() {
    const root = this.shadowRoot.querySelector(".editor");
    for (const key of ["low", "target"]) {
      const input = root.querySelector(`input[name="${key}"]`);
      if (input) this._draft[key] = input.value;
    }
  }

  _offline(probe) {
    const target = this._hass.states[probe?.target];
    return !target || target.state === "unavailable";
  }

  _renderEditor() {
    const el = this.shadowRoot.querySelector(".editor");
    const probe = this._selectedProbe();
    if (!probe || !probe.target) {
      el.innerHTML = "";
      return;
    }
    this._draft ||= this._newDraft();
    const d = this._draft;
    const target = this._hass.states[probe.target];
    const offline = this._offline(probe);
    this._wasOffline = offline;
    const unit = escapeHtml(target?.attributes?.unit_of_measurement || "°C");
    const max = target?.attributes?.max ?? 300;
    const range = d.mode === "range" && probe.low;
    const field = (key, label) => `
      <label><span class="field"><input name="${key}" type="number" inputmode="numeric" min="0" max="${max}" step="1"
        value="${escapeHtml(d[key])}"><span>${unit}</span></span>${label}</label>`;
    el.innerHTML = `
      <div class="panel">
        <div class="tabs">
          ${probe.low ? `<button type="button" class="tab ${range ? "active" : ""}" data-mode="range">${T.rangeTab}</button>` : ""}
          <button type="button" class="tab ${range ? "" : "active"}" data-mode="fixed">${T.fixedTab}</button>
        </div>
        ${this._presetSelect(d, unit)}
        <div class="fields">${range ? field("low", T.min) + field("target", T.max) : field("target", T.target)}</div>
        <div class="buttons">
          <button type="button" class="set" ${offline || d.busy ? "disabled" : ""}>${T.set}</button>
          <button type="button" class="clear" ${offline || d.busy ? "disabled" : ""}>${T.clear}</button>
        </div>
        <div class="message">${escapeHtml(offline ? T.offline : d.message)}</div>
        ${this._swatches(probe)}
      </div>`;
    this._markColor();
  }

  _swatches(probe) {
    if (!probe.colorSelect || probe.fixedColor) return "";
    const buttons = Object.entries(COLORS)
      .map(([key, hex]) => `<button type="button" class="swatch" data-color="${key}" style="background:${hex}" title="${T.colors[key]}" aria-label="${T.colors[key]}"></button>`)
      .join("");
    return `<div class="swatches"><span>${T.color}</span>${buttons}</div>`;
  }

  // Updated in place, so picking a colour does not rebuild the input fields.
  _markColor() {
    const current = this._hass.states[this._selectedProbe()?.colorSelect]?.state;
    this.shadowRoot.querySelectorAll(".swatch").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.color === current)));
  }

  _presetSelect(draft, unit) {
    const fahrenheit = unit.includes("F");
    const groups = PRESETS.map((meat, m) => {
      const options = meat.levels.map(([key, celsius, imperial], l) => {
        const [min, goal, max] = fahrenheit ? imperial : celsius;
        const value = `${m}-${l}`;
        const temps = draft.mode === "range" ? `${min}–${max}` : goal;
        return `<option value="${value}" ${draft.preset === value ? "selected" : ""}>${escapeHtml(DONENESS[key])} · ${temps} ${unit}</option>`;
      });
      return `<optgroup label="${meat[lang]}">${options.join("")}</optgroup>`;
    });
    return `<select class="preset" aria-label="${T.preset}"><option value="">${T.preset}</option>${groups.join("")}</select>`;
  }

  /** Put the chosen core temperature into the fields; nothing is sent yet. */
  _applyPreset() {
    const d = this._draft;
    if (!d.preset) return;
    const probe = this._selectedProbe();
    const [m, l] = d.preset.split("-").map(Number);
    const [, celsius, imperial] = PRESETS[m].levels[l];
    const unit = this._hass.states[probe.target]?.attributes?.unit_of_measurement || "°C";
    const [min, goal, max] = unit.includes("F") ? imperial : celsius;
    if (d.mode === "range" && probe.low) {
      d.low = min;
      d.target = max;
    } else d.target = goal;
    d.message = T.presetFilled;
  }

  async _clear(probe) {
    if (probe.clear) return this._call("button", "press", probe.clear);
    if (probe.low) await this._call("number", "set_value", probe.low, { value: 0 });
    return undefined;
  }

  async _run(action) {
    const draft = this._draft;
    draft.busy = true;
    draft.message = T.saving;
    this._renderEditor();
    try {
      await action();
      draft.message = T.saved;
    } catch (err) {
      draft.message = err?.message || String(err);
    }
    draft.busy = false;
    if (this._draft === draft) this._renderEditor();
  }

  async _save() {
    const probe = this._selectedProbe();
    if (!probe || !this._draft || this._draft.busy) return;
    this._readDraft();
    const d = this._draft;
    const range = d.mode === "range" && probe.low;
    const max = this._hass.states[probe.target]?.attributes?.max ?? 300;
    const parse = (v) => {
      const n = Number(v);
      return String(v).trim() !== "" && Number.isInteger(n) && n >= 0 && n <= max ? n : null;
    };
    const high = parse(d.target);
    const low = range ? parse(d.low) : null;
    let problem = "";
    if (high === null || (range && low === null)) problem = T.invalid.replace("{max}", max);
    else if (range && low >= high) problem = T.order;
    if (problem) {
      d.message = problem;
      this._renderEditor();
      return;
    }
    await this._run(async () => {
      // Clear first, so old limits cannot conflict with the new ones.
      await this._clear(probe);
      await this._call("number", "set_value", probe.target, { value: high });
      // 0 means "no lower limit".
      if (range && low > 0) await this._call("number", "set_value", probe.low, { value: low });
    });
  }

  async _clearLimits() {
    const probe = this._selectedProbe();
    if (!probe?.clear || !this._draft || this._draft.busy) return;
    await this._run(async () => {
      await this._clear(probe);
      this._draft.low = this._draft.target = "";
    });
  }

  async _toggle(entityId) {
    if (!entityId) return;
    this._selected = this._selected === entityId ? null : entityId;
    this._draft = null;
    this.shadowRoot.querySelector(".editor").innerHTML = "";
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
    const name = escapeHtml(probe.name || `${T.probe} ${probe.number}`);
    const span = hours === 1 ? T.lastHour : T.lastHours.replace("{hours}", hours);

    let body;
    if (this._error) {
      body = `<div class="empty">${T.historyError}: ${escapeHtml(this._error)}</div>`;
    } else if (this._loading && !this._history[probe.entity]) {
      body = `<div class="empty">${T.loading}</div>`;
    } else {
      body = chartSvg(
        this._history[probe.entity] || [],
        t && isNumber(t.state) ? Number(t.state) : null,
        hours,
        unit,
        probe.color,
        Number(hass.states[probe.low]?.state) || null,
      );
    }

    el.innerHTML = `
      <div class="graph-header" style="--probe-color:${probe.color}">
        <span class="graph-title">${name} · ${span}</span>
        <span class="actions">
          <ha-icon-button class="more-info" label="${T.moreInfo}"><ha-icon icon="mdi:information-outline"></ha-icon></ha-icon-button>
          <ha-icon-button class="close" label="${T.close}"><ha-icon icon="mdi:close"></ha-icon></ha-icon-button>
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

/** Round gauge: 270 degrees, the range or target in green, the reading in the probe colour. */
function dialSvg(value, low, target, unit, color) {
  const top = Math.max(value ?? 0, target ?? 0);
  const max = Math.max(100, Math.ceil((top * 1.15) / 50) * 50);
  const point = (v, r) => {
    const a = ((135 + (Math.max(0, Math.min(max, v)) / max) * 270) * Math.PI) / 180;
    return `${(60 + r * Math.cos(a)).toFixed(1)},${(60 + r * Math.sin(a)).toFixed(1)}`;
  };
  const arc = (from, to, r, cls, stroke) => {
    const large = ((to - from) / max) * 270 > 180 ? 1 : 0;
    return `<path class="${cls}" ${stroke ? `stroke="${stroke}"` : ""} d="M${point(from, r)}A${r},${r} 0 ${large} 1 ${point(to, r)}"/>`;
  };
  let limits = "";
  if (target !== null && low !== null) limits = arc(low, target, 54, "zone");
  else if (target !== null) limits = arc(Math.max(0, target - max * 0.02), Math.min(max, target + max * 0.02), 54, "zone");
  const label = (v, text = formatNumber(v), r = 34) => {
    const [x, y] = point(v, r).split(",");
    return `<text class="mark" x="${x}" y="${y}">${text}</text>`;
  };
  // A narrow range has no room for two numbers, so it gets one label in the middle.
  let marks = target !== null ? label(target) : "";
  if (low !== null && target !== null) {
    marks = (target - low) / max < 0.18
      ? label((low + target) / 2, `${formatNumber(low)}–${formatNumber(target)}`, 28)
      : label(low) + marks;
  } else if (low !== null) marks = label(low);
  return `
    <svg class="dial" viewBox="0 0 120 112">
      ${arc(0, max, 45, "track")}
      ${value !== null && value > 0 ? arc(0, Math.min(value, max), 45, "value", color) : ""}
      ${limits}
      ${marks}
      <text class="temp" x="60" y="68">${value === null ? "--" : formatNumber(value)}</text>
      <text class="unit" x="60" y="84">${escapeHtml(unit)}</text>
    </svg>`;
}

/** Build an SVG line chart of [{t, v}] over the last `hours`. */
function chartSvg(points, target, hours, unit, color, low) {
  const W = 600;
  const H = 220;
  const pad = { l: 44, r: 12, t: 12, b: 24 };
  const end = Date.now();
  const start = end - hours * 3600 * 1000;
  const valid = points.filter((p) => Number.isFinite(p.v));
  if (!valid.length) {
    return `<div class="empty">${T.noReadings}</div>`;
  }

  const values = valid.map((p) => p.v);
  if (target !== null) values.push(target);
  if (low !== null) values.push(low);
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
    const label = i === 4 ? T.now : formatTime(new Date(t));
    const anchor = i === 0 ? "start" : i === 4 ? "end" : "middle";
    timeLabels.push(`<text class="axis" x="${x(t)}" y="${H - 6}" text-anchor="${anchor}">${label}</text>`);
  }

  const targetLine =
    target !== null
      ? `<line class="target" x1="${pad.l}" x2="${W - pad.r}" y1="${y(target)}" y2="${y(target)}"/>` +
        `<text class="target-label" x="${W - pad.r - 4}" y="${y(target) - 4}" text-anchor="end">${T.targetLine} ${formatNumber(target)}${escapeHtml(unit)}</text>`
      : "";

  const nums = valid.map((p) => p.v);
  const last = valid[valid.length - 1];
  const summary = `
    <div class="summary">
      <span>${T.current} <b>${formatNumber(last.v)}${escapeHtml(unit)}</b></span>
      <span>Min <b>${formatNumber(Math.min(...nums))}${escapeHtml(unit)}</b></span>
      <span>Max <b>${formatNumber(Math.max(...nums))}${escapeHtml(unit)}</b></span>
      ${rateText(valid, unit)}
    </div>`;

  return `
    <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${T.graph}">
      ${ticks.join("")}${low !== null ? `<line class="target" x1="${pad.l}" x2="${W - pad.r}" y1="${y(low)}" y2="${y(low)}"/>` : ""}${targetLine}${lines}${timeLabels.join("")}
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
  return `<span>${T.rate} <b>${sign}${formatNumber(per10)}${escapeHtml(unit)}/10 min</b></span>`;
}

function batteryIcon(level) {
  const rounded = Math.max(1, Math.min(10, Math.round(level / 10))) * 10;
  return rounded === 100 ? "mdi:battery" : `mdi:battery-${rounded}`;
}

function formatNumber(value) {
  const n = Number(value);
  return n.toLocaleString(lang, { maximumFractionDigits: 1, useGrouping: false });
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
  .tools { display: flex; align-items: center; gap: 4px; }
  button { font: inherit; color: inherit; cursor: pointer; }
  button[hidden] { display: none; }
  button:disabled { opacity: 0.4; cursor: default; }
  .icon { background: none; border: 0; padding: 6px; border-radius: 50%; color: var(--secondary-text-color); }
  .bt.connecting { color: var(--primary-color, #1c7ed6); animation: blink 0.6s ease-in-out infinite alternate; }
  .bt.waiting { opacity: 0.45; }
  @keyframes blink { to { opacity: 0.25; } }
  .sound.on, .bt.on { color: var(--primary-color, #1c7ed6); }
  .alert { display: flex; align-items: center; gap: 10px; padding: 10px 12px; margin-bottom: 10px; border-radius: 12px;
    background: var(--error-color, #c92a2a); color: #fff; font-weight: 500; }
  .alert > span { flex: 1; }
  .alert.quiet { opacity: 0.65; }
  .ack { background: #fff; color: #c92a2a !important; border: 0; border-radius: 8px; padding: 8px 14px; font-weight: 600; }
  .tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 8px; }
  .tile { cursor: pointer; border-radius: 12px; padding: 10px 8px; text-align: center;
    background: var(--secondary-background-color, rgba(127,127,127,0.1));
    border: 2px solid transparent; outline: none; }
  .tile:hover, .tile:focus-visible { border-color: color-mix(in srgb, var(--probe-color) 50%, transparent); }
  .tile.selected { border-color: var(--probe-color); }
  .tile.unplugged { opacity: 0.55; }
  .tile.alarm { border-color: var(--error-color, #c92a2a); animation: pulse 1s ease-in-out infinite alternate; }
  .tile.alarm.acked { animation: none; }
  @keyframes pulse { to { background: color-mix(in srgb, var(--error-color, #c92a2a) 25%, transparent); } }
  .tile .name { font-size: 0.85em; color: var(--secondary-text-color); }
  .tile .status { font-size: 0.8em; color: var(--secondary-text-color); }
  .tile.alarm .status { color: var(--error-color, #c92a2a); font-weight: 600; }
  .dial { max-width: 180px; margin: 0 auto; }
  .dial path { fill: none; stroke-linecap: round; }
  .dial .track { stroke: var(--divider-color, rgba(127,127,127,0.25)); stroke-width: 9; }
  .dial .value { stroke-width: 9; }
  .dial .zone { stroke: var(--success-color, #2fbf71); stroke-width: 6; stroke-linecap: butt; }
  .dial text { text-anchor: middle; }
  .dial .temp { font-size: 30px; font-weight: 600; fill: var(--primary-text-color); }
  .dial .unit, .dial .mark { font-size: 10px; fill: var(--secondary-text-color); }
  .panel { margin-top: 12px; border: 1px solid var(--divider-color, rgba(127,127,127,0.25)); border-radius: 12px; overflow: hidden; }
  .tabs { display: flex; }
  .tab { flex: 1; padding: 10px; border: 0; background: var(--secondary-background-color, rgba(127,127,127,0.1)); }
  .tab.active { background: none; font-weight: 600; box-shadow: inset 0 -2px var(--primary-color, #1c7ed6); }
  .fields { display: flex; justify-content: center; gap: 16px; padding: 14px 12px 0; }
  .fields label { display: flex; flex-direction: column; align-items: center; gap: 4px; color: var(--secondary-text-color); }
  .field { display: flex; align-items: flex-start; border: 2px solid color-mix(in srgb, var(--success-color, #2fbf71) 45%, transparent); border-radius: 12px; padding: 6px 8px; }
  .field input { width: 3.2em; border: 0; background: none; color: var(--primary-text-color); font: inherit; font-size: 2em; text-align: center; outline: none; }
  .buttons { display: flex; justify-content: center; gap: 10px; padding: 12px; }
  .buttons button { border: 1px dashed currentColor; border-radius: 8px; background: none; padding: 10px 22px; }
  .message { text-align: center; padding: 0 12px 10px; color: var(--secondary-text-color); font-size: 0.9em; }
  .message:empty { display: none; }
  .preset { display: block; box-sizing: border-box; width: calc(100% - 24px); margin: 12px 12px 0; padding: 10px; font: inherit;
    border: 1px solid var(--divider-color, rgba(127,127,127,0.25)); border-radius: 8px;
    background: var(--card-background-color, var(--ha-card-background, transparent)); color: var(--primary-text-color); }
  .preset option, .preset optgroup { background: var(--card-background-color, #fff); color: var(--primary-text-color, #212121); }
  .swatches { display: flex; justify-content: center; align-items: center; gap: 12px; padding: 10px; color: var(--secondary-text-color);
    border-top: 1px solid var(--divider-color, rgba(127,127,127,0.25)); }
  .swatch { width: 28px; height: 28px; border-radius: 50%; border: 0; padding: 0; }
  .swatch[aria-pressed="true"] { box-shadow: 0 0 0 2px var(--card-background-color, #fff), 0 0 0 4px var(--primary-text-color); }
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
    setLanguage(this._hass.locale?.language || this._hass.language);
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (s) =>
        ({ device: "iGrill", title: T.title, hours: T.hours })[s.name];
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
    description: (navigator.language?.startsWith("de") ? STRINGS.de : STRINGS.en).description,
    preview: true,
    documentationURL: "https://github.com/tastyfrankfurt/igrill2-bt#dashboard-card",
  });
  console.info(`%c IGRILL-CARD %c ${CARD_VERSION} `, "background:#e8590c;color:#fff", "");
}
