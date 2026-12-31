// SPDX-License-Identifier: Apache-2.0
/** Procesy w trakcie rozmowy: jedna sekcja na proces, z odpięciem i własnym czekaniem oraz komunikatem. */
import { api, ui } from "@xbpm/sdk";
import { Plus, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Captioned } from "./common";
import { TextList } from "./lists";
import { useTexts } from "./texts";

const PROCESSES = { path: "/x/talker/process-options", toItem: (p) => ({ id: p.id, label: p.name }) };
const FIXED = ["email", "name", "record_id"];
const NEW = { use: "", say: [], guest_params: {}, timeout: 45, fallback: "" };

function Process({ item, guest, onChange, onRemove, translate, from }) {
  const t = useTexts();
  const { Card, ChoiceField, InputField, TextArea } = ui;
  const [info, setInfo] = useState(null);
  useEffect(() => {
    let current = true;
    Promise.all([api(`/x/talker/process-options?ids=${item.id}`), api(`/x/talker/processes/${item.id}/inputs`)]).then(
      ([found, inputs]) => current && setInfo({ name: found.items[0]?.name ?? "", inputs }),
      () => current && setInfo({ name: "", inputs: [] }),
    );
    return () => {
      current = false;
    };
  }, [item.id]);
  const title = info?.name || item.name || t("process");
  const fixed = (key, source) => {
    const guest_params = { ...item.guest_params, [key]: source };
    if (source === "model") delete guest_params[key];
    onChange({ guest_params });
  };
  return (
    <Card
      title={title}
      summary={item.use}
      collapseKey={`talker.process.${item.id}`}
      actions={
        <button type="button" aria-label={`${t("process_remove")}: ${title}`} title={t("process_remove")} onClick={onRemove} className="grid h-7 w-7 place-items-center rounded-md text-muted hover:bg-raised hover:text-danger">
          <X size={14} aria-hidden />
        </button>
      }
    >
      <div className="space-y-3">
        <ui.ProgressIndicator active={!info} />
        <InputField translateRef={translate(`p:${item.id}:use`)} translateFrom={from} label={t("process_use")} info={t("process_use_info")} maxLength={300} value={item.use} onChange={(use) => onChange({ use })} />
        <TextList label={t("process_say")} info={t("process_say_info")} addLabel={t("process_say_add")} maxLength={80} max={30} items={item.say} onChange={(say) => onChange({ say })} />
        {guest &&
          info?.inputs.map((input) => (
            <Captioned key={input.key} text={t("param_from").replace("{field}", input.label)}>
              <ChoiceField
                modal
                label={t("param_from").replace("{field}", input.label)}
                value={item.guest_params[input.key] ?? "model"}
                onChange={(source) => fixed(input.key, source)}
                choices={["model", ...FIXED].map((v) => ({ value: v, label: t(`param_${v}`) }))}
              />
            </Captioned>
          ))}
        <InputField label={t("lookup_timeout")} type="number" min={5} max={180} value={String(item.timeout)} onChange={(timeout) => onChange({ timeout })} />
        <TextArea translateRef={translate(`p:${item.id}:fallback`)} translateFrom={from} label={t("lookup_fallback")} rows={2} value={item.fallback} onChange={(fallback) => onChange({ fallback })} />
        <Link to={`/processes/${item.id}`} className="link inline-block text-sm">
          {t("process_open")}
        </Link>
      </div>
    </Card>
  );
}

export function Processes({ value, onChange, translate, from }) {
  const t = useTexts();
  const { Button, PickerDialog, ToggleList } = ui;
  const [picking, setPicking] = useState(false);
  const items = value.processes;
  const toggle = (id, on) => onChange({ processes: on ? [...items, { id, ...NEW }] : items.filter((p) => p.id !== id) });
  return (
    <div className="space-y-3">
      {items.map((item) => (
        <Process
          key={item.id}
          item={item}
          guest={value.access === "guest"}
          translate={translate}
          from={from}
          onRemove={() => toggle(item.id, false)}
          onChange={(patch) => onChange({ processes: items.map((p) => (p.id === item.id ? { ...p, ...patch } : p)) })}
        />
      ))}
      <Button disabled={items.length >= 20} onClick={() => setPicking(true)}>
        <Plus size={14} aria-hidden />
        {t("process_add")}
      </Button>
      <PickerDialog
        open={picking}
        onOpenChange={setPicking}
        title={t("processes")}
        source={PROCESSES}
        render={(found) =>
          found.length ? (
            <ToggleList label={t("processes")} items={found.map((p) => ({ key: p.id, label: p.name, checked: items.some((i) => i.id === p.id) }))} onToggle={toggle} />
          ) : (
            <p className="text-sm text-muted">{t("process_none")}</p>
          )
        }
      />
    </div>
  );
}
