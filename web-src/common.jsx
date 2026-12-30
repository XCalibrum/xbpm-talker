// SPDX-License-Identifier: Apache-2.0
import { api, humanMessage, ui } from "@xbpm/sdk";
import { Play } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useTexts } from "./texts";

export const HOME = "/addons/talker";

/** Dane z API z błędem i ponownym wczytaniem. */
export function useLoad(path) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const latest = useRef(0);
  const load = useCallback(async () => {
    const mine = ++latest.current;
    try {
      const found = await api(path);
      if (mine !== latest.current) return;
      setData(found);
      setError(null);
    } catch (e) {
      if (mine === latest.current) setError(humanMessage(e));
    }
  }, [path]);
  useEffect(() => {
    setData(null);
    void load();
  }, [load]);
  return { data, setData, error, setError, load };
}

/** Widoczna nazwa nad kontrolką, która sama ma tylko etykietę dla czytników. */
export function Captioned({ text, children }) {
  return (
    <div className="space-y-1">
      <p className="text-sm text-muted" aria-hidden>
        {text}
      </p>
      {children}
    </div>
  );
}

/** Odsłuch: serwer zapisuje liczby słowami i oddaje nagranie. Gra przez Web Audio. */
export function Preview({ text, voice, speed = 1, label, language = "pl" }) {
  const t = useTexts();
  const { Alert, Button, ProgressIndicator } = ui;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [said, setSaid] = useState("");
  const context = useRef(null);
  const source = useRef(null);
  useEffect(() => () => void context.current?.close(), []);
  const play = async () => {
    setBusy(true);
    setError(null);
    try {
      // kontekst powstaje od razu po kliknięciu, inaczej przeglądarka go wstrzyma
      context.current ??= new AudioContext();
      await context.current.resume();
      const found = await api("/x/talker/preview", { method: "POST", body: { text: text.slice(0, 600), voice, speed, language } });
      const bytes = Uint8Array.from(atob(found.audio), (c) => c.charCodeAt(0));
      const buffer = await context.current.decodeAudioData(bytes.buffer);
      source.current?.stop();
      source.current = context.current.createBufferSource();
      source.current.buffer = buffer;
      source.current.connect(context.current.destination);
      source.current.start();
      setSaid(found.spoken);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="space-y-2">
      <Button onClick={play} disabled={busy || !text.trim()}>
        <Play size={14} aria-hidden />
        {label ?? t("listen")}
      </Button>
      <ProgressIndicator active={busy} />
      {error && <Alert>{error}</Alert>}
      {said && (
        <p className="break-words text-sm text-muted" data-testid="said">
          {t("said")} {said}
        </p>
      )}
    </div>
  );
}

/** Jak agent przeczyta tekst, odświeżane chwilę po pisaniu. */
export function Spoken({ text, language = "pl" }) {
  const t = useTexts();
  const [said, setSaid] = useState("");
  useEffect(() => {
    let current = true;
    const wait = setTimeout(() => {
      if (!text.trim()) return setSaid("");
      api("/x/talker/spoken", { method: "POST", body: { text: text.slice(0, 600), language } }).then(
        (r) => current && setSaid(r.text),
        () => current && setSaid(""),
      );
    }, 400);
    return () => {
      current = false;
      clearTimeout(wait);
    };
  }, [text, language]);
  // bez liczb tekst się nie zmienia, więc nie ma czego pokazywać
  if (!said || !/\d/.test(text)) return null;
  return (
    <p className="break-words text-sm text-muted">
      {t("will_say")} {said}
    </p>
  );
}
