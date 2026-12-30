// SPDX-License-Identifier: Apache-2.0
/** Dźwięk bez DOM: przepróbkowanie do 16 kHz, plik WAV i wykrywanie, kiedy gość mówi. */

export const RATE = 16_000;

/** Kolejne kawałki z mikrofonu (dowolne próbkowanie) na 16 kHz. */
export function createResampler(from, to = RATE) {
  const step = from / to;
  let position = 0; // pozycja następnej próbki wyjściowej w bieżącym kawałku
  let sum = 0;
  let count = 0;
  return (input) => {
    const out = [];
    for (let i = 0; i < input.length; i++) {
      sum += input[i];
      count++;
      if (i + 1 >= position + step) {
        out.push(sum / count);
        sum = 0;
        count = 0;
        position += step;
      }
    }
    position -= input.length;
    return Float32Array.from(out);
  };
}

export function encodeWav(chunks, rate = RATE) {
  const length = chunks.reduce((n, c) => n + c.length, 0);
  const view = new DataView(new ArrayBuffer(44 + length * 2));
  const text = (at, value) => [...value].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF");
  view.setUint32(4, 36 + length * 2, true);
  text(8, "WAVE");
  text(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  text(36, "data");
  view.setUint32(40, length * 2, true);
  let at = 44;
  for (const chunk of chunks)
    for (const sample of chunk) {
      view.setInt16(at, Math.max(-1, Math.min(1, sample)) * 0x7fff, true);
      at += 2;
    }
  return view.buffer;
}

const PRE_MS = 400;
/** przy przerywaniu rozpoznanie trwa dłużej, więc pamiętamy więcej, żeby nie zgubić początku zdania */
const PRE_TALKING_MS = 1200;
const END_MS = 900;
const MAX_MS = 28_000;
const MIN_VOICED_MS = 200;

/**
 * Wypowiedzi ze strumienia próbek 16 kHz. `push` oddaje `{type: "start"}`, `{type: "end", chunks}` albo `null`.
 * Próg zależy od szumu otoczenia. Gdy agent mówi (`talking`), trzeba mówić trochę głośniej i dłużej, żeby mu
 * przerwać: resztki echa nie mogą go uciszać. Przerwy między sylabami nie kasują wtedy od razu tego, co słyszano.
 */
export function createListener(rate = RATE) {
  let noise = 0.004;
  let loud = 0;
  let quiet = 0;
  let voiced = 0;
  let length = 0;
  let speech = null; // zebrane kawałki, gdy trwa wypowiedź
  let before = []; // chwila sprzed rozpoczęcia, żeby nie uciąć pierwszej głoski
  let beforeMs = 0;

  const reset = () => {
    speech = null;
    loud = quiet = voiced = length = 0;
    before = [];
    beforeMs = 0;
  };

  return {
    reset,
    get active() {
      return speech !== null;
    },
    push(chunk, talking = false) {
      if (!chunk.length) return null;
      const ms = (chunk.length / rate) * 1000;
      const level = Math.sqrt(chunk.reduce((n, v) => n + v * v, 0) / chunk.length);
      const base = Math.min(0.08, Math.max(0.012, noise * 3));
      const threshold = talking ? Math.max(0.025, base * 1.6) : base;
      if (!speech) {
        before.push(chunk);
        beforeMs += ms;
        const keep = talking ? PRE_TALKING_MS : PRE_MS;
        while (before.length > 1 && beforeMs - (before[0].length / rate) * 1000 > keep) beforeMs -= (before.shift().length / rate) * 1000;
        if (level >= threshold) loud += ms;
        else {
          loud = Math.max(0, loud - (talking ? ms / 2 : ms));
          if (!talking) noise += (level - noise) * Math.min(1, ms / 500);
        }
        if (loud < (talking ? 300 : 100)) return null;
        speech = before;
        length = beforeMs;
        voiced = loud;
        before = [];
        beforeMs = 0;
        quiet = 0;
        return { type: "start" };
      }
      speech.push(chunk);
      length += ms;
      if (level >= base * 0.7) {
        voiced += ms;
        quiet = 0;
      } else quiet += ms;
      if (quiet < END_MS && length < MAX_MS) return null;
      const chunks = speech;
      const enough = voiced >= MIN_VOICED_MS;
      reset();
      return enough ? { type: "end", chunks } : { type: "cancel" };
    },
  };
}
