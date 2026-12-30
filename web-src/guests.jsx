// SPDX-License-Identifier: Apache-2.0
/** Goście rozmowy: wspólny ekran gości XBPM (lista, kody, wysyłka, obiekt jako źródło). */
import { api, humanMessage, panels, ui } from "@xbpm/sdk";
import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { HOME } from "./common";

export function ConversationGuests() {
  const { conversationId } = useParams();
  const [name, setName] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => {
    api(`/x/talker/conversations/${conversationId}`).then(
      (c) => setName(c.name),
      (e) => setError(humanMessage(e)),
    );
  }, [conversationId]);
  if (name === null) return error ? <ui.Alert>{error}</ui.Alert> : <ui.ProgressIndicator active />;
  const { Guests } = panels;
  return <Guests kind="x.talker" subjectId={conversationId} crumbs={[{ label: "Talker", to: HOME }, { label: name, to: `${HOME}/${conversationId}` }]} />;
}
