// SPDX-License-Identifier: Apache-2.0
/** Ustawienia → Dodatki → Talker: modele, Piper, reżyser i limity. Tryb OpenAI jest na razie ukryty. */
import { api, humanMessage, t as hostText, ui, useCurrentUser } from "@xbpm/sdk";
import { Download, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Captioned, Preview } from "./common";
import { useTexts } from "./texts";

const RUNTIMES = ["claude-cli", "copilot-cli", "cursor-cli", "openai-compatible"];
const LIMITS = ["max_minutes", "max_parallel", "starts_per_hour", "minutes_per_day", "keep_days"];
const KEYS = ["mode", "voice", "hour_style", "openai", "piper", "speech", "director", "limits"];
const CREDENTIALS = { path: "/x/talker/credential-options", toItem: (c) => ({ id: c.id, label: c.name }) };

const editable = (data) => Object.fromEntries(KEYS.map((k) => [k, data[k]]));

function Components({ items, onChange, onError }) {
  const t = useTexts();
  const { Button, ConfirmDialog, ProgressIndicator } = ui;
  const [removing, setRemoving] = useState(null);
  // instalowanie to uruchamianie obcego kodu na serwerze: tylko administrator serwera
  const admin = useCurrentUser().can("server.execute");
  const call = async (path, method) => {
    onError(null);
    try {
      onChange((await api(path, { method })).components);
    } catch (e) {
      onError(humanMessage(e));
    }
  };
  return (
    <ul className="space-y-3">
      {items.map((c) => (
        <li key={c.id} aria-label={c.label} className="space-y-2 rounded-md border border-border p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="break-words text-sm font-medium">{c.label}</p>
              <p className="text-xs text-muted">
                {t(`component_${c.id}`)} · {c.remote && `${t("on_speech_server")} · `}{c.installing ? t("installing") : c.installed ? t("installed") : `${t("download")} ${c.download_mb} MB`}
              </p>
            </div>
            {!admin || (c.installed && c.remote) ? null : c.installed ? (
              <Button variant="ghost" aria-label={`${t("delete")}: ${c.label}`} onClick={() => setRemoving(c)}>
                <Trash2 size={14} aria-hidden />
              </Button>
            ) : (
              <Button aria-label={`${t("install")}: ${c.label}`} disabled={c.installing} onClick={() => call(`/x/talker/components/${c.id}`, "POST")}>
                <Download size={14} aria-hidden />
                {t("install")}
              </Button>
            )}
          </div>
          <ProgressIndicator active={c.installing} />
          {c.error && <ui.Alert>{c.error}</ui.Alert>}
        </li>
      ))}
      <ConfirmDialog
        open={!!removing}
        onOpenChange={(open) => !open && setRemoving(null)}
        title={t("component_remove_title")}
        message={t("component_remove_text")}
        confirmLabel={t("delete")}
        onConfirm={() => {
          void call(`/x/talker/components/${removing.id}`, "DELETE");
          setRemoving(null);
        }}
      />
    </ul>
  );
}

