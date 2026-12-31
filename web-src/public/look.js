// SPDX-License-Identifier: Apache-2.0
/** Wygląd strony rozmowy: kolory, ikony, kolejność elementów. Wspólne dla strony gościa i edytora (podgląd). */

export const ACCENTS = {
  indigo: ["67 56 202", "165 180 252"],
  blue: ["25 103 210", "104 160 255"],
  green: ["19 115 51", "84 214 151"],
  orange: ["166 74 0", "255 166 87"],
  rose: ["190 18 60", "253 140 166"],
  slate: ["71 85 105", "176 190 210"],
};

/** Elementy strony w domyślnej kolejności. Rozmowy (zgoda i przycisk startu) nie da się ukryć. */
export const BLOCKS = ["title", "intro", "talk", "captions", "fields"];
export const HIDEABLE = ["intro", "captions", "fields"];

export const LOOK = {
  accent: "indigo", theme: "auto", background: "plain", icon: "mic", image: "", button: "circle", start_label: "",
  order: BLOCKS, hidden: [],
};

/** Ikony Lucide (ISC), ścieżki w polu 24 x 24. */
export const ICONS = {
  mic: "M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z M19 10v2a7 7 0 0 1-14 0v-2 M12 19v3",
  phone: "M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z",
  headphones: "M3 14h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-7a9 9 0 0 1 18 0v7a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3",
  message: "M7.9 20A9 9 0 1 0 4 16.1L2 22Z",
  wave: "M2 10v3 M6 6v11 M10 3v18 M14 8v7 M18 5v13 M22 10v3",
  sparkles: "M9.937 15.5A2 2 0 0 0 8.5 14.063l-6.135-1.582a.5.5 0 0 1 0-.962L8.5 9.936A2 2 0 0 0 9.937 8.5l1.582-6.135a.5.5 0 0 1 .963 0L14.063 8.5A2 2 0 0 0 15.5 9.937l6.135 1.581a.5.5 0 0 1 0 .964L15.5 14.063a2 2 0 0 0-1.437 1.437l-1.582 6.135a.5.5 0 0 1-.963 0z M20 3v4 M22 5h-4 M4 17v2 M5 18H3",
  bot: "M12 8V4H8 M6 8h12a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2z M2 14h2 M20 14h2 M15 13v2 M9 13v2",
  smile: "M22 12a10 10 0 1 1-20 0a10 10 0 1 1 20 0z M8 14s1.5 2 4 2 4-2 4-2 M9 9h.01 M15 9h.01",
  heart: "M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z",
  calendar: "M8 2v4 M16 2v4 M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z M3 10h18 m-12 6 2 2 4-4",
  cart: "M9 21a1 1 0 1 1-2 0a1 1 0 1 1 2 0z M20 21a1 1 0 1 1-2 0a1 1 0 1 1 2 0z M2.05 2.05h2l2.66 12.42a2 2 0 0 0 2 1.58h9.78a2 2 0 0 0 1.95-1.57l1.65-7.43H5.12",
  help: "M22 12a10 10 0 1 1-20 0a10 10 0 1 1 20 0z M4.93 4.93l4.24 4.24 M14.83 9.17l4.24-4.24 M14.83 14.83l4.24 4.24 M9.17 14.83l-4.24 4.24 M16 12a4 4 0 1 1-8 0a4 4 0 1 1 8 0z",
};

const channels = (text) => text.split(" ").map(Number);
const luminance = (rgb) => {
  const [r, g, b] = rgb.map((v) => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
export const contrast = (a, b) => {
  const [x, y] = [luminance(a), luminance(b)].sort((m, n) => n - m);
  return (x + 0.05) / (y + 0.05);
};

/** Kolor akcentu czytelny na tle strony: własny kolor autora jest w razie potrzeby przyciemniany albo rozjaśniany. */
export function accentOf(accent, dark) {
  if (ACCENTS[accent]) return ACCENTS[accent][dark ? 1 : 0];
  if (!/^#[0-9a-f]{6}$/i.test(accent)) return ACCENTS.indigo[dark ? 1 : 0];
  let rgb = [1, 3, 5].map((i) => parseInt(accent.slice(i, i + 2), 16));
  const surface = dark ? [32, 33, 36] : [255, 255, 255];
  const toward = dark ? 255 : 0;
  for (let n = 0; n < 40 && contrast(rgb, surface) < 4.5; n++) rgb = rgb.map((v) => Math.round(v + (toward - v) * 0.08));
  return rgb.join(" ");
}

/** Kolor ikony i napisu na tle akcentu. */
export const onAccent = (accent) => (contrast(channels(accent), [255, 255, 255]) >= contrast(channels(accent), [17, 24, 39]) ? "255 255 255" : "17 24 39");

/** Pełna kolejność: elementy, których brakuje w zapisanej, dochodzą na końcu. */
export const orderOf = (look) => [...new Set([...(look.order ?? []).filter((k) => BLOCKS.includes(k)), ...BLOCKS])];
export const visibleBlocks = (look) => orderOf(look).filter((k) => !(HIDEABLE.includes(k) && (look.hidden ?? []).includes(k)));

export function paint(node, look) {
  const dark = look.theme === "dark" || (look.theme !== "light" && document.documentElement.classList.contains("dark"));
  const accent = accentOf(look.accent, dark);
  node.dataset.theme = look.theme ?? "auto";
  node.dataset.background = look.background ?? "plain";
  node.style.setProperty("--a", accent);
  node.style.setProperty("--on", onAccent(accent));
}
