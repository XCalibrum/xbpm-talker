// SPDX-License-Identifier: Apache-2.0
/** Interfejs dodatku Talker: `Page` (menu Talker), `Settings` (Ustawienia → Dodatki) i `TriggerForm` (usługi wyzwalające). */
import { Route, Routes } from "react-router-dom";
import { ConversationGuests } from "./guests";
import { ConversationEditor } from "./editor";
import { TalkDetail, TalkList } from "./journal";
import { ConversationList } from "./list";

export { Settings } from "./settings";
export { TriggerForm } from "./trigger";

export function Page() {
  return (
    <Routes>
      <Route index element={<ConversationList />} />
      <Route path="new" element={<ConversationEditor />} />
      <Route path=":conversationId" element={<ConversationEditor />} />
      <Route path=":conversationId/guests" element={<ConversationGuests />} />
      <Route path=":conversationId/talks" element={<TalkList />} />
      <Route path=":conversationId/talks/:talkId" element={<TalkDetail />} />
    </Routes>
  );
}
