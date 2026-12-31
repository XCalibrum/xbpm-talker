// SPDX-License-Identifier: Apache-2.0
/**
 * Sekcja „Wygląd strony rozmowy”: podgląd prawdziwej strony gościa. Elementy się przeciąga, kliknięcie otwiera ich
 * ustawienia w oknie, a ukryte czekają nad podglądem na przeciągnięcie z powrotem. Kolory daje motyw XBPM.
 */
import { panels, ui } from "@xbpm/sdk";
import { ImagePlus, Plus, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Captioned } from "./common";
import { mount } from "./public/index";
import { HIDEABLE, ICONS, LAYOUT, LOOK, orderOf, screenLook } from "./public/look";
import { TEXTS } from "./public/texts";
import { useTexts } from "./texts";

const SCREENS = ["start", "talk", "end"];
/** elementy, które mają co ustawiać */
const EDITABLE = ["title", "intro", "talk", "fields"];
/** typy pól rozmowy jako typy z kreatora formularzy (tylko ikona i opis) */
const KINDS = { number: "number", amount: "amount", date: "date", boolean: "boolean", choice: "choice" };
const IMAGE_SIDE = 320;
/** teksty przy przycisku startu: pole w wyglądzie, klucz tekstu domyślnego, limit */
const WORDS = {
  start: [["notice", "notice", 300], ["data_note", "data", 800], ["consent", "consent", 200], ["hint", "minutes", 300]],
  talk: [["end_button", "end", 60]],
  end: [["farewell", "end_done", 300], ["again_button", "again", 60]],
};
const GRIP = "M9 5h.01 M9 12h.01 M9 19h.01 M15 5h.01 M15 12h.01 M15 19h.01";
const CROSS = "M18 6 6 18 M6 6l12 12";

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

function glyph(path) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  for (const [k, v] of Object.entries({ viewBox: "0 0 24 24", width: 14, height: 14, fill: "none", stroke: "currentColor", "stroke-width": 2.5, "stroke-linecap": "round", "aria-hidden": "true" })) svg.setAttribute(k, v);
  const line = document.createElementNS("http://www.w3.org/2000/svg", "path");
  line.setAttribute("d", path);
  svg.append(line);
  return svg;
}

