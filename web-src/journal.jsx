// SPDX-License-Identifier: Apache-2.0
/** Dziennik rozmów: lista ze stronami i podwidok jednej rozmowy (transkrypcja, pola, procesy). */
import { api, humanMessage, ui, useCurrentUser, useLocale } from "@xbpm/sdk";
import { MessagesSquare, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { HOME, useLoad } from "./common";
import { useTexts } from "./texts";

function useWhen() {
  const locale = useLocale();
  return (seconds) => new Date(seconds * 1000).toLocaleString(locale === "en" ? "en-GB" : "pl-PL", { dateStyle: "medium", timeStyle: "short" });
}

const lasted = (t, seconds) => t("duration").replace("{min}", Math.floor(seconds / 60)).replace("{sec}", seconds % 60);

export function TalkList() {
  const t = useTexts();
  const when = useWhen();
  const { conversationId } = useParams();
  const { Alert, EmptyState, InfoTip, Page, Pagination, ProgressIndicator } = ui;
  const [size, setSize] = useState(25);
  const [page, setPage] = useState(1);
  const { data, error } = useLoad(`/x/talker/conversations/${conversationId}/talks?limit=${size}&offset=${(page - 1) * size}`);
  return (
    <Page
      title={t("journal")}
      crumbs={[{ label: "Talker", to: HOME }, { label: data?.name || t("talk"), to: `${HOME}/${conversationId}` }]}
      actions={data && <InfoTip text={t("journal_keep").replace("{days}", data.keep_days)} />}
    >
      {error && <Alert>{error}</Alert>}
      <ProgressIndicator active={!data && !error} />
      {data && !data.total && <EmptyState icon={MessagesSquare} text={t("journal_empty")} />}
      {data?.items.length > 0 && (
        <ul aria-label={t("journal")} className="space-y-2">
          {data.items.map((talk) => (
            <li key={talk.id}>
              <Link to={`${HOME}/${conversationId}/talks/${talk.id}`} className="block rounded-md border border-border p-3 text-sm hover:bg-raised">
                <span className="block font-medium">{when(talk.started)}</span>
                <span className="block break-words text-muted">
                  {[t(`reason_${talk.reason}`), lasted(t, talk.seconds), t("collected_count").replace("{count}", talk.values), talk.guest_email].filter(Boolean).join(" · ")}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {data && <Pagination top kind="rows" page={page} size={size} total={data.total} onPage={setPage} onSize={(next) => (setSize(next), setPage(1))} />}
    </Page>
  );
}

export function TalkDetail() {
  const author = useCurrentUser().can("talker.manage");
  const t = useTexts();
  const when = useWhen();
  const navigate = useNavigate();
  const { conversationId, talkId } = useParams();
  const { Alert, Button, Card, ConfirmDialog, InfoTip, Page, ProgressIndicator } = ui;
  const path = `/x/talker/conversations/${conversationId}/talks/${talkId}`;
  const { data, error, setError } = useLoad(path);
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const back = `${HOME}/${conversationId}/talks`;
  const remove = async () => {
    setBusy(true);
    try {
      await api(path, { method: "DELETE" });
      navigate(back, { replace: true });
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
      setAsking(false);
    }
  };
  const shown = (value) => (typeof value === "boolean" ? t(value ? "yes" : "no") : String(value));
  const runs = data ? [...data.used.map((u) => ({ run: u.run, label: t("run_during").replace("{name}", u.name) })), ...data.after.map((run) => ({ run, label: t("run_after") }))] : [];
  return (
    <Page
      title={data ? when(data.started) : t("journal")}
      crumbs={[{ label: "Talker", to: HOME }, { label: t("journal"), to: back }]}
      actions={
        data && author && (
          <Button variant="ghost" aria-label={t("delete")} title={t("delete")} onClick={() => setAsking(true)}>
            <Trash2 size={14} aria-hidden />
          </Button>
        )
      }
    >
      {error && <Alert>{error}</Alert>}
      <ProgressIndicator active={(!data && !error) || busy} />
      {data && (
        <>
          <p className="break-words text-sm text-muted">
            {[when(data.started), t(`reason_${data.reason}`), lasted(t, data.seconds), data.guest_email, t("questions").replace("{count}", data.questions)].filter(Boolean).join(" · ")}
            <InfoTip text={t("questions_info")} />
          </p>
          <Card title={t("collected")} collapseKey="talker.talk.fields">
            {data.fields.length ? (
              <dl className="space-y-2 text-sm">
                {data.fields.map((f) => (
                  <div key={f.key}>
                    <dt className="text-muted">{f.name}</dt>
                    <dd className="break-words">{shown(f.value)}</dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p className="text-sm text-muted">{t("collected_none")}</p>
            )}
          </Card>
          <Card title={t("transcript")} collapseKey="talker.talk.transcript">
            <ol className="space-y-2 text-sm">
              {data.transcript.map((line, index) => (
                <li key={index} className="break-words">
                  <span className="font-medium">{t(`who_${line.who}`)}:</span> <span className="whitespace-pre-wrap">{line.text}</span>
                </li>
              ))}
            </ol>
          </Card>
          <Card title={t("talk_runs")} collapseKey="talker.talk.runs">
            {runs.length ? (
              <ul className="space-y-1 text-sm">
                {runs.map((r) => (
                  <li key={r.run}>
                    <Link className="underline" to={`/runs/${r.run}`}>
                      {r.label}
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted">{t("runs_none")}</p>
            )}
          </Card>
        </>
      )}
      <ConfirmDialog open={asking} onOpenChange={setAsking} title={t("talk_delete_title")} message={t("talk_delete_text")} confirmLabel={t("delete")} onConfirm={remove} busy={busy} />
    </Page>
  );
}
