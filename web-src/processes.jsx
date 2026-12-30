// SPDX-License-Identifier: Apache-2.0
/** Procesy w trakcie rozmowy: wybór w oknie, a przy każdym do czego służy i co z wyniku wolno powiedzieć. */
import { api, ui } from "@xbpm/sdk";
import { useEffect, useState } from "react";
import { useTexts } from "./texts";

const PROCESSES = { path: "/x/talker/process-options", toItem: (p) => ({ id: p.id, label: p.name, to: `/processes/${p.id}` }) };
const FIXED = ["email", "name", "record_id"];

function Process({ item, guest, timed, onChange, translate, from }) {
  const t = useTexts();
  const { Card, ChoiceField, InputField, TextArea } = ui;
  const [info, setInfo] = useState({ name: "", inputs: [] });
  useEffect(() => {
    let current = true;
    Promise.all([api(`/x/talker/process-options?ids=${item.id}`), api(`/x/talker/processes/${item.id}/inputs`)]).then(
      ([found, inputs]) => current && setInfo({ name: found.items[0]?.name ?? "", inputs }),
      () => {},
    );
    return () => {
      current = false;
    };
  }, [item.id]);
  const fixed = (key, source) => {
    const guest_params = { ...item.guest_params, [key]: source };
    if (source === "model") delete guest_params[key];
    onChange({ guest_params });
  };
  return (
    <Card title={info.name || timed} collapseKey={`talker.process.${item.id}`}>
      <div className="space-y-3">
        <InputField translateRef={translate(`p:${item.id}:use`)} translateFrom={from} label={t("process_use")} info={t("process_use_info")} maxLength={300} value={item.use} onChange={(use) => onChange({ use })} />
        <TextArea mono label={t("process_say")} info={t("process_say_info")} rows={3} value={item.say_text} onChange={(say_text) => onChange({ say_text })} />
        {guest &&
          info.inputs.map((input) => (
            <div key={input.key} className="space-y-1">
              <p className="text-sm text-muted" aria-hidden>
                {t("param_from").replace("{field}", input.label)}
              </p>
              <ChoiceField
                modal
                label={t("param_from").replace("{field}", input.label)}
                value={item.guest_params[input.key] ?? "model"}
                onChange={(source) => fixed(input.key, source)}
                choices={["model", ...FIXED].map((v) => ({ value: v, label: t(`param_${v}`) }))}
              />
            </div>
          ))}
      </div>
    </Card>
  );
}

export function Processes({ value, onChange, translate, from }) {
  const t = useTexts();
  const { InputField, PickerField, TextArea } = ui;
  const items = value.processes;
  const pick = (ids) => onChange({ processes: ids.map((id) => items.find((p) => p.id === id) ?? { id, use: "", say_text: "", guest_params: {} }) });
  return (
    <div className="space-y-3">
      <PickerField modalOnly label={t("processes")} source={PROCESSES} value={items.map((p) => p.id)} onChange={pick} addLabel={t("process_add")} empty={<p className="text-sm text-muted">{t("process_none")}</p>} />
      {items.map((item) => (
        <Process
          key={item.id}
          item={item}
          guest={value.access === "guest"}
          timed={t("processes")}
          translate={translate}
          from={from}
          onChange={(patch) => onChange({ processes: items.map((p) => (p.id === item.id ? { ...p, ...patch } : p)) })}
        />
      ))}
      {items.length > 0 && (
        <>
          <InputField label={t("lookup_timeout")} type="number" min={5} max={180} value={String(value.lookup_timeout)} onChange={(lookup_timeout) => onChange({ lookup_timeout })} />
          <TextArea translateRef={translate("fallback")} translateFrom={from} label={t("lookup_fallback")} rows={2} value={value.lookup_fallback} onChange={(lookup_fallback) => onChange({ lookup_fallback })} />
        </>
      )}
    </div>
  );
}