/** `dragged` jest wspólne z paletą ukrytych elementów, żeby dało się je przeciągnąć na stronę. */
function Preview({ value, screen, dragged, onOpen, onDrop, onMove, onHide, days, minutes }) {
  const t = useTexts();
  const box = useRef(null);
  const latest = useRef({});
  latest.current = { onOpen, onDrop, onMove, onHide };
  const { page, language } = value;
  const example = EXAMPLES[language] ?? EXAMPLES.pl;
  const fields = value.fields.filter((f) => f.name.trim()).map((f) => ({ key: `r${f.row}`, name: f.name, type: f.type, required: f.required, sample: f.type === "choice" ? f.options[0] : example[f.type] }));
  const state = JSON.stringify([page, screen, language, value.name, value.greeting, fields, days, minutes]);

  useEffect(() => {
    const host = box.current;
    const block = (key, node) => {
      const wrap = document.createElement("div");
      node.inert = true; // przyciski w podglądzie nic nie robią, kliknięcie wybiera element
      const tools = document.createElement("span");
      tools.className = "tk-tools";
      const grip = document.createElement("button");
      grip.type = "button";
      grip.className = "tk-tool tk-grip";
      grip.title = t("field_move");
      grip.setAttribute("aria-label", `${t("field_move")}: ${t(`block_${key}`)}`);
      grip.append(glyph(GRIP));
      grip.addEventListener("click", (e) => e.stopPropagation());
      grip.addEventListener("keydown", (e) => {
        e.stopPropagation();
        if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
        e.preventDefault();
        latest.current.onMove(key, e.key === "ArrowUp" ? -1 : 1);
      });
      tools.append(grip);
      if (HIDEABLE.includes(key)) {
        const hide = document.createElement("button");
        hide.type = "button";
        hide.className = "tk-tool";
        hide.title = t("look_hide");
        hide.setAttribute("aria-label", `${t("look_hide")}: ${t(`block_${key}`)}`);
        hide.append(glyph(CROSS));
        hide.addEventListener("click", (e) => {
          e.stopPropagation();
          latest.current.onHide(key);
        });
        hide.addEventListener("keydown", (e) => e.stopPropagation());
        tools.append(hide);
      }
      wrap.append(node, tools);
      Object.assign(wrap, { className: "tk-pick", draggable: true });
      wrap.dataset.key = key;
      wrap.setAttribute("role", "group");
      wrap.setAttribute("aria-label", t(`block_${key}`));
      if (EDITABLE.includes(key)) {
        wrap.tabIndex = 0;
        wrap.addEventListener("click", () => latest.current.onOpen(key));
        wrap.addEventListener("keydown", (e) => {
          if (e.key !== "Enter" && e.key !== " ") return;
          e.preventDefault();
          latest.current.onOpen(key);
        });
      }
      const after = (e) => {
        const area = wrap.getBoundingClientRect();
        return e.clientY > area.top + area.height / 2;
      };
      wrap.addEventListener("dragstart", (e) => {
        dragged.current = key;
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData("text/plain", key);
      });
      wrap.addEventListener("dragover", (e) => {
        if (!dragged.current || dragged.current === key) return;
        e.preventDefault();
        wrap.dataset.drop = after(e) ? "after" : "before";
      });
      wrap.addEventListener("dragleave", () => delete wrap.dataset.drop);
      wrap.addEventListener("dragend", () => (dragged.current = ""));
      wrap.addEventListener("drop", (e) => {
        delete wrap.dataset.drop;
        if (!dragged.current) return;
        e.preventDefault();
        e.stopPropagation();
        latest.current.onDrop(dragged.current, key, after(e));
        dragged.current = "";
      });
      return wrap;
    };
    const info = { title: page.title.trim() || value.name.trim() || t("new_title"), intro: page.intro, look: page, language, fields, keep_days: days, max_seconds: minutes * 60 };
    const values = Object.fromEntries(fields.map((f, i) => [f.key, screen === "end" || i === 0 ? f.sample : null]));
    const captions = [["agent", value.greeting.trim() || t(`sample_${language}`)], ["guest", example.answer]];
    // pusty element też musi być widać, żeby dało się go kliknąć i usunąć
    const empty = { intro: t("look_intro_empty"), fields: t("look_fields_empty") };
    return mount(host, { api: "", token: "", locale: language, preview: { info, screen, block, values, captions, empty } });
    // stan jest porównywany po treści
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state]);
  return (
    <div
      ref={box}
      role="group"
      aria-label={t("look_preview")}
      className="mx-auto w-full max-w-2xl"
      data-testid="look-preview"
      onDragOver={(e) => dragged.current && e.preventDefault()}
      onDrop={(e) => {
        if (!dragged.current) return;
        e.preventDefault();
        latest.current.onDrop(dragged.current);
        dragged.current = "";
      }}
    />
  );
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

/** Układ „Ustaleń”: sekcje i kolumny z kreatora formularzy, a pod nim tłumaczenia tytułów sekcji. */
function Sections({ value, sections, set, translate, from }) {
  const t = useTexts();
  const fields = value.fields.filter((f) => f.name.trim()).map((f) => ({ key: `r${f.row}`, label: f.name, type: KINDS[f.type] ?? "text", required: f.required }));
  if (!fields.length) return <p className="text-sm text-muted">{t("look_fields_empty")}</p>;
  const titles = [...new Set(sections.map((s) => s.title.trim()).filter(Boolean))];
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted">{t("sections_rest")}</p>
      <panels.FieldLayout fields={fields} sections={sections} onChange={(next) => set({ sections: next })} />
      {titles.map((title) => {
        const key = value.section_keys?.[title];
        const found = key && translate(`section:${key}`);
        return (
          found && (
            <p key={title} className="flex items-center gap-1 text-sm">
              <span className="min-w-0 break-words">{title}</span>
              <ui.FieldTranslations fieldRef={found} label={title} value={title} original={from} />
            </p>
          )
        );
      })}
    </div>
  );
}

function ElementModal({ element, screen, value, page, at, set, translate, from, onClose }) {
  const t = useTexts();
  const { Button, InputField, Modal, Segmented, TextArea } = ui;
  return (
    <Modal open onOpenChange={(open) => !open && onClose()} title={t(`block_${element}`)}>
      <div className="space-y-4">
        {element === "title" && <InputField translateRef={translate("title")} translateFrom={from} label={t("page_title")} placeholder={value.name} maxLength={120} value={page.title} onChange={(title) => set({ title })} />}
        {element === "intro" && screen === "start" && <TextArea translateRef={translate("intro")} translateFrom={from} label={t("page_intro")} rows={3} value={page.intro} onChange={(intro) => set({ intro })} />}
        {element === "intro" && screen !== "start" && <TextArea translateRef={translate(`intro:${screen}`)} translateFrom={from} label={t(`intro_${screen}`)} info={t("intro_inherited")} rows={3} value={page.screens?.[screen]?.intro ?? ""} onChange={(intro) => set({ intro })} />}
        {element === "talk" && (
          <>
            <Icons page={page} onChange={set} />
            {screen === "start" && (
              <>
            <Captioned text={t("look_button")}>
              <Segmented label={t("look_button")} value={page.button} onChange={(button) => set({ button })} options={["circle", "pill"].map((v) => ({ value: v, label: t(`button_${v}`) }))} />
            </Captioned>
            <InputField translateRef={translate("start_label")} translateFrom={from} label={t("look_start_label")} maxLength={60} value={page.start_label} onChange={(start_label) => set({ start_label })} />
              </>
            )}
            {WORDS[screen].map(([key, standard, max]) => (
              <InputField key={key} translateRef={translate(key)} translateFrom={from} label={t(`words_${key}`)} info={t(`words_${key}_info`)} placeholder={(TEXTS[value.language] ?? TEXTS.pl)[standard]} maxLength={max} value={page[key]} onChange={(text) => set({ [key]: text })} />
            ))}
          </>
        )}
        {element === "fields" && <Sections value={value} sections={at.sections ?? []} set={set} translate={translate} from={from} />}
        <Button variant="primary" onClick={onClose}>
          {t("done")}
        </Button>
      </div>
    </Modal>
  );
}

