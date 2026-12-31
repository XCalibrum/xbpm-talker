// SPDX-License-Identifier: Apache-2.0
/** Sekcja „Link do rozmowy” w edytorze: kto wejdzie, adres i jego wymiana. */
import { api, humanMessage, ui } from "@xbpm/sdk";
import { Copy, ExternalLink, Link2, Trash2, Users } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Captioned } from "./common";
import { useTexts } from "./texts";

export function LinkCard({ id, value, onChange, guests, onGuests, busy: saving }) {
  const t = useTexts();
  const { Alert, Button, ConfirmDialog, InputField, ProgressIndicator, Segmented, Switch } = ui;
  const [url, setUrl] = useState("");
  const [copied, setCopied] = useState(false);
  const [asking, setAsking] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const run = async (method) => {
    setAsking("");
    setBusy(true);
    setError(null);
    setCopied(false);
    try {
      const made = await api(`/x/talker/conversations/${id}/link`, { method });
      setUrl(made?.path ? `${window.location.origin}${made.path}` : "");
      onChange({ has_link: method === "POST", link_in_mail: method === "POST" && value.access === "guest" });
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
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
        <Segmented label={t("access")} value={value.access} onChange={(access) => onChange({ access })} options={["link", "login", ...(guests ? ["guest"] : [])].map((v) => ({ value: v, label: t(`access_${v}`) }))} />
      </Captioned>
      {value.access !== "login" && <Switch label={t("external")} info={t("external_info")} checked={value.external} onChange={(external) => onChange({ external })} />}
      {value.access === "guest" && (
        <div className="space-y-2">
          <Button onClick={onGuests} disabled={saving || !value.name.trim()}>
            <Users size={14} aria-hidden />
            {t("guests_manage")}
          </Button>
          {id && value.has_link && !value.link_in_mail && <p className="text-sm text-muted">{t("guests_link_hint")}</p>}
        </div>
      )}
      {!id ? (
        <p className="text-sm text-muted">{t("link_after_add")}</p>
      ) : (
        <>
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
            <Button onClick={() => (value.has_link ? setAsking("POST") : run("POST"))} disabled={busy}>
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
            onConfirm={() => run(asking)}
          />
        </>
      )}
    </div>
  );
}
