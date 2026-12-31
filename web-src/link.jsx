// SPDX-License-Identifier: Apache-2.0
/** Link do rozmowy w formularzu wyzwalacza: kto wejdzie, adres i jego wymiana. Zapisuje się od razu w rozmowie. */
import { api, humanMessage, ui } from "@xbpm/sdk";
import { Copy, ExternalLink, Link2, Trash2, Users } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Captioned, HOME, useLoad } from "./common";
import { useTexts } from "./texts";

export function LinkCard({ id }) {
  const t = useTexts();
  const { Alert, Button, ConfirmDialog, InputField, ProgressIndicator, Segmented, Switch } = ui;
  const { data: options } = useLoad("/x/talker/options");
  const { data: value, setData, error: loadError } = useLoad(`/x/talker/conversations/${id}`);
  const [url, setUrl] = useState("");
  const [copied, setCopied] = useState(false);
  const [asking, setAsking] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  if (!value || !options) return loadError ? <Alert>{loadError}</Alert> : <ProgressIndicator active />;

  const guarded = async (action) => {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const access = (patch) =>
    guarded(async () => {
      const found = await api(`/x/talker/conversations/${id}/access`, { method: "PUT", body: { access: value.access, external: value.external, ...patch } });
      setData({ ...value, ...found });
    });
  const link = (method) => {
    setAsking("");
    setCopied(false);
    return guarded(async () => {
      const made = await api(`/x/talker/conversations/${id}/link`, { method });
      setUrl(made?.path ? `${window.location.origin}${made.path}` : "");
      setData({ ...value, has_link: method === "POST", link_in_mail: method === "POST" && value.access === "guest" });
    });
  };
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
    } catch {
      setCopied(false); // zostaje pole do zaznaczenia
    }
  };

  return (
    <div className="space-y-3">
      <Captioned text={t("access")}>
        <Segmented label={t("access")} value={value.access} onChange={(next) => access({ access: next })} options={["link", "login", ...(options.guests ? ["guest"] : [])].map((v) => ({ value: v, label: t(`access_${v}`) }))} />
      </Captioned>
      {value.access !== "login" && <Switch label={t("external")} info={t("external_info")} checked={value.external} onChange={(external) => access({ external })} />}
      {value.access === "guest" && (
        <div className="space-y-2">
          {/* w nowej karcie, żeby nie przepadł niezapisany wyzwalacz */}
          <Link to={`${HOME}/${id}/guests`} target="_blank" className="link inline-flex items-center gap-1 text-sm">
            <Users size={14} aria-hidden />
            {t("guests_manage")}
          </Link>
          {value.has_link && !value.link_in_mail && <p className="text-sm text-muted">{t("guests_link_hint")}</p>}
        </div>
      )}
      {(value.problems ?? []).map((p) => (
        <Alert key={p}>{t(`problem_${p}`)}</Alert>
      ))}
      {error && <Alert>{error}</Alert>}
      {url && <InputField label={t("link_url")} value={url} onChange={() => {}} />}
      {!url && value.has_link && <p className="text-sm">{t("link_exists")}</p>}
      {copied && (
        <p role="status" className="text-sm text-success">
          {t("link_copied")}
        </p>
      )}
      {value.pages?.length > 0 && (
        <div className="text-sm">
          <p className="text-muted">{t("on_pages")}</p>
          <ul>
            {value.pages.map((p) => (
              <li key={p.id}>
                <Link to={`/config/pages/${p.id}`} className="link">
                  {p.name}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="flex flex-wrap gap-2">
        {url && (
          <>
            <Button onClick={copy}>
              <Copy size={14} aria-hidden />
              {t("link_copy")}
            </Button>
            <a href={url} target="_blank" rel="noopener noreferrer" className="link inline-flex items-center gap-1 text-sm">
              <ExternalLink size={14} aria-hidden />
              {t("link_open")}
            </a>
          </>
        )}
        <Button onClick={() => (value.has_link ? setAsking("POST") : link("POST"))} disabled={busy}>
          <Link2 size={14} aria-hidden />
          {t(value.has_link ? "link_new" : "link_create")}
        </Button>
        {value.has_link && (
          <Button variant="ghost" onClick={() => setAsking("DELETE")} disabled={busy}>
            <Trash2 size={14} aria-hidden />
            {t("link_off")}
          </Button>
        )}
      </div>
      <ProgressIndicator active={busy} />
      <ConfirmDialog
        open={!!asking}
        onOpenChange={(open) => !open && setAsking("")}
        title={t(asking === "DELETE" ? "link_off_title" : "link_new_title")}
        message={t(asking === "DELETE" ? "link_off_text" : "link_new_text")}
        confirmLabel={t(asking === "DELETE" ? "link_off" : "link_new")}
        onConfirm={() => link(asking)}
      />
    </div>
  );
}
