// SPDX-License-Identifier: Apache-2.0
/** Lista krótkich tekstów (opcje, pola wyniku, zakazy): dodawanie i zmiana w oknie, usuwanie i kolejność w wierszu. */
import { ui } from "@xbpm/sdk";
import { GripVertical, Pencil, Plus, X } from "lucide-react";
import { useState } from "react";
import { useTexts } from "./texts";

export const ICON_BUTTON = "grid h-7 w-7 shrink-0 place-items-center rounded-md text-muted hover:bg-raised hover:text-text";

/** `items` po przeniesieniu pozycji `from` na miejsce `to`. */
export function reordered(items, from, to) {
  if (from === to || from === null || to < 0 || to >= items.length) return items;
  const next = [...items];
  next.splice(to, 0, ...next.splice(from, 1));
  return next;
}

/** Ikona do przeciągania wiersza, ta sama co w formularzach. Z klawiatury przesuwają strzałki. */
export function Grip({ label, index, onDrag, onMove }) {
  return (
    <button
      type="button"
      draggable
      onDragStart={(e) => {
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData("text/plain", String(index));
        onDrag(index);
      }}
      onDragEnd={() => onDrag(null)}
      onKeyDown={(e) => {
        if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
        e.preventDefault();
        onMove(index, index + (e.key === "ArrowUp" ? -1 : 1));
      }}
      aria-label={label}
      title={label}
      className="shrink-0 cursor-grab rounded p-1 text-muted hover:bg-raised active:cursor-grabbing"
    >
      <GripVertical size={14} aria-hidden />
    </button>
  );
}

function EntryModal({ title, entry, items, maxLength, onSave, onClose }) {
  const t = useTexts();
  const { Button, InputField, Modal } = ui;
  const editing = entry.index !== null;
  const [text, setText] = useState(editing ? items[entry.index] : "");
  const value = text.trim();
  const taken = items.some((item, i) => i !== entry.index && item.toLocaleLowerCase() === value.toLocaleLowerCase());
  const save = () => {
    if (!value || taken) return;
    onSave(value);
    // przy dodawaniu okno zostaje, żeby wpisać kolejne
    if (editing) onClose();
    else setText("");
  };
  return (
    <Modal open onOpenChange={(open) => !open && onClose()} title={title}>
      <div
        className="space-y-3"
        onKeyDown={(e) => {
          if (e.key !== "Enter" || e.target.tagName !== "INPUT") return;
          e.preventDefault();
          save();
        }}
      >
        <InputField label={t("entry")} maxLength={maxLength} value={text} onChange={setText} error={value && taken ? t("entry_taken") : undefined} />
        <div className="flex flex-wrap gap-2">
          <Button variant="primary" disabled={!value || taken} onClick={save}>
            {editing ? t("save") : t("entry_add")}
          </Button>
          <Button onClick={onClose}>{t("done")}</Button>
        </div>
        {!editing && items.length > 0 && (
          <ul aria-label={t("entry_added")} className="flex flex-wrap gap-1.5">
            {items.map((item) => (
              <li key={item} className="max-w-full break-words rounded-full border border-border bg-raised px-2 py-0.5 text-sm">
                {item}
              </li>
            ))}
          </ul>
        )}
      </div>
    </Modal>
  );
}

export function TextList({ label, info, items, onChange, addLabel, maxLength, max = 50, extra, tools }) {
  const t = useTexts();
  const { Button, InfoTip } = ui;
  const [entry, setEntry] = useState(null);
  const [dragged, setDragged] = useState(null);
  const move = (from, to) => onChange(reordered(items, from, to));
  return (
    <div className="space-y-1.5">
      <p className="flex items-center gap-1 text-sm text-muted">
        {label}
        {info && <InfoTip text={info} />}
        {tools}
      </p>
      {items.length > 0 && (
        <ul aria-label={label} className="divide-y divide-border rounded-md border border-border">
          {items.map((item, index) => (
            <li
              key={item}
              onDragOver={(e) => dragged !== null && e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                move(dragged, index);
                setDragged(null);
              }}
              className="flex items-center gap-1 px-1.5 py-1 text-sm"
            >
              <Grip label={`${t("field_move")}: ${item}`} index={index} onDrag={setDragged} onMove={move} />
              <span className="min-w-0 flex-1 break-words">{item}</span>
              {extra?.(item)}
              <button type="button" aria-label={`${t("edit")}: ${item}`} title={t("edit")} onClick={() => setEntry({ index })} className={ICON_BUTTON}>
                <Pencil size={14} aria-hidden />
              </button>
              <button type="button" aria-label={`${t("delete")}: ${item}`} title={t("delete")} onClick={() => onChange(items.filter((_, i) => i !== index))} className={`${ICON_BUTTON} hover:text-danger`}>
                <X size={14} aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      )}
      <Button disabled={items.length >= max} aria-label={`${addLabel}: ${label}`} onClick={() => setEntry({ index: null })}>
        <Plus size={14} aria-hidden />
        {addLabel}
      </Button>
      {entry && <EntryModal title={label} entry={entry} items={items} maxLength={maxLength} onClose={() => setEntry(null)} onSave={(text) => onChange(entry.index === null ? [...items, text] : items.map((item, i) => (i === entry.index ? text : item)))} />}
    </div>
  );
}
