// SPDX-License-Identifier: Apache-2.0
/** Edytor rozmowy: podwidok ze zwijanymi sekcjami. */
import { api, humanMessage, ui } from "@xbpm/sdk";
import { GripVertical, History, Plus, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Captioned, HOME, Preview, Spoken, useLoad } from "./common";
import { LinkCard } from "./link";
import { Processes } from "./processes";
import { useTexts } from "./texts";

const TYPES = ["text", "number", "amount", "date", "time", "phone", "email", "boolean", "choice"];
const LIMITS = ["max_minutes", "max_parallel", "starts_per_hour", "minutes_per_day", "keep_days"];
const EMPTY = {
  name: "", goal: "", fields: [], forbidden: "", greeting: "", language: "pl", mode: "", voice: "", access: "link", external: false,
  openai_voice: "", speed: 1, style: "", page: { title: "", intro: "", accent: "indigo" }, processes: [],
  lookup_timeout: 45, lookup_fallback: "",
  limits: Object.fromEntries(LIMITS.map((k) => [k, null])),
};

const withLines = (p) => ({ id: p.id, use: p.use ?? "", say_text: (p.say ?? []).join("\n"), guest_params: p.guest_params ?? {} });

let rows = 0;
const withRow = (field) => ({ ...field, row: ++rows, options_text: (field.options ?? []).join("\n") });

/** Opcje zapisane już w rozmowie: przy każdej ikona tłumaczeń, jak w polach wyboru formularzy. */
function Options({ field, keys, translate, from }) {
  const options = field.options_text.split("\n").map((o) => o.trim()).filter((o) => keys[o]);
  if (!options.length) return null;
  return (
    <ul className="space-y-1">
      {options.map((option) => (
        <li key={option} className="flex items-center gap-1 text-sm">
          <span className="min-w-0 break-words">{option}</span>
          <ui.FieldTranslations fieldRef={translate(`f:${field.key}:o:${keys[option]}`)} label={option} value={option} original={from} />
        </li>
      ))}
    </ul>
  );
}

function Fields({ value, onChange, translate, from, optionKeys }) {
  const t = useTexts();
  const { Button, ChoiceField, InputField, Switch } = ui;
  const [dragged, setDragged] = useState(null);
  const change = (row, patch) => onChange(value.map((f) => (f.row === row ? { ...f, ...patch } : f)));
  const move = (from, to) => {
    if (from === to || to < 0 || to >= value.length) return;
    const next = [...value];
    next.splice(to, 0, ...next.splice(from, 1));
    onChange(next);
  };
  return (
    <div className="space-y-3">
      <ul className="space-y-3">
        {value.map((field, index) => (
          <li
            key={field.row}
            aria-label={field.name || t("field_new")}
            onDragOver={(e) => dragged !== null && e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              move(dragged, index);
              setDragged(null);
            }}
            className="flex gap-2 rounded-md border border-border p-3"
          >
            <button
              type="button"
              draggable
              onDragStart={(e) => {
                e.dataTransfer.effectAllowed = "move";
                e.dataTransfer.setData("text/plain", String(index));
                setDragged(index);
              }}
              onDragEnd={() => setDragged(null)}
              onKeyDown={(e) => {
                if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
                e.preventDefault();
                move(index, index + (e.key === "ArrowUp" ? -1 : 1));
              }}
              aria-label={`${t("field_move")}: ${field.name || t("field_new")}`}
              title={t("field_move")}
              className="cursor-grab self-start rounded p-1 text-muted hover:bg-raised"
            >
              <GripVertical size={16} aria-hidden />
            </button>
            <div className="min-w-0 flex-1 space-y-3">
              <InputField label={t("field_name")} required maxLength={80} translateRef={field.key ? translate(`f:${field.key}:name`) : undefined} translateFrom={from} value={field.name} onChange={(name) => change(field.row, { name })} />
              <Captioned text={t("field_type")}>
<ChoiceField label={t("field_type")} modal value={field.type} onChange={(type) => change(field.row, { type })} choices={TYPES.map((v) => ({ value: v, label: t(`type_${v}`) }))} />
</Captioned>
              {field.type === "choice" && <ui.TextArea mono label={t("field_options")} rows={3} value={field.options_text} onChange={(options_text) => change(field.row, { options_text })} />}
              {field.type === "choice" && field.key && translate("") && <Options field={field} keys={optionKeys[field.key] ?? {}} translate={translate} from={from} />}
              <InputField label={t("field_hint")} maxLength={300} translateRef={field.key ? translate(`f:${field.key}:hint`) : undefined} translateFrom={from} value={field.hint} onChange={(hint) => change(field.row, { hint })} />
              <Switch label={t("field_required")} checked={field.required} onChange={(required) => change(field.row, { required })} />
            </div>
            <Button variant="ghost" className="self-start" aria-label={`${t("delete")}: ${field.name || t("field_new")}`} onClick={() => onChange(value.filter((f) => f.row !== field.row))}>
              <Trash2 size={14} aria-hidden />
            </Button>
          </li>
        ))}
      </ul>
      <Button onClick={() => onChange([...value, withRow({ key: "", name: "", type: "text", required: false, hint: "", options: [] })])}>
        <Plus size={14} aria-hidden />
        {t("field_add")}
      </Button>
    </div>
  );
}

