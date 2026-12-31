// SPDX-License-Identifier: Apache-2.0
/** Czego agent ma się dowiedzieć: zwarte wiersze, a ustawienia pola w oknie po kliknięciu. */
import { ui } from "@xbpm/sdk";
import { Calendar, Clock, Coins, Hash, ListTodo, Mail, Pencil, Phone, Plus, ToggleLeft, Trash2, Type } from "lucide-react";
import { useState } from "react";
import { Captioned } from "./common";
import { Grip, ICON_BUTTON, reordered, TextList } from "./lists";
import { useTexts } from "./texts";

const ICONS = { text: Type, number: Hash, amount: Coins, date: Calendar, time: Clock, phone: Phone, email: Mail, boolean: ToggleLeft, choice: ListTodo };

let rows = 0;
export const withRow = (field) => ({ ...field, row: ++rows, options: field.options ?? [] });

function FieldModal({ field, onChange, onClose, translate, from, optionKeys }) {
  const t = useTexts();
  const { Alert, Button, ChoiceField, InputField, Modal, Switch } = ui;
  const ref = (part) => (field.key ? translate(`f:${field.key}:${part}`) : undefined);
  return (
    <Modal open onOpenChange={(open) => !open && onClose()} title={field.name || t("field_new")} kicker={t(`type_${field.type}`)} icon={ICONS[field.type]}>
      <div className="space-y-3">
        <InputField label={t("field_name")} required maxLength={80} translateRef={ref("name")} translateFrom={from} value={field.name} onChange={(name) => onChange({ name })} />
        <Captioned text={t("field_type")}>
          <ChoiceField label={t("field_type")} modal value={field.type} onChange={(type) => onChange({ type })} choices={Object.keys(ICONS).map((v) => ({ value: v, label: t(`type_${v}`) }))} />
        </Captioned>
        {field.type === "choice" && (
          <>
            <TextList
              label={t("field_options")}
              addLabel={t("option_add")}
              maxLength={80}
              items={field.options}
              onChange={(options) => onChange({ options })}
              extra={(option) => {
                const key = optionKeys[option];
                const found = key && ref(`o:${key}`);
                return found ? <ui.FieldTranslations fieldRef={found} label={option} value={option} original={from} /> : null;
              }}
            />
            {field.options.length < 2 && <Alert>{t("options_needed")}</Alert>}
          </>
        )}
        <InputField label={t("field_hint")} maxLength={300} translateRef={ref("hint")} translateFrom={from} value={field.hint} onChange={(hint) => onChange({ hint })} />
        <Switch label={t("field_required")} checked={field.required} onChange={(required) => onChange({ required })} />
        <Button variant="primary" onClick={onClose}>
          {t("done")}
        </Button>
      </div>
    </Modal>
  );
}

export function Fields({ value, onChange, translate, from, optionKeys }) {
  const t = useTexts();
  const { Button } = ui;
  const [dragged, setDragged] = useState(null);
  const [open, setOpen] = useState(null);
  const field = value.find((f) => f.row === open);
  const move = (a, b) => onChange(reordered(value, a, b));
  const add = () => {
    const made = withRow({ key: "", name: "", type: "text", required: false, hint: "", options: [] });
    onChange([...value, made]);
    setOpen(made.row);
  };
  // pole bez nazwy po zamknięciu okna znika, bo nie ma czego zbierać
  const close = () => {
    if (field && !field.name.trim()) onChange(value.filter((f) => f.row !== field.row));
    setOpen(null);
  };
  return (
    <div className="space-y-2">
      {value.length > 0 && (
        <ul className="space-y-1.5">
          {value.map((f, index) => {
            const Icon = ICONS[f.type];
            const name = f.name || t("field_new");
            return (
              <li
                key={f.row}
                aria-label={name}
                onDragOver={(e) => dragged !== null && e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  move(dragged, index);
                  setDragged(null);
                }}
                className="flex items-center gap-1 rounded-lg border border-border px-1.5 py-1"
              >
                <Grip label={`${t("field_move")}: ${name}`} index={index} onDrag={setDragged} onMove={move} />
                <button type="button" aria-haspopup="dialog" onClick={() => setOpen(f.row)} className="flex min-w-0 flex-1 items-center gap-2 text-left text-sm">
                  <Icon size={15} aria-hidden className="shrink-0 text-accent" />
                  <span className="min-w-0 flex-1 truncate">
                    {name}
                    {f.required && <span aria-hidden> *</span>}
                  </span>
                  <span className={`shrink-0 text-xs ${f.type === "choice" && f.options.length < 2 ? "text-danger" : "text-muted"}`}>
                    {t(`type_${f.type}`)}
                    {f.type === "choice" && ` (${f.options.length})`}
                  </span>
                </button>
                <button type="button" aria-label={`${t("edit")}: ${name}`} title={t("edit")} onClick={() => setOpen(f.row)} className={ICON_BUTTON}>
                  <Pencil size={14} aria-hidden />
                </button>
                <button type="button" aria-label={`${t("delete")}: ${name}`} title={t("delete")} onClick={() => onChange(value.filter((x) => x.row !== f.row))} className={`${ICON_BUTTON} hover:text-danger`}>
                  <Trash2 size={14} aria-hidden />
                </button>
              </li>
            );
          })}
        </ul>
      )}
      <Button disabled={value.length >= 30} onClick={add}>
        <Plus size={14} aria-hidden />
        {t("field_add")}
      </Button>
      {field && <FieldModal field={field} translate={translate} from={from} optionKeys={optionKeys[field.key] ?? {}} onClose={close} onChange={(patch) => onChange(value.map((f) => (f.row === field.row ? { ...f, ...patch } : f)))} />}
    </div>
  );
}
