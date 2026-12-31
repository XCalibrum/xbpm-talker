// SPDX-License-Identifier: Apache-2.0
/** Sekcja „Wygląd strony rozmowy”: podgląd prawdziwej strony gościa, w którym elementy się przeciąga i wybiera. */
import { ui } from "@xbpm/sdk";
import { ArrowDown, ArrowUp, ImagePlus, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Captioned } from "./common";
import { mount } from "./public/index";
import { accentOf, ACCENTS, BLOCKS, HIDEABLE, ICONS, LOOK, orderOf } from "./public/look";
import { useTexts } from "./texts";

const SCREENS = ["start", "talk", "end"];
/** Gotowe style: zmieniają kolory, tło i przycisk, nie ruszają treści ani kolejności. */
const STYLES = {
  calm: { accent: "blue", theme: "auto", background: "plain", button: "circle" },
  sea: { accent: "#0e7490", theme: "light", background: "gradient", button: "circle" },
  night: { accent: "#8b5cf6", theme: "dark", background: "glow", button: "circle" },
  warm: { accent: "#c2410c", theme: "light", background: "soft", button: "pill" },
  fresh: { accent: "#15803d", theme: "light", background: "glow", button: "pill" },
  elegant: { accent: "#d4a94e", theme: "dark", background: "plain", button: "pill" },
};
const IMAGE_SIDE = 320;

const EXAMPLES = {
  pl: { text: "Anna Przykładowa", number: 2, amount: "150 zł", date: "2027-01-05", time: "9:30", phone: "600 000 000", email: "anna@example.com", boolean: true, answer: "Chętnie, pasuje mi piątego stycznia rano." },
  en: { text: "Anna Example", number: 2, amount: "£150", date: "2027-01-05", time: "9:30", phone: "07700 900000", email: "anna@example.com", boolean: true, answer: "Yes please, the fifth of January in the morning works for me." },
};

/** Kwadratowy, mały obrazek (środek zdjęcia) jako adres `data:`. */
async function toFace(file) {
  const bitmap = await createImageBitmap(file);
  const side = Math.min(bitmap.width, bitmap.height);
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = Math.min(IMAGE_SIDE, side);
  canvas.getContext("2d").drawImage(bitmap, (bitmap.width - side) / 2, (bitmap.height - side) / 2, side, side, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  return canvas.toDataURL("image/webp", 0.85);
}

export function moved(order, key, target, after) {
  if (key === target) return order;
  const next = order.filter((k) => k !== key);
  next.splice(next.indexOf(target) + (after ? 1 : 0), 0, key);
  return next;
}

function Preview({ value, screen, selected, onSelect, onOrder, days, minutes }) {
  const t = useTexts();
  const box = useRef(null);
  const latest = useRef({});
  latest.current = { onSelect, onOrder };
  const { page, language } = value;
  const example = EXAMPLES[language] ?? EXAMPLES.pl;
  const fields = value.fields.filter((f) => f.name.trim()).map((f) => ({ key: `r${f.row}`, name: f.name, type: f.type, required: f.required, sample: f.type === "choice" ? f.options_text.split("\n")[0] : example[f.type] }));
  const state = JSON.stringify([page, screen, selected, language, value.name, value.greeting, fields, days, minutes]);

  useEffect(() => {
    const host = box.current;
    const order = orderOf(page);
    let dragged = "";
    const block = (key, node) => {
      const wrap = document.createElement("div");
      node.inert = true; // przyciski w podglądzie nic nie robią, kliknięcie wybiera element
      wrap.append(node);
      Object.assign(wrap, { className: "tk-pick", draggable: true, tabIndex: 0 });
      wrap.dataset.key = key;
      wrap.setAttribute("role", "button");
      wrap.setAttribute("aria-label", t(`block_${key}`));
      wrap.setAttribute("aria-pressed", String(key === selected));
      const after = (e) => {
        const area = wrap.getBoundingClientRect();
        return e.clientY > area.top + area.height / 2;
      };
      wrap.addEventListener("click", () => latest.current.onSelect(key));
      wrap.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          latest.current.onSelect(key);
        }
      });
      wrap.addEventListener("dragstart", (e) => {
        dragged = key;
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData("text/plain", key);
      });
      wrap.addEventListener("dragover", (e) => {
        if (!dragged || dragged === key) return;
        e.preventDefault();
        wrap.dataset.drop = after(e) ? "after" : "before";
      });
      wrap.addEventListener("dragleave", () => delete wrap.dataset.drop);
      wrap.addEventListener("dragend", () => (dragged = ""));
      wrap.addEventListener("drop", (e) => {
        delete wrap.dataset.drop;
        if (!dragged) return;
        e.preventDefault();
        latest.current.onOrder(moved(order, dragged, key, after(e)), dragged);
        dragged = "";
      });
      return wrap;
    };
    const focused = host.contains(document.activeElement);
    const info = { title: page.title.trim() || value.name.trim() || t("new_title"), intro: page.intro, look: page, language, fields, keep_days: days, max_seconds: minutes * 60 };
    const values = Object.fromEntries(fields.map((f, i) => [f.key, screen === "end" || i === 0 ? f.sample : null]));
    const captions = [["agent", value.greeting.trim() || t(`sample_${language}`)], ["guest", example.answer]];
    const clean = mount(host, { api: "", token: "", locale: language, preview: { info, screen, block, values, captions } });
    if (focused) host.querySelector(`[data-key="${selected}"]`)?.focus();
    return clean;
    // stan jest porównywany po treści
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state]);
  return <div ref={box} role="group" aria-label={t("look_preview")} className="mx-auto w-full max-w-2xl" data-testid="look-preview" />;
}

