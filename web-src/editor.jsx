// SPDX-License-Identifier: Apache-2.0
/** Edytor rozmowy: podwidok ze zwijanymi sekcjami. */
import { api, humanMessage, ui, useCurrentUser } from "@xbpm/sdk";
import { History } from "lucide-react";
import { useEffect, useState } from "react";
import { Navigate, useNavigate, useParams } from "react-router-dom";
import { Captioned, HOME, Preview, Spoken, useLoad } from "./common";
import { Fields, withRow } from "./fields";
import { TextList } from "./lists";
import { LookEditor } from "./look";
import { LOOK } from "./public/look";
import { Processes } from "./processes";
import { TEXTS } from "./public/texts";
import { useTexts } from "./texts";

const LIMITS = ["max_minutes", "max_parallel", "starts_per_hour", "minutes_per_day", "keep_days"];
const EMPTY = {
  name: "", goal: "", fields: [], forbidden: "", greeting: "", language: "pl", mode: "", voice: "", access: "link", external: false,
  openai_voice: "", speed: 1, style: "", page: { title: "", intro: "", ...LOOK }, processes: [],
  limits: Object.fromEntries(LIMITS.map((k) => [k, null])),
};

const withDefaults = (p) => ({ id: p.id, name: p.name, use: p.use ?? "", say: p.say ?? [], guest_params: p.guest_params ?? {}, timeout: p.timeout ?? 45, fallback: p.fallback ?? "" });
const lines = (text) => text.split("\n").map((line) => line.trim()).filter(Boolean);

/** Układ „Ustaleń” w edytorze wskazuje wiersze pól, a w zapisie klucze (nowe pole nie ma jeszcze klucza). */
const placed = (page, names) => {
  const layout = (at) => ({ ...at, sections: (at.sections ?? []).map((s) => ({ ...s, fields: s.fields.flatMap((ref) => names.get(ref) ?? []) })) });
  return { ...layout(page), screens: Object.fromEntries(Object.entries(page.screens ?? {}).map(([name, at]) => [name, layout(at)])) };
};

function body(value) {
  return {
    ...value,
    page: placed(value.page, new Map(value.fields.map((f, i) => [`r${f.row}`, f.key || `#${i}`]))),
    speed: Number(value.speed) || 1,
    fields: value.fields.map(({ row: _row, ...f }) => f),
    processes: value.processes.map(({ name: _name, ...p }) => ({ ...p, timeout: Number(p.timeout) || 45 })),
  };
}

