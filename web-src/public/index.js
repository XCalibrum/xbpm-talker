// SPDX-License-Identifier: Apache-2.0
/**
 * Strona rozmowy (`web/public.js`), bez Reacta. Tekst od gościa i z modelu trafia na stronę tylko przez
 * `textContent`. Rozmowa na zmianę: słuchanie w przeglądarce, rozpoznawanie, reżyser i głos na serwerze.
 */
import { createListener, createResampler, encodeWav } from "./audio";
import { ICONS, LOOK, screenLook, visibleBlocks } from "./look";
import { CSS } from "./style";
import { TEXTS } from "./texts";

const IDLE_END_MS = 90_000;
/** co tyle strona sama sprawdza, czy rozmowa jest już dostępna */
const RECHECK_MS = 30_000;
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key in node && typeof value !== "string") node[key] = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

/** Twarz agenta: obrazek autora albo ikona. */
function face(look, size) {
  if (look.image) return el("img", { class: "tk-face", src: look.image, alt: "" });
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  for (const [k, v] of Object.entries({ width: size, height: size, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" }))
    svg.setAttribute(k, v);
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", ICONS[look.icon] ?? ICONS.mic);
  svg.append(path);
  return svg;
}

class HttpError extends Error {
  constructor(status) {
    super(`HTTP ${status}`);
    this.status = status;
  }
}

/**
 * `embedded`: strona rozmowy jako element innej strony (tło tylko pod nią). `session`: stały klucz sesji gościa, gdy
 * token zmienia się przy każdym otwarciu. `preview`: podgląd w edytorze, bez serwera i mikrofonu, patrz `preview.js`.
 */
export function mount(element, { api, token, locale, embedded = false, session = "", preview = null }) {
  let texts = TEXTS[String(locale).startsWith("pl") ? "pl" : "en"];
  const t = (key, values = {}) => Object.entries(values).reduce((s, [k, v]) => s.replace(`{${k}}`, v), texts[key]);
  const content = el("div", { class: "tk-body" });
  const root = el("div", { class: "tk", "data-embedded": embedded || Boolean(preview) }, el("div", { class: "tk-back" }), content);
  element.append(el("style", {}, CSS), root);

  // dla zalogowanych te same trasy, token w nagłówku
  let base = api;
  let headers = {};
  let info = null;
  let talk = null; // trwająca rozmowa
  let gone = false;
  let recheck = null; // czekanie na powrót niedostępnej rozmowy

  // sesja gościa tylko w tej karcie przeglądarki, jak w formularzach XBPM
  const sessionKey = `xbpm.guest.${session || token}`;
  const guestSession = () => sessionStorage.getItem(sessionKey);

  const request = async (path, { body, raw, extra, keepalive } = {}) => {
    const session = guestSession();
    const options = {
      method: body !== undefined || raw ? "POST" : "GET",
      headers: { ...headers, ...(session ? { "X-XBPM-Guest": session } : {}), ...extra },
      keepalive,
    };
    if (body !== undefined) {
      options.body = JSON.stringify(body);
      options.headers["Content-Type"] = "application/json";
    } else if (raw) {
      options.body = raw;
      options.headers["Content-Type"] = "audio/wav";
    }
    const response = await fetch(base + path, options);
    if (!response.ok) throw new HttpError(response.status);
    return response;
  };
  const json = async (path, options) => (await request(path, options)).json();

  // replaceChildren wypisuje brakujący element jako tekst „undefined"
  const screen = (...children) => content.replaceChildren(...children.filter(Boolean));
  const look = () => ({ ...LOOK, ...info?.look });
  const heading = () => el("h1", {}, info.title);
  /** Elementy ekranu w kolejności autora, bez ukrytych i pustych. */
  const arranged = (name, parts) => {
    const at = screenLook(look(), name);
    const text = (name !== "start" && at.screens?.[name]?.intro) || info.intro;
    const all = { title: heading(), intro: text ? el("p", { class: "tk-intro" }, text) : null, ...parts };
    if (!preview) return visibleBlocks(at).map((key) => all[key]);
    // w podglądzie pusty element ma opis zamiast treści
    const shown = (key) => all[key] ?? (key in parts || key === "intro" ? preview.empty?.[key] && el("p", { class: "tk-card tk-muted" }, preview.empty[key]) : null);
    return visibleBlocks(at).map((key) => shown(key) && preview.block(key, shown(key)));
  };
  const alert = (text) => el("p", { class: "tk-alert", role: "alert" }, text);
  const show = (value, { type, labels }) => {
    if (value === undefined || value === null || value === "") return null;
    if (type === "boolean") return value ? t("yes") : t("no");
    if (type === "date") {
      const [y, m, d] = String(value).split("-").map(Number);
      return new Intl.DateTimeFormat(info.language === "en" ? "en-GB" : info.language, { dateStyle: "long" }).format(new Date(y, m - 1, d));
    }
    return String(labels?.[value] ?? value);
  };

  function form(values) {
    if (!info.fields.length) return null;
    const cells = new Map();
    const row = (field) => {
      const cell = el("dd", { "data-empty": "true", "data-key": field.key }, t("empty"));
      cells.set(field.key, { cell, field });
      return el("div", {}, el("dt", {}, field.required ? `${field.name} (${t("required")})` : field.name), cell);
    };
    const body = el("div");
    // sekcje ekranu, a pola spoza nich na końcu; te same komórki przechodzą między ekranami
    const rows = new Map(info.fields.map((f) => [f.key, row(f)]));
    const arrange = (name) => {
      const groups = (screenLook(look(), name).sections ?? []).map((s) => ({ ...s, keys: s.fields.filter((key) => rows.has(key)) })).filter((s) => s.keys.length);
      const placed = new Set(groups.flatMap((s) => s.keys));
      const rest = info.fields.map((f) => f.key).filter((key) => !placed.has(key));
      if (rest.length) groups.push({ title: "", columns: 0, keys: rest });
      body.replaceChildren(
        ...groups.flatMap((s) => {
          const list = el("dl", s.columns ? { "data-columns": s.columns } : {});
          list.append(...s.keys.map((key) => rows.get(key)));
          return [s.title && el("h3", {}, s.title), list].filter(Boolean);
        }),
      );
    };
    const update = (next) => {
      for (const [key, { cell, field }] of cells) {
        const text = show(next[key], field);
        if (text === null || (cell.textContent === text && cell.dataset.empty === "false")) continue;
        cell.textContent = text;
        cell.dataset.empty = "false";
        cell.classList.remove("tk-new");
        void cell.offsetWidth; // ponowne uruchomienie animacji
        cell.classList.add("tk-new");
      }
    };
    update(values);
    const node = el("section", { class: "tk-card", "aria-label": t("form"), "aria-live": "polite" }, el("h2", {}, t("form")), body);
    return { node, update, arrange };
  }

  // ------------------------------------------------------------ ekrany

  const startFields = () => {
    const made = form({});
    made?.arrange("start");
    return made?.node;
  };

  function intro(problem = "") {
    const pill = look().button === "pill";
    const label = look().start_label || t("start");
    const start = el("button", { type: "button", class: "tk-start", disabled: !preview, "data-shape": look().button, "aria-label": label, title: label, onclick: () => !preview && begin() }, face(look(), pill ? 24 : 44), pill && el("span", {}, label));
    // własny tekst autora albo domyślny, z tymi samymi znacznikami {days} i {minutes}
    const values = { days: info.keep_days, minutes: Math.round(info.max_seconds / 60) };
    const words = (own, key) => (own ? Object.entries(values).reduce((s, [k, v]) => s.replaceAll(`{${k}}`, v), own) : t(key, values));
    const consent = el("input", { type: "checkbox", onchange: (e) => (start.disabled = !e.target.checked) });
    screen(
      problem && alert(problem),
      ...arranged("start", { fields: startFields(), talk: el(
        "section",
        { class: "tk-card tk-center" },
        el("p", {}, el("strong", {}, words(look().notice, "notice"))),
        el("p", { class: "tk-muted" }, words(look().data_note, "data")),
        el("label", { class: "tk-consent" }, consent, el("span", {}, words(look().consent, "consent"))),
        start,
        !pill && look().start_label && el("p", { class: "tk-label", "aria-hidden": "true" }, look().start_label),
        el("p", { class: "tk-muted" }, words(look().hint, "minutes")),
      ) }),
      info.guest && el("p", { class: "tk-muted" }, t("signed_in", { email: info.guest.email }), " ", el("button", { type: "button", onclick: signOut }, t("sign_out"))),
    );
  }

  /** Przed rozmową dla gości: e-mail i kod jednorazowy. */
  function gate(problem = "") {
    const link = new URLSearchParams(window.location.hash.slice(1));
    const email = el("input", { type: "email", autocomplete: "email", required: true, value: link.get("e") ?? "" });
    const code = el("input", { type: "text", autocomplete: "one-time-code", required: true, placeholder: "XXXX-XXXX", value: link.get("k") ?? "" });
    email.value = link.get("e") ?? "";
    code.value = link.get("k") ?? "";
    const note = el("p", { class: "tk-muted", role: "status" });
    const error = el("p", { class: "tk-alert", role: "alert", hidden: true });
    const fail = (e, fallback) => {
      error.textContent = t(e.status === 429 ? "too_many" : e.status === 401 ? fallback : "offline");
      error.hidden = false;
    };
    const enter = el("button", { type: "submit" }, t("enter"));
    const send = async () => {
      error.hidden = true;
      note.textContent = "";
      if (!email.value.trim()) return email.focus();
      try {
        await request("/guest/code", { body: { email: email.value } });
        note.textContent = t("code_sent");
      } catch (e) {
        fail(e, "bad_code");
      }
    };
    const submit = async (event) => {
      event.preventDefault();
      error.hidden = true;
      if (!email.value.trim() || !code.value.trim()) return (email.value.trim() ? code : email).focus();
      enter.disabled = true;
      try {
        const found = await json("/guest/login", { body: { email: email.value, code: code.value } });
        sessionStorage.setItem(sessionKey, found.token);
        // kod działa raz, więc nie zostaje w adresie
        if (window.location.hash) window.history.replaceState(window.history.state, "", window.location.pathname + window.location.search);
        await load();
      } catch (e) {
        enter.disabled = false;
        fail(e, "bad_code");
      }
    };
    screen(
      el("h1", {}, info.title),
      problem && alert(problem),
      el(
        "form",
        { class: "tk-card tk-gate", onsubmit: submit, novalidate: true },
        el("label", {}, el("span", {}, t("email")), email),
        el("label", {}, el("span", {}, t("code")), code),
        error,
        note,
        el("div", { class: "tk-row" }, enter, info.can_send && el("button", { type: "button", onclick: send }, t("send_code"))),
      ),
    );
  }

  async function signOut() {
    await request("/guest/logout", { body: {} }).catch(() => {});
    sessionStorage.removeItem(sessionKey);
    await load();
  }

  function message(text, ...more) {
    screen(info ? heading() : null, alert(text), ...more);
  }

  /** Nie da się teraz rozmawiać (np. serwer mowy nie odpowiada). Teksty autora albo domyślne. */
  function off() {
    clearTimeout(recheck);
    const retry = el("button", { type: "button", onclick: () => load() }, t("retry"));
    screen(
      heading(),
      el(
        "section",
        { class: "tk-card tk-center", role: "status" },
        el("div", { class: "tk-orb", "data-state": "ended", "aria-hidden": "true" }, face(look(), 40)),
        el("h2", {}, look().off_title || t("off_title")),
        el("p", { class: "tk-intro" }, look().off_text || t("off_text")),
        retry,
      ),
    );
    // po cichu, bez „Wczytuję”: ekran zmienia się dopiero, gdy rozmowa wróci
    const check = async () => {
      const found = await json("").catch(() => null);
      if (gone) return;
      if (found && found.available !== false) return load();
      recheck = setTimeout(check, RECHECK_MS);
    };
    recheck = setTimeout(check, RECHECK_MS);
  }

  /** Błąd w trakcie rozmowy: gdy rozmowa przestała być dostępna, kończy ją i pokazuje to. */
  async function wentOff(current) {
    const found = await json("").catch(() => null);
    if (talk !== current || found?.available !== false) return false;
    release(current);
    talk = null;
    info = found;
    off();
    return true;
  }

  // ------------------------------------------------------------ rozmowa

  async function microphone() {
    if (!navigator.mediaDevices?.getUserMedia || !window.AudioWorkletNode) throw new Error("insecure");
    try {
      return await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
    } catch (e) {
      throw new Error(e?.name === "NotAllowedError" || e?.name === "SecurityError" ? "denied" : "no_mic");
    }
  }

  function view() {
    const orb = el("div", { class: "tk-orb", "data-state": "connecting", "aria-hidden": "true" }, face(look(), 40));
    const state = el("p", { class: "tk-state", role: "status" }, t("connecting"));
    const note = el("p", { class: "tk-muted", role: "status" });
    const controls = el("div", { class: "tk-center" });
    const log = el("ul", { class: "tk-log", "aria-live": "polite" });
    const fields = form({});
    const stop = el("button", { type: "button", onclick: () => finish("guest") }, look().end_button || t("end"));
    controls.append(stop);
    const parts = {
      talk: el("section", { class: "tk-card tk-center" }, orb, state, note, controls),
      captions: el("section", { class: "tk-card", "aria-label": t("captions") }, el("h2", {}, t("captions")), log),
      fields: fields?.node,
    };
    const layout = (name) => {
      fields?.arrange(name);
      screen(...arranged(name, parts));
    };
    layout(preview?.screen === "end" ? "end" : "talk");
    if (!preview) stop.focus();
    return {
      controls,
      stop,
      layout,
      note: (text) => (note.textContent = text),
      state(name) {
        orb.dataset.state = name;
        state.textContent = t(name);
      },
      caption(who, text) {
        const line = el("span", {}, text);
        log.append(el("li", { "data-who": who }, el("span", { class: "tk-who" }, t(who === "guest" ? "you" : "agent")), line));
        log.scrollTop = log.scrollHeight;
        return line;
      },
      scroll: () => (log.scrollTop = log.scrollHeight),
      values: (next) => fields?.update(next),
    };
  }

  async function begin() {
    let stream = null;
    let context = null;
    try {
      // kontekst powstaje od razu po kliknięciu, inaczej przeglądarka go wstrzyma
      context = new AudioContext();
      stream = await microphone();
      await context.resume();
      await context.audioWorklet.addModule(`${api}/worklet`);
    } catch (e) {
      stream?.getTracks().forEach((track) => track.stop());
      void context?.close();
      return intro(t(["insecure", "denied", "no_mic"].includes(e.message) ? e.message : "offline"));
    }
    const current = {
      stream,
      context,
      view: view(),
      listener: createListener(),
      generation: 0, // które odtwarzanie jest aktualne
      asked: 0, // która prośba o odpowiedź jest aktualna
      playing: null, // { turn, index, stop }
      heard: "",
      busy: 0,
      checking: false, // serwer czeka na proces
      held: null,
      over: false,
      timers: [],
      idleSince: Date.now(),
    };
    talk = current;

    const resample = createResampler(context.sampleRate);
    const source = context.createMediaStreamSource(stream);
    const capture = new AudioWorkletNode(context, "talker-capture");
    const silent = context.createGain();
    silent.gain.value = 0;
    source.connect(capture).connect(silent).connect(context.destination);
    capture.port.onmessage = (e) => onSamples(current, resample(e.data));
    stream.getAudioTracks()[0].addEventListener("ended", () => talk === current && !current.over && finish("error", t("mic_lost")));

    try {
      const started = await json("/start", { body: { consent: true } });
      if (talk !== current) return;
      current.session = started.session;
      current.timers.push(setTimeout(() => answer(current), started.max_seconds * 1000 + 500));
      current.timers.push(
        setInterval(() => {
          if (current.busy || current.checking || current.playing || current.listener.active) current.idleSince = Date.now();
          else if (Date.now() - current.idleSince > IDLE_END_MS) finish("silence");
        }, 1000),
      );
      current.timers.push(
        setInterval(() => {
          if (current.checking && !current.busy && !current.playing && !current.held && !current.listener.active) void answer(current);
        }, 1500),
      );
      await play(current, started);
    } catch (e) {
      if (talk !== current) return;
      release(current);
      talk = null;
      if (e.status === 401 && info.access === "guest") return expired();
      if (e.status === 409) return load();
      intro(t(e.status === 429 ? "limit" : e.status === 404 ? "missing" : e.status === 401 ? "login" : "offline"));
    }
  }

  function expired() {
    sessionStorage.removeItem(sessionKey);
    void load(t("session_over"));
  }

  /** Czym zajmuje się agent, gdy akurat nie mówi. */
  const resting = (current) => (current.listener.active ? "hearing" : current.busy ? "thinking" : current.checking ? "checking" : "listening");

  function onSamples(current, chunk) {
    if (talk !== current || current.over || !current.session) return;
    const event = current.listener.push(chunk, current.playing !== null);
    if (!event) return;
    if (event.type === "start") {
      if (current.playing) interrupt(current);
      current.view.state("hearing");
      current.view.note("");
    } else if (event.type === "end") {
      void say(current, encodeWav(event.chunks));
    } else {
      // krótki hałas: wracamy do tego, co było
      if (current.held) void play(current, current.held);
      else current.view.state(resting(current));
    }
  }

  function interrupt(current) {
    const { turn, index, stop } = current.playing;
    current.playing = null;
    current.heard = `${turn}:${index}`;
    stop();
  }

  async function play(current, data) {
    const { turn, sentences } = data.reply;
    current.held = null;
    const generation = ++current.generation;
    const stale = () => talk !== current || current.generation !== generation;
    let cut = false;
    let node = null;
    let finished = null;
    const playing = {
      turn,
      index: -1,
      stop: () => {
        cut = true;
        current.generation++;
        node?.stop();
        finished?.();
      },
    };
    current.playing = playing;
    current.view.values(data.values);
    if (data.ended) current.over = data.ended;
    if (data.checking !== undefined) current.checking = data.checking;
    if (data.handoff) current.view.note(t("handoff"));

    const load = (index) =>
      request("/speak", { body: { session: current.session, turn, index } })
        .then((r) => r.arrayBuffer())
        .then((bytes) => current.context.decodeAudioData(bytes));
    let next = sentences.length ? load(0) : null;
    let line = null;
    for (let index = 0; index < sentences.length; index++) {
      let buffer = null;
      try {
        buffer = await next;
      } catch (e) {
        if (stale()) return;
        if (e.status === 410) break;
        if (e.status === 502 && (await wentOff(current))) return;
      }
      if (stale()) return;
      next = index + 1 < sentences.length ? load(index + 1) : null;
      next?.catch(() => {});
      playing.index = index;
      current.view.state("speaking");
      // napisy idą z głosem, więc przerwana wypowiedź pokazuje tylko to, co padło
      if (line) line.textContent += ` ${sentences[index]}`;
      else line = current.view.caption("agent", sentences[index]);
      current.view.scroll();
      if (buffer) {
        node = current.context.createBufferSource();
        node.buffer = buffer;
        node.connect(current.context.destination);
        await new Promise((resolve) => {
          finished = resolve;
          node.onended = resolve;
          node.start();
        });
      }
      if (cut || stale()) return;
    }
    current.playing = null;
    current.idleSince = Date.now();
    if (current.over) return close(current, current.over);
    current.view.state(resting(current));
  }

  async function say(current, wav) {
    current.view.state("thinking");
    const held = current.held;
    current.held = null;
    let heard = current.heard;
    if (held) heard = `${held.reply.turn}:-1`;
    current.heard = "";
    current.busy++;
    try {
      const found = await retried(current, () =>
        json("/hear", { raw: wav.slice(0), extra: { "X-Talk-Session": current.session, ...(heard ? { "X-Talk-Heard": heard } : {}) } }),
      );
      if (talk !== current) return;
      if (!found.heard) {
        current.view.note(t("not_heard"));
        if (!current.playing) current.view.state("listening");
        return;
      }
      current.view.caption("guest", found.heard);
      await answer(current);
    } catch (e) {
      lost(current, e);
    } finally {
      current.busy--;
    }
  }

  async function answer(current) {
    if (talk !== current || current.over) return;
    const asked = ++current.asked;
    current.busy++;
    try {
      const data = await retried(current, () => json("/reply", { body: { session: current.session } }));
      if (talk !== current || current.asked !== asked) return;
      current.checking = Boolean(data.checking);
      if (!data.reply) {
        current.view.state(current.listener.active ? "hearing" : current.checking ? "checking" : "listening");
        return;
      }
      if (current.listener.active && !data.ended) {
        current.held = data; // gość właśnie mówi: nie wchodzimy mu w słowo
        return;
      }
      if (current.playing) interrupt(current);
      void play(current, data);
    } catch (e) {
      lost(current, e);
    } finally {
      current.busy--;
    }
  }

  async function retried(current, call) {
    try {
      return await call();
    } catch (e) {
      if (e instanceof HttpError && e.status < 500) throw e;
      await new Promise((resolve) => setTimeout(resolve, 1500));
      if (talk !== current) throw e;
      return call();
    }
  }

  async function lost(current, error) {
    if (talk !== current || current.over) return;
    if (error.status >= 500 && (await wentOff(current))) return;
    if (talk !== current) return;
    if (error.status === 401 && info.access === "guest") {
      release(current);
      talk = null;
      return expired();
    }
    if (error.status === 410) return close(current, "error");
    if (error.status === 429) return close(current, "time");
    const again = el("button", { type: "button", onclick: () => {
      again.remove();
      current.view.note("");
      current.view.state("listening");
      void answer(current);
    } }, t("reconnect"));
    current.view.note(t("offline"));
    current.view.controls.prepend(again);
    again.focus();
  }

  function release(current) {
    current.timers.forEach(clearTimeout);
    current.generation++;
    current.playing?.stop();
    current.playing = null;
    current.stream.getTracks().forEach((track) => track.stop());
    void current.context.close().catch(() => {});
  }

  function close(current, reason, problem = "") {
    if (talk !== current) return;
    talk = null;
    current.over = reason;
    release(current);
    if (gone) return;
    const restart = el("button", { type: "button", onclick: () => intro() }, look().again_button || t("again"));
    current.view.layout("end");
    current.view.state("ended");
    current.view.note(problem || (reason === "done" && look().farewell) || t(`end_${reason}`));
    current.view.controls.replaceChildren(restart);
    restart.focus();
  }

  function finish(reason, problem) {
    const current = talk;
    if (!current) return;
    if (current.session) void request("/end", { body: { session: current.session }, keepalive: true }).catch(() => {});
    close(current, reason, problem);
  }

  const leave = () => talk && finish("guest");
  const escape = (e) => e.key === "Escape" && talk && finish("guest");

  // ------------------------------------------------------------ start strony

  async function load(problem = "") {
    clearTimeout(recheck);
    screen(el("p", { class: "tk-muted", role: "status" }, t("loading")));
    try {
      info = await json("");
      texts = TEXTS[info.language] ?? texts;
      if (info.access === "login") {
        base = api.replace(/\/public-x\/([^/]+)\/[^/]+$/, "/x/$1/talk");
        headers = { "X-Talk-Token": token };
        info = await json("");
      }
      content.lang = info.language;
      if (info.available === false) return off();
      if (info.needs_guest) return gate(typeof problem === "string" ? problem : "");
      intro();
    } catch (e) {
      info = null;
      if (e.status === 401) return message(t("login"), el("p", {}, el("a", { href: "/", class: "link" }, t("login_link"))));
      message(
        t(e.status === 404 ? "missing" : "offline"),
        e.status !== 404 && el("button", { type: "button", onclick: () => load() }, t("retry")),
      );
    }
  }
  if (preview) {
    info = preview.info;
    texts = TEXTS[info.language] ?? texts;
    content.lang = info.language;
    if (preview.screen === "start") intro();
    else {
      const shown = view();
      const ended = preview.screen === "end";
      shown.state(ended ? "ended" : "speaking");
      shown.note(ended ? look().farewell || t("end_done") : "");
      if (ended) shown.controls.replaceChildren(el("button", { type: "button" }, look().again_button || t("again")));
      for (const [who, text] of preview.captions) shown.caption(who, text);
      shown.values(preview.values);
    }
    return () => element.replaceChildren();
  }
  window.addEventListener("pagehide", leave);
  window.addEventListener("keydown", escape);
  void load();

  return () => {
    gone = true;
    clearTimeout(recheck);
    leave();
    window.removeEventListener("pagehide", leave);
    window.removeEventListener("keydown", escape);
    element.replaceChildren();
  };
}