function Icons({ page, onChange }) {
  const t = useTexts();
  const { Alert, Button } = ui;
  const input = useRef(null);
  const [error, setError] = useState(false);
  const load = async (file) => {
    if (!file) return;
    setError(false);
    try {
      onChange({ image: await toFace(file) });
    } catch {
      setError(true);
    }
  };
  return (
    <Captioned text={t("look_icon")}>
      <div role="group" aria-label={t("look_icon")} className="flex flex-wrap items-center gap-2" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); void load(e.dataTransfer.files[0]); }}>
        {Object.entries(ICONS).map(([key, path]) => {
          const on = !page.image && page.icon === key;
          return (
            <button key={key} type="button" aria-pressed={on} aria-label={t(`icon_${key}`)} title={t(`icon_${key}`)} onClick={() => onChange({ icon: key, image: "" })} className={`grid h-11 w-11 place-items-center rounded-lg border ${on ? "border-accent bg-accent/15 text-accent" : "border-border hover:bg-raised"}`}>
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                <path d={path} />
              </svg>
            </button>
          );
        })}
        {page.image && <img src={page.image} alt={t("look_image")} className="h-11 w-11 rounded-full border-2 border-accent object-cover" />}
        <input ref={input} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={(e) => { void load(e.target.files[0]); e.target.value = ""; }} />
        <Button onClick={() => input.current.click()}>
          <ImagePlus size={14} aria-hidden />
          {t("look_image_add")}
        </Button>
        {page.image && (
          <Button variant="ghost" aria-label={t("look_image_remove")} title={t("look_image_remove")} onClick={() => onChange({ image: "" })}>
            <Trash2 size={14} aria-hidden />
          </Button>
        )}
      </div>
      {error && <Alert>{t("look_image_bad")}</Alert>}
    </Captioned>
  );
}

const hex = (accent) => (accent.startsWith("#") ? accent : `#${ACCENTS[accent][0].split(" ").map((v) => Number(v).toString(16).padStart(2, "0")).join("")}`);

function Colors({ page, onChange }) {
  const t = useTexts();
  return (
    <Captioned text={t("accent")}>
      <div role="group" aria-label={t("accent")} className="flex flex-wrap items-center gap-2">
        {Object.keys(ACCENTS).map((key) => (
          <button key={key} type="button" aria-pressed={page.accent === key} aria-label={t(`accent_${key}`)} title={t(`accent_${key}`)} onClick={() => onChange({ accent: key })} style={{ background: hex(key) }} className={`h-9 w-9 rounded-full border-2 ${page.accent === key ? "border-text" : "border-transparent"}`} />
        ))}
        <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-border px-2 py-1 text-sm">
          <input type="color" value={hex(page.accent)} onChange={(e) => onChange({ accent: e.target.value })} className="h-7 w-9 cursor-pointer border-0 bg-transparent p-0" />
          {t("accent_own")}
        </label>
      </div>
    </Captioned>
  );
}

