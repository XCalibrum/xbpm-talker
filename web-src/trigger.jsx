// SPDX-License-Identifier: Apache-2.0
/**
 * `TriggerForm`: część formularza usługi wyzwalającej XBPM (rodzaj „Rozmowa”): która rozmowa i czy także przerwane.
 * Nazwę, zdarzenie i zapis daje platforma, a `onChange` mówi jej, co wysłać do dodatku.
 */
import { api, humanMessage, ui } from "@xbpm/sdk";
import { useEffect, useState } from "react";
import { LinkCard } from "./link";
import { useTexts } from "./texts";

const CONVERSATIONS = { path: "/x/talker/conversations?editable=true", toItem: (c) => ({ id: c.id, label: c.name }) };

export function TriggerForm({ serviceId, onChange }) {
  const t = useTexts();
  const { Alert, Card, InfoTip, PickerChoiceField, ProgressIndicator, Switch } = ui;
  const [value, setValue] = useState(serviceId ? null : { conversation_id: "", conversation_name: "", interrupted: false });
  const [error, setError] = useState(null);
  const set = (patch) => setValue((v) => ({ ...v, ...patch }));

  useEffect(() => {
    if (!serviceId) return;
    api(`/x/talker/trigger-services/${serviceId}`).then(setValue, (e) => setError(humanMessage(e)));
  }, [serviceId]);

  const draft = JSON.stringify(
    value?.conversation_id ? { url: "/x/talker/trigger-services", body: { conversation_id: value.conversation_id, interrupted: value.interrupted } } : null,
  );
  useEffect(() => onChange(JSON.parse(draft)), [draft, onChange]);

  if (!value) return error ? <Alert>{error}</Alert> : <ProgressIndicator active />;
  return (
    <div className="space-y-3">
      <PickerChoiceField modalOnly label={t("conversation_pick")} source={CONVERSATIONS} value={value.conversation_id || null} currentLabel={value.conversation_name || undefined} onChange={(conversation_id) => set({ conversation_id })} empty={<p className="text-sm text-muted">{t("conversation_none")}</p>} />
      <div className="flex items-center gap-1">
        <Switch label={t("interrupted")} checked={value.interrupted} onChange={(interrupted) => set({ interrupted })} />
        <InfoTip text={t("interrupted_info")} />
      </div>
      {value.conversation_id && (
        <Card title={t("link")} info={t("link_info")} collapseKey="talker.trigger.link">
          <LinkCard key={value.conversation_id} id={value.conversation_id} />
        </Card>
      )}
    </div>
  );
}