export function Settings() {
  const t = useTexts();
  const { Alert, Button, Card, ChoiceField, InputField, ModelField, PickerChoiceField, ProgressIndicator, Segmented, Switch } = ui;
  const [saved, setSaved] = useState(null);
  const [value, setValue] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState("");
  const [check, setCheck] = useState(null);

  const load = useCallback(
    () =>
      api("/x/talker/settings").then(
        (data) => {
          setSaved(data);
          setValue((v) => v ?? editable(data));
        },
        (e) => setError(humanMessage(e)),
      ),
    [],
  );
  useEffect(() => void load(), [load]);

  // pobieranie trwa w tle: stan odświeżamy, dopóki coś się instaluje
  const installing = saved?.components.some((c) => c.installing);
  useEffect(() => {
    if (!installing) return undefined;
    const timer = setInterval(load, 3000);
    return () => clearInterval(timer);
  }, [installing, load]);

  if (!value) return error ? <Alert>{error}</Alert> : <ProgressIndicator active />;

  const set = (patch) => setValue((v) => ({ ...v, ...patch }));
  const dirty = JSON.stringify(value) !== JSON.stringify(editable(saved));
  const save = async () => {
    setBusy("save");
    setError(null);
    try {
      const data = await api("/x/talker/settings", { method: "PUT", body: value });
      setSaved(data);
      setValue(editable(data));
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy("");
    }
  };
  const checkPiper = async () => {
    setBusy("check");
    setCheck(null);
    try {
      const found = await api("/x/talker/piper/check", { method: "POST" });
      setCheck({ ok: true, text: `${t("piper_ok")} ${found.voices.join(", ")}` });
    } catch (e) {
      setCheck({ ok: false, text: humanMessage(e) });
    } finally {
      setBusy("");
    }
  };
  const components = (ids) => (
    <Components items={saved.components.filter((c) => ids.includes(c.id))} onError={setError} onChange={(next) => setSaved((s) => ({ ...s, components: next }))} />
  );
  const { piper, speech, director, limits } = value;

  return (
    <div className="space-y-3">
      {error && <Alert>{error}</Alert>}
      <Card title={t("local_section")} info={t("offline_info").replace("{dir}", saved.data_dir)} collapseKey="talker.settings.local">
        <div className="space-y-4">
          <InputField label={t("speech_url")} info={t("speech_url_info")} type="url" placeholder="http://serwer:8765" value={speech.url} onChange={(url) => set({ speech: { ...speech, url } })} />
          {speech.url && (
            <div className="flex flex-wrap items-end gap-2">
              <div className="min-w-0 flex-1">
                <PickerChoiceField modalOnly label={t("speech_token")} source={CREDENTIALS} value={speech.credential_id || null} currentLabel={saved.speech_credential_name || undefined} onChange={(id) => set({ speech: { ...speech, credential_id: id ?? "" } })} empty={<p className="text-sm text-muted">{t("speech_token_none")}</p>} />
              </div>
              {speech.credential_id && (
                <Button variant="ghost" onClick={() => set({ speech: { ...speech, credential_id: "" } })}>
                  {t("speech_token_clear")}
                </Button>
              )}
            </div>
          )}
          {speech.url !== saved.speech.url && <p className="text-xs text-muted">{t("save_first")}</p>}
          {components(["supertonic", "parakeet"])}
          <Captioned text={t("voice_default")}>
<ChoiceField label={t("voice_default")} modal value={value.voice} onChange={(voice) => set({ voice })} choices={saved.voices.map((v) => ({ value: v.id, label: v.label }))} />
</Captioned>
          <Preview text={t("sample_pl")} voice={value.voice} label={t("listen_voice")} />
          <Captioned text={t("hour_style")}>
<Segmented label={t("hour_style")} value={value.hour_style} onChange={(hour_style) => set({ hour_style })} options={["oficjalnie", "potocznie"].map((v) => ({ value: v, label: t(`hours_${v}`) }))} />
</Captioned>
        </div>
      </Card>

      <Card title="Piper" info={t("piper_info")} collapseKey="talker.settings.piper">
        <div className="space-y-4">
          <Captioned text={t("piper_source")}>
<Segmented label={t("piper_source")} value={piper.source} onChange={(source) => set({ piper: { ...piper, source } })} options={["install", "server"].map((v) => ({ value: v, label: t(`piper_${v}`) }))} />
</Captioned>
          {piper.source === "install" ? components(["piper"]) : <InputField label={t("piper_url")} type="url" placeholder="http://serwer:5000" value={piper.url} onChange={(url) => set({ piper: { ...piper, url } })} />}
          <Button onClick={checkPiper} disabled={dirty || busy === "check"}>
            {t("piper_check")}
          </Button>
          {dirty && <p className="text-xs text-muted">{t("save_first")}</p>}
          <ProgressIndicator active={busy === "check"} />
          {check && (check.ok ? <p role="status" className="break-words text-sm">{check.text}</p> : <Alert>{check.text}</Alert>)}
        </div>
      </Card>

      <Card title={t("director")} info={t("director_info")} collapseKey="talker.settings.director">
        <div className="space-y-4">
          <Captioned text={t("runtime")}>
<Segmented
            label={t("runtime")}
            value={director.runtime || "system"}
            onChange={(runtime) => set({ director: { runtime: runtime === "system" ? "" : runtime, model: "" } })}
            options={[{ value: "system", label: t("system_model") }, ...RUNTIMES.map((r) => ({ value: r, label: hostText(`agent.runtime.${r}`) }))]}
          />
</Captioned>
          {director.runtime && <ModelField label={t("model")} runtime={director.runtime} value={director.model || null} onChange={(model) => set({ director: { ...director, model: model ?? "" } })} />}
          {director.runtime === "openai-compatible" && <Switch label={t("no_thinking")} info={t("no_thinking_info")} checked={director.no_thinking} onChange={(no_thinking) => set({ director: { ...director, no_thinking } })} />}
        </div>
      </Card>

      <Card title={t("limits")} collapseKey="talker.settings.limits">
        <div className="space-y-3">
          {LIMITS.map((key) => (
            <InputField key={key} label={t(key)} type="number" min={1} value={limits[key] === null ? "" : String(limits[key])} onChange={(v) => set({ limits: { ...limits, [key]: v === "" ? null : Number(v) } })} />
          ))}
        </div>
      </Card>

      <Button variant="primary" disabled={!dirty || busy === "save"} onClick={save}>
        {t("save_settings")}
      </Button>
      <ProgressIndicator active={busy === "save"} />
    </div>
  );
}