export function LookEditor({ value, onChange, translate, from, limits }) {
  const t = useTexts();
  const { Button, Card, InputField, Segmented, Switch, TextArea } = ui;
  const page = { ...LOOK, ...value.page };
  const [screen, setScreen] = useState("start");
  const [selected, setSelected] = useState("talk");
  const order = orderOf(page);
  // napisów nie ma przed rozmową, więc przesunięcie o jedno miejsce omija je, żeby było je widać w podglądzie
  const seen = order.filter((k) => k === selected || k !== "captions" || screen !== "start");
  const at = seen.indexOf(selected);
  const set = (patch) => onChange({ page: { ...page, ...patch } });
  const hidden = (page.hidden ?? []).includes(selected);
  const step = (by) => set({ order: moved(order, selected, seen[at + by], by > 0) });
  const names = (prefix, keys) => keys.map((v) => ({ value: v, label: t(`${prefix}_${v}`) }));

  return (
    <div className="space-y-4">
      <Captioned text={t("look_styles")}>
        <div role="group" aria-label={t("look_styles")} className="flex flex-wrap gap-2">
          {Object.entries(STYLES).map(([key, style]) => {
            const dark = style.theme === "dark";
            const on = Object.entries(style).every(([k, v]) => page[k] === v);
            return (
              <button key={key} type="button" aria-pressed={on} onClick={() => set(style)} className={`flex items-center gap-2 rounded-lg border px-3 py-2 text-sm ${on ? "border-accent bg-accent/10" : "border-border hover:bg-raised"}`}>
                <span aria-hidden className="grid h-7 w-7 place-items-center rounded-md border border-border" style={{ background: dark ? "#10121a" : "#f8f9fa" }}>
                  <span className="h-4 w-4 rounded-full" style={{ background: `rgb(${accentOf(style.accent, dark)})` }} />
                </span>
                {t(`style_${key}`)}
              </button>
            );
          })}
        </div>
      </Captioned>

      <Segmented label={t("look_screen")} value={screen} onChange={setScreen} options={names("screen", SCREENS)} />
      <Preview
        value={{ ...value, page }}
        screen={screen}
        selected={selected}
        onSelect={setSelected}
        onOrder={(next, key) => {
          setSelected(key);
          set({ order: next });
        }}
        days={value.limits.keep_days ?? limits.keep_days}
        minutes={value.limits.max_minutes ?? limits.max_minutes}
      />

      <Card title={t("look_block")} info={t("look_block_info")} collapseKey="talker.form.look.block">
        <div className="space-y-4">
          <Segmented label={t("look_block")} value={selected} onChange={setSelected} options={names("block", BLOCKS)} />
          <div className="flex flex-wrap items-center gap-2">
            <Button disabled={at === 0} onClick={() => step(-1)}>
              <ArrowUp size={14} aria-hidden />
              {t("look_up")}
            </Button>
            <Button disabled={at === seen.length - 1} onClick={() => step(1)}>
              <ArrowDown size={14} aria-hidden />
              {t("look_down")}
            </Button>
            {HIDEABLE.includes(selected) && (
              <Switch label={t("look_visible")} checked={!hidden} onChange={(on) => set({ hidden: on ? page.hidden.filter((k) => k !== selected) : [...page.hidden, selected] })} />
            )}
          </div>
          {selected === "title" && <InputField translateRef={translate("title")} translateFrom={from} label={t("page_title")} placeholder={value.name} maxLength={120} value={page.title} onChange={(title) => set({ title })} />}
          {selected === "intro" && <TextArea translateRef={translate("intro")} translateFrom={from} label={t("page_intro")} rows={3} value={page.intro} onChange={(intro) => set({ intro })} />}
          {selected === "talk" && (
            <>
              <Icons page={page} onChange={set} />
              <Captioned text={t("look_button")}>
                <Segmented label={t("look_button")} value={page.button} onChange={(button) => set({ button })} options={names("button", ["circle", "pill"])} />
              </Captioned>
              <InputField translateRef={translate("start_label")} translateFrom={from} label={t("look_start_label")} maxLength={60} value={page.start_label} onChange={(start_label) => set({ start_label })} />
            </>
          )}
        </div>
      </Card>

      <Card title={t("look_colors")} collapseKey="talker.form.look.colors">
        <div className="space-y-4">
          <Colors page={page} onChange={set} />
          <Captioned text={t("look_theme")}>
            <Segmented label={t("look_theme")} value={page.theme} onChange={(theme) => set({ theme })} options={names("theme", ["auto", "light", "dark"])} />
          </Captioned>
          <Captioned text={t("look_background")}>
            <Segmented label={t("look_background")} value={page.background} onChange={(background) => set({ background })} options={names("background", ["plain", "soft", "gradient", "glow"])} />
          </Captioned>
        </div>
      </Card>
    </div>
  );
}
