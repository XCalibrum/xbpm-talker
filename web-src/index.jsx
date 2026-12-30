// SPDX-License-Identifier: Apache-2.0
/** Interfejs dodatku Talker: `Page` (menu Talker) i `Settings` (Ustawienia → Dodatki). */
import { Route, Routes } from "react-router-dom";
import { ConversationGuests } from "./guests";
import { ConversationEditor } from "./editor";
import { ConversationList } from "./list";

export { Settings } from "./settings";

export function Page() {
  return (
    <Routes>
      <Route index element={<ConversationList />} />
      <Route path="new" element={<ConversationEditor />} />
      <Route path=":conversationId" element={<ConversationEditor />} />
      <Route path=":conversationId/guests" element={<ConversationGuests />} />
    </Routes>
  );
}