export function ConversationEditor() {
  const t = useTexts();
  const navigate = useNavigate();
  const { conversationId } = useParams();
  // zmiany serwer przyjmuje tylko z uprawnieniem, sama własność rozmowy nie wystarcza
  const author = useCurrentUser().can("talker.manage");
  const { Card, ChoiceField, FormPage, InputField, LinkButton, Page, ProgressIndicator, Segmented, TextArea } = ui;
  const { data: options, error: optionsError } = useLoad("/x/talker/options");
  const [value, setValue] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    setValue(null);
    setError(null);
    if (!conversationId) return setValue({ ...EMPTY });
    api(`/x/talker/conversations/${conversationId}`).then(
      (c) => {
        const fields = c.fields.map(withRow);
        setValue({
          ...Object.fromEntries(Object.keys(EMPTY).map((k) => [k, c[k]])),
          page: placed({ ...EMPTY.page, ...c.page }, new Map(fields.map((f) => [f.key, `r${f.row}`]))),
          fields,
          processes: c.processes.map(withDefaults),
          can_edit: c.can_edit,
          option_keys: c.option_keys ?? {},
          section_keys: c.section_keys ?? {},
          problems: c.problems ?? [],
        });
      },
      (e) => setError(humanMessage(e)),
    );
  }, [conversationId]);

  if (!value || !options) return error || optionsError ? <ui.Alert>{error || optionsError}</ui.Alert> : <ProgressIndicator active />;

  const set = (patch) => setValue((v) => ({ ...v, ...patch }));
  const english = value.language === "en";
  // głosy Pipera są tylko polskie
  const voices = options.voices.filter((v) => !english || !v.id.startsWith("piper:"));
  const usual = voices.find((v) => v.id === options.voice) ?? voices.find((v) => v.id === "supertonic:7");
  const language = (next) =>
    set({ language: next, ...(next !== "pl" && value.voice.startsWith("piper:") ? { voice: "" } : {}) });
  const sample = english ? t("sample_en") : t("sample_pl");
  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const { can_edit: _can, option_keys: _keys, section_keys: _sections, problems: _problems, ...rest } = value;
      await api(conversationId ? `/x/talker/conversations/${conversationId}` : "/x/talker/conversations", { method: conversationId ? "PUT" : "POST", body: body(rest) });
      navigate(HOME, { replace: true });
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  // teksty w innych językach jak w formularzach: ikona przy polu, dopiero po dodaniu rozmowy
  const translate = (key) => (conversationId && options.translations ? `x.talker:${conversationId}:${key}` : undefined);
  const from = value.language;

  if (!conversationId && !author) return <Navigate to={HOME} replace />;
  // ktoś, komu rozmowę tylko udostępniono, albo bez prawa do zmiany rozmów
  if (conversationId && (value.can_edit === false || !author))
    return (
      <Page
        title={value.name}
        crumbs={[{ label: "Talker", to: HOME }]}
        actions={
          value.can_edit && (
            <LinkButton to={`${HOME}/${conversationId}/talks`}>
              <History size={14} aria-hidden />
              {t("journal")}
            </LinkButton>
          )
        }
      >
        <Card title={t("talk")} collapseKey="talker.read">
          <p className="whitespace-pre-wrap break-words text-sm">{value.goal}</p>
          <ul className="list-disc pl-5 text-sm">
            {value.fields.map((f) => (
              <li key={f.row}>{f.name}</li>
            ))}
          </ul>
        </Card>
      </Page>
    );

  return (
    <FormPage
      title={conversationId ? value.name : t("new_title")}
      crumbs={[{ label: "Talker", to: HOME }]}
      cancelTo={HOME}
      submitLabel={conversationId ? t("save") : t("create")}
      busy={busy}
      extraActions={
        conversationId && (
          <LinkButton to={`${HOME}/${conversationId}/talks`}>
            <History size={14} aria-hidden />
            {t("journal")}
          </LinkButton>
        )
      }
      errors={error ? [error] : []}
      onSubmit={save}
    >
      {(value.problems ?? []).map((p) => (
        <ui.Alert key={p}>{t(`problem_${p}`)}</ui.Alert>
      ))}
      <InputField translateRef={translate("name")} translateFrom={from} label={t("name")} required maxLength={100} value={value.name} onChange={(name) => set({ name })} />

      <Card title={t("talk")} collapseKey="talker.form.talk">
        <div className="space-y-4">
          <Captioned text={t("language")}>
            <Segmented label={t("language")} value={value.language} onChange={language} options={["pl", "en"].map((v) => ({ value: v, label: t(`language_${v}`) }))} />
          </Captioned>
          <TextArea translateRef={translate("goal")} translateFrom={from} label={t("goal")} rows={4} value={value.goal} onChange={(goal) => set({ goal })} />
          <TextList
            label={t("forbidden")}
            info={t("forbidden_info")}
            addLabel={t("forbidden_add")}
            maxLength={300}
            items={[...new Set(lines(value.forbidden))]}
            onChange={(next) => set({ forbidden: next.join("\n") })}
            tools={translate("forbidden") && value.forbidden && <ui.FieldTranslations fieldRef={translate("forbidden")} label={t("forbidden")} value={value.forbidden} original={from} />}
          />
          <TextArea translateRef={translate("greeting")} translateFrom={from} label={t("greeting")} rows={2} value={value.greeting} onChange={(greeting) => set({ greeting })} />
          <Spoken text={value.greeting} language={value.language} />
          <Preview text={value.greeting} voice={value.voice || usual?.id} language={value.language} speed={Number(value.speed) || 1} label={t("listen_greeting")} />
        </div>
      </Card>

      <Card title={t("fields")} collapseKey="talker.form.fields">
        <Fields value={value.fields} translate={translate} from={from} optionKeys={value.option_keys ?? {}} onChange={(fields) => set({ fields })} />
      </Card>

      <Card title={t("voice_section")} collapseKey="talker.form.voice">
        <div className="space-y-4">
          <Captioned text={t("voice")}>
            <ChoiceField
              label={t("voice")}
              modal
              value={value.voice || "default"}
              onChange={(v) => set({ voice: v === "default" ? "" : v })}
              choices={[
                { value: "default", label: `${t("by_settings")} (${usual?.label ?? ""})` },
                ...voices.map((v) => ({ value: v.id, label: v.label, detail: v.ready ? undefined : t("not_installed") })),
              ]}
            />
          </Captioned>
          <InputField label={t("speed")} type="number" min={0.7} max={1.4} step={0.05} value={String(value.speed)} onChange={(speed) => set({ speed })} />
          <Preview text={value.greeting.trim() || sample} voice={value.voice || usual?.id} language={value.language} speed={Number(value.speed) || 1} label={t("listen_voice")} />
          <TextArea translateRef={translate("style")} translateFrom={from} label={t("style")} rows={3} value={value.style} onChange={(style) => set({ style })} />
        </div>
      </Card>

      <Card title={t("page")} collapseKey="talker.form.page">
        <LookEditor value={value} onChange={set} translate={translate} from={from} limits={options.limits} />
      </Card>

      <Card title={t("off_section")} info={t("off_info")} collapseKey="talker.form.off">
        <div className="space-y-4">
          <InputField translateRef={translate("off_title")} translateFrom={from} label={t("off_title")} placeholder={(TEXTS[value.language] ?? TEXTS.pl).off_title} maxLength={120} value={value.page.off_title ?? ""} onChange={(off_title) => set({ page: { ...value.page, off_title } })} />
          <TextArea translateRef={translate("off_text")} translateFrom={from} label={t("off_text")} info={t("off_text_info")} rows={3} value={value.page.off_text ?? ""} onChange={(off_text) => set({ page: { ...value.page, off_text } })} />
        </div>
      </Card>

      <Card title={t("processes")} info={t("processes_info")} collapseKey="talker.form.processes">
        <Processes value={value} onChange={set} translate={translate} from={from} />
      </Card>

      <Card title={t("limits")} info={t("limits_info")} collapseKey="talker.form.limits">
        <div className="space-y-3">
          {LIMITS.map((key) => (
            <InputField
              key={key}
              label={t(key)}
              type="number"
              min={1}
              placeholder={String(options.limits[key])}
              value={value.limits[key] === null ? "" : String(value.limits[key])}
              onChange={(v) => set({ limits: { ...value.limits, [key]: v === "" ? null : Number(v) } })}
            />
          ))}
        </div>
      </Card>
    </FormPage>
  );
}
