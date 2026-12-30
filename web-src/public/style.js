// SPDX-License-Identifier: Apache-2.0
// Kolory z motywu XBPM (jasny i ciemny), akcent wybrany w rozmowie.

export const ACCENTS = {
  indigo: ["67 56 202", "165 180 252"],
  blue: ["25 103 210", "104 160 255"],
  green: ["19 115 51", "84 214 151"],
  orange: ["166 74 0", "255 166 87"],
  rose: ["190 18 60", "253 140 166"],
  slate: ["71 85 105", "176 190 210"],
};

export const CSS = `
.tk{--a:25 103 210;color:rgb(var(--text,32 33 36));display:flex;flex-direction:column;gap:1rem;padding-bottom:2rem;overflow-wrap:anywhere}
.tk h1{font-size:1.6rem;font-weight:600;line-height:1.25;margin:0}
.tk h2{font-size:1rem;font-weight:600;margin:0 0 .5rem}
.tk p{margin:0}
.tk .tk-intro{white-space:pre-wrap}
.tk .tk-muted{color:rgb(var(--muted,95 99 104));font-size:.875rem}
.tk .tk-card{background:rgb(var(--surface,255 255 255));border:1px solid rgb(var(--border,218 220 224));border-radius:.75rem;padding:1rem}
.tk .tk-center{display:flex;flex-direction:column;align-items:center;gap:.75rem;text-align:center}
.tk button{font:inherit;cursor:pointer;border-radius:.5rem;border:1px solid rgb(var(--field,118 124 130));background:rgb(var(--surface,255 255 255));color:inherit;padding:.6rem 1.1rem;min-height:2.75rem}
.tk button:disabled{opacity:.45;cursor:not-allowed}
.tk button:focus-visible,.tk input:focus-visible,.tk a:focus-visible{outline:3px solid rgb(var(--a));outline-offset:2px}
.tk button.tk-start{width:6rem;height:6rem;border-radius:50%;padding:0;border:0;background:rgb(var(--a));color:rgb(var(--surface,255 255 255));display:grid;place-items:center}
.tk label.tk-consent{display:flex;gap:.6rem;align-items:flex-start;text-align:left;cursor:pointer}
.tk label.tk-consent input{width:1.25rem;height:1.25rem;flex:none;accent-color:rgb(var(--a))}
.tk .tk-orb{width:5.5rem;height:5.5rem;border-radius:50%;background:rgb(var(--a) / .18);border:3px solid rgb(var(--a));display:grid;place-items:center;color:rgb(var(--a));transition:transform .1s linear}
.tk .tk-orb[data-state=connecting],.tk .tk-orb[data-state=thinking]{border-style:dashed;animation:tk-spin 3s linear infinite}
.tk .tk-orb[data-state=speaking]{background:rgb(var(--a));color:rgb(var(--surface,255 255 255));animation:tk-pulse 1.1s ease-in-out infinite}
.tk .tk-orb[data-state=hearing]{background:rgb(var(--a) / .4)}
.tk .tk-orb[data-state=ended]{border-color:rgb(var(--border,218 220 224));background:transparent;color:rgb(var(--muted,95 99 104))}
.tk .tk-orb[data-state=checking]{border-style:dotted;animation:tk-spin 3s linear infinite}
.tk .tk-state{font-weight:600}
.tk .tk-gate{display:flex;flex-direction:column;gap:.75rem}
.tk .tk-gate label{display:flex;flex-direction:column;gap:.25rem}
.tk .tk-gate input{font:inherit;color:inherit;width:100%;box-sizing:border-box;min-height:2.75rem;padding:.5rem .7rem;border-radius:.5rem;border:1px solid rgb(var(--field,118 124 130));background:rgb(var(--surface,255 255 255))}
.tk .tk-row{display:flex;flex-wrap:wrap;gap:.5rem}
.tk .tk-log{display:flex;flex-direction:column;gap:.5rem;max-height:14rem;overflow-y:auto;margin:0;padding:0;list-style:none}
.tk .tk-log li{border-radius:.6rem;padding:.4rem .7rem;background:rgb(var(--raised,241 243 244));align-self:flex-start;max-width:90%}
.tk .tk-log li[data-who=guest]{align-self:flex-end;background:rgb(var(--a) / .14)}
.tk .tk-who{display:block;font-size:.75rem;color:rgb(var(--muted,95 99 104))}
.tk dl{display:grid;gap:.6rem;margin:0}
.tk dt{font-size:.875rem;color:rgb(var(--muted,95 99 104))}
.tk dd{margin:.15rem 0 0;border:1px solid rgb(var(--border,218 220 224));border-radius:.5rem;padding:.45rem .7rem;min-height:2.4rem;background:rgb(var(--bg,248 249 250))}
.tk dd[data-empty=true]{color:rgb(var(--muted,95 99 104));font-style:italic}
.tk dd.tk-new{animation:tk-new 1.6s ease-out}
.tk .tk-alert{border:1px solid rgb(var(--danger,197 34 31));color:rgb(var(--danger,197 34 31));border-radius:.6rem;padding:.6rem .8rem}
@keyframes tk-pulse{50%{transform:scale(1.08)}}
@keyframes tk-spin{to{transform:rotate(360deg)}}
@keyframes tk-new{from{background:rgb(var(--a) / .35);border-color:rgb(var(--a))}}
@media (prefers-reduced-motion:reduce){.tk *{animation:none!important;transition:none!important}}
`;