function body(value) {
  return {
    ...value,
    speed: Number(value.speed) || 1,
    fields: value.fields.map(({ row: _row, options_text, ...f }) => ({ ...f, options: options_text.split("\n").map((o) => o.trim()).filter(Boolean) })),
    lookup_timeout: Number(value.lookup_timeout) || 45,
    processes: value.processes.map(({ say_text, ...p }) => ({ ...p, say: say_text.split("\n").map((o) => o.trim()).filter(Boolean) })),
  };
}

export function ConversationEditor() {
  const t = useTexts();
  const navigate = useNavigate();
  const { conversationId } = useParams();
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
      (c) =>
        setValue({
          ...Object.fromEntries(Object.keys(EMPTY).map((k) => [k, c[k]])),
          fields: c.fields.map(withRow),
          processes: c.processes.map(withLines),
          can_edit: c.can_edit,
          option_keys: c.option_keys ?? {},
          has_link: c.has_link,
          link_in_mail: c.link_in_mail,
          problems: c.problems ?? [],
        }),
      (e) => setError(humanMessage(e)),
    );
  }, [conversationId]);

  if (!value || !options) return error || optionsError ? <ui.Alert>{error || optionsError}</ui.Alert> : <ProgressIndicator active />;

  const set = (patch) => setValue((v) => ({ ...v, ...patch }));
  const page = (patch) => set({ page: { ...value.page, ...patch } });
  const english = value.language === "en";
  // głosy Pipera są tylko polskie
  const voices = options.voices.filter((v) => !english || !v.id.startsWith("piper:"));
  const usual = voices.find((v) => v.id === options.voice) ?? voices.find((v) => v.id === "supertonic:7");
  const language = (next) =>
    set({ language: next, ...(next !== "pl" && value.voice.startsWith("piper:") ? { voice: "" } : {}) });
  const sample = english ? t("sample_en") : t("sample_pl");
  // ``guests``: zapis i przejście na listę gości, żeby wybór nie przepadł po drodze
  const save = async (guests = false) => {
    setBusy(true);
    setError(null);
    try {
      const { can_edit: _can, option_keys: _keys, has_link: _link, link_in_mail: _mail, problems: _problems, ...rest } = value;
      const made = await api(conversationId ? `/x/talker/conversations/${conversationId}` : "/x/talker/conversations", { method: conversationId ? "PUT" : "POST", body: body(rest) });
      if (guests !== true) return navigate(HOME, { replace: true });
      navigate(`${HOME}/${made.id}`, { replace: true });
      navigate(`${HOME}/${made.id}/guests`);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  // teksty w innych językach jak w formularzach: ikona przy polu, dopiero po dodaniu rozmowy
  const translate = (key) => (conversationId && options.translations ? `x.talker:${conversationId}:${key}` : undefined);
  const from = value.language;

  // ktoś, komu rozmowę tylko udostępniono
  if (value.can_edit === false)
    return (
      <Page title={value.name} crumbs={[{ label: "Talker", to: HOME }]}>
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
      onSubmit={() => save()}
    >
      <InputField translateRef={translate("name")} translateFrom={from} label={t("name")} required maxLength={100} value={value.name} onChange={(name) => set({ name })} />

      <Card title={t("talk")} collapseKey="talker.form.talk">
        <div className="space-y-4">
          <Captioned text={t("language")}>
            <Segmented label={t("language")} value={value.language} onChange={language} options={["pl", "en"].map((v) => ({ value: v, label: t(`language_${v}`) }))} />
          </Captioned>
          <TextArea translateRef={translate("goal")} translateFrom={from} label={t("goal")} rows={4} value={value.goal} onChange={(goal) => set({ goal })} />
          <TextArea translateRef={translate("forbidden")} translateFrom={from} label={t("forbidden")} rows={3} info={t("forbidden_info")} value={value.forbidden} onChange={(forbidden) => set({ forbidden })} />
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
        <div className="space-y-4">
          <InputField translateRef={translate("title")} translateFrom={from} label={t("page_title")} maxLength={120} value={value.page.title} onChange={(title) => page({ title })} />
          <TextArea translateRef={translate("intro")} translateFrom={from} label={t("page_intro")} rows={3} value={value.page.intro} onChange={(intro) => page({ intro })} />
          <Captioned text={t("accent")}>
<Segmented label={t("accent")} value={value.page.accent} onChange={(accent) => page({ accent })} options={options.accents.map((a) => ({ value: a, label: t(`accent_${a}`) }))} />
</Captioned>
        </div>
      </Card>

      <Card title={t("link")} info={t("link_info")} collapseKey="talker.form.link">
        <LinkCard id={conversationId} value={value} onChange={set} guests={options.guests} onGuests={() => save(true)} busy={busy} />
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