export function LookEditor({ value, onChange, translate, from, limits }) {
  const t = useTexts();
  const { Segmented } = ui;
  const page = { ...LOOK, ...value.page };
  const [screen, setScreen] = useState("start");
  const [open, setOpen] = useState("");
  const dragged = useRef("");
  // układ oglądanego ekranu; „w trakcie” i „po” biorą go sprzed rozmowy, dopóki się ich nie zmieni
  const at = screenLook(page, screen);
  const own = screen !== "start" && Boolean(page.screens?.[screen]);
  const order = orderOf(at);
  const hidden = at.hidden ?? [];
  // napisów nie ma przed rozmową
  const offered = hidden.filter((key) => screen !== "start" || key !== "captions");
  const write = (next) => onChange({ page: { ...page, ...next } });
  const set = (patch) => {
    const layout = Object.fromEntries(Object.entries(patch).filter(([key]) => screen !== "start" && LAYOUT.includes(key)));
    const rest = Object.fromEntries(Object.entries(patch).filter(([key]) => !(key in layout)));
    if (!Object.keys(layout).length) return write(rest);
    const current = page.screens?.[screen] ?? { order, hidden, sections: page.sections ?? [], intro: "" };
    write({ ...rest, screens: { ...page.screens, [screen]: { ...current, ...layout } } });
  };
  const inherit = () => write({ screens: Object.fromEntries(Object.entries(page.screens).filter(([name]) => name !== screen)) });
  const hide = (key) => set({ hidden: [...hidden.filter((k) => k !== key), key] });
  /** Kładzie element na stronie, obok `target` albo na końcu. Ukryty wraca. */
  const place = (key, target, after) => set({ hidden: hidden.filter((k) => k !== key), ...(target ? { order: moved(order, key, target, after) } : {}) });
  const step = (key, by) => {
    const seen = order.filter((k) => !hidden.includes(k) && (k !== "captions" || screen !== "start"));
    const target = seen[seen.indexOf(key) + by];
    if (target) place(key, target, by > 0);
  };

  return (
    <div className="space-y-3">
      <Segmented label={t("look_screen")} value={screen} onChange={setScreen} options={SCREENS.map((v) => ({ value: v, label: t(`screen_${v}`) }))} />
      {own && (
        <button type="button" onClick={inherit} className="link block text-sm">
          {t("screen_inherit")}
        </button>
      )}
      {offered.length > 0 && (
        <div
          role="group"
          aria-label={t("look_hidden")}
          className="flex flex-wrap items-center gap-2"
          onDragOver={(e) => HIDEABLE.includes(dragged.current) && e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            if (HIDEABLE.includes(dragged.current)) hide(dragged.current);
            dragged.current = "";
          }}
        >
          <span className="text-sm text-muted">{t("look_hidden")}</span>
          {offered.map((key) => (
            <button
              key={key}
              type="button"
              draggable
              onDragStart={(e) => {
                dragged.current = key;
                e.dataTransfer.setData("text/plain", key);
              }}
              onDragEnd={() => (dragged.current = "")}
              onClick={() => place(key)}
              aria-label={`${t("look_show")}: ${t(`block_${key}`)}`}
              className="flex cursor-grab items-center gap-1 rounded-lg border border-dashed border-border px-2 py-1 text-sm hover:border-accent hover:text-accent"
            >
              <Plus size={14} aria-hidden />
              {t(`block_${key}`)}
            </button>
          ))}
        </div>
      )}
      <Preview
        value={{ ...value, page }}
        screen={screen}
        dragged={dragged}
        onOpen={setOpen}
        onDrop={place}
        onMove={step}
        onHide={hide}
        days={value.limits.keep_days ?? limits.keep_days}
        minutes={value.limits.max_minutes ?? limits.max_minutes}
      />
      {open && <ElementModal element={open} screen={screen} value={value} page={page} at={at} set={set} translate={translate} from={from} onClose={() => setOpen("")} />}
    </div>
  );
}
