// SPDX-License-Identifier: Apache-2.0
// Kolory z motywu XBPM (jasny i ciemny) albo wymuszone w rozmowie, akcent (`--a`) i kolor na nim (`--on`) z look.js.

export const CSS = `
.tk{--a:25 103 210;--on:255 255 255;position:relative;isolation:isolate;color:rgb(var(--text,32 33 36));overflow-wrap:anywhere}
.tk[data-theme=light]{--text:32 33 36;--muted:95 99 104;--surface:255 255 255;--raised:241 243 244;--border:218 220 224;--field:118 124 130;--bg:248 249 250;--danger:197 34 31;color-scheme:light}
.tk[data-theme=dark]{--text:232 234 237;--muted:170 176 184;--surface:27 30 38;--raised:40 44 54;--border:58 63 75;--field:138 145 156;--bg:16 18 24;--danger:255 138 128;color-scheme:dark}
.tk .tk-back{position:fixed;inset:0;z-index:-1;pointer-events:none;background:rgb(var(--bg,248 249 250))}
.tk[data-embedded] .tk-back{position:absolute;border-radius:1rem}
.tk[data-embedded] .tk-body{padding:1.25rem}
.tk[data-embedded][data-background=plain][data-theme=auto] .tk-back{display:none}
.tk[data-embedded][data-background=plain][data-theme=auto] .tk-body{padding:0}
.tk[data-background=soft] .tk-back{background:linear-gradient(rgb(var(--a) / .1),rgb(var(--a) / .1)),rgb(var(--bg,248 249 250))}
.tk[data-background=gradient] .tk-back{background:linear-gradient(165deg,rgb(var(--a) / .38),rgb(var(--a) / .06) 55%,transparent),rgb(var(--bg,248 249 250))}
.tk[data-background=glow] .tk-back{background:radial-gradient(60% 45% at 50% 38%,rgb(var(--a) / .34),transparent),radial-gradient(45% 35% at 90% 0,rgb(var(--a) / .2),transparent),radial-gradient(45% 35% at 5% 100%,rgb(var(--a) / .2),transparent),rgb(var(--bg,248 249 250))}
.tk .tk-body{display:flex;flex-direction:column;gap:1.25rem;padding-bottom:2rem}
.tk h1{font-size:clamp(1.6rem,5vw,2.2rem);font-weight:700;line-height:1.2;margin:.5rem 0 0;text-align:center;text-wrap:balance}
.tk h2{font-size:1rem;font-weight:600;margin:0 0 .6rem}
.tk p{margin:0}
.tk .tk-intro{white-space:pre-wrap;text-align:center;font-size:1.05rem;line-height:1.55;color:rgb(var(--muted,95 99 104))}
.tk .tk-muted{color:rgb(var(--muted,95 99 104));font-size:.875rem;line-height:1.5}
.tk .tk-card{background:rgb(var(--surface,255 255 255) / .92);border:1px solid rgb(var(--border,218 220 224));border-radius:1.1rem;padding:1.1rem 1.25rem;box-shadow:0 8px 30px rgb(0 0 0 / .06)}
.tk .tk-center{display:flex;flex-direction:column;align-items:center;gap:.85rem;text-align:center}
.tk button{font:inherit;cursor:pointer;border-radius:.7rem;border:1px solid rgb(var(--field,118 124 130));background:rgb(var(--surface,255 255 255));color:inherit;padding:.6rem 1.1rem;min-height:2.75rem}
.tk button:disabled{cursor:not-allowed}
.tk button:focus-visible,.tk input:focus-visible,.tk a:focus-visible{outline:3px solid rgb(var(--a));outline-offset:3px}
.tk button.tk-start{border:0;background:rgb(var(--a));color:rgb(var(--on));box-shadow:0 10px 28px rgb(var(--a) / .35);transition:transform .15s,filter .15s}
.tk button.tk-start:disabled{filter:grayscale(.55);opacity:.55;box-shadow:none}
.tk button.tk-start:not(:disabled):hover{transform:translateY(-2px) scale(1.02)}
.tk .tk-start[data-shape=circle]{width:7rem;height:7rem;border-radius:50%;padding:0;margin:.6rem;display:grid;place-items:center;overflow:hidden}
.tk .tk-start[data-shape=pill]{display:inline-flex;align-items:center;gap:.7rem;border-radius:99rem;padding:.9rem 1.7rem;margin:.6rem;font-weight:600;font-size:1.05rem;max-width:100%}
.tk .tk-start[data-shape=pill] img{width:2.25rem;height:2.25rem;border-radius:50%}
.tk .tk-face{width:100%;height:100%;object-fit:cover;border-radius:50%;display:block}
.tk .tk-label{font-weight:600}
.tk label.tk-consent{display:flex;gap:.6rem;align-items:flex-start;text-align:left;cursor:pointer}
.tk label.tk-consent input{width:1.25rem;height:1.25rem;flex:none;accent-color:rgb(var(--a))}
.tk .tk-orb{position:relative;width:7rem;height:7rem;margin:1.3rem;border-radius:50%;background:rgb(var(--a) / .16);border:3px solid rgb(var(--a));display:grid;place-items:center;color:rgb(var(--a))}
.tk .tk-orb::before,.tk .tk-orb::after{content:"";position:absolute;inset:-3px;border-radius:50%;border:2px solid rgb(var(--a));opacity:0;pointer-events:none}
.tk .tk-orb[data-state=connecting],.tk .tk-orb[data-state=thinking],.tk .tk-orb[data-state=checking]{border-color:rgb(var(--a) / .25)}
.tk .tk-orb[data-state=connecting]::before,.tk .tk-orb[data-state=thinking]::before,.tk .tk-orb[data-state=checking]::before{opacity:1;border:3px solid transparent;border-top-color:rgb(var(--a));animation:tk-spin 1.1s linear infinite}
.tk .tk-orb[data-state=speaking]{background:rgb(var(--a));color:rgb(var(--on));box-shadow:0 0 45px rgb(var(--a) / .45)}
.tk .tk-orb[data-state=speaking]::before,.tk .tk-orb[data-state=speaking]::after{animation:tk-ring 1.8s ease-out infinite}
.tk .tk-orb[data-state=speaking]::after{animation-delay:.9s}
.tk .tk-orb[data-state=hearing]{background:rgb(var(--a) / .4);box-shadow:0 0 0 .6rem rgb(var(--a) / .15)}
.tk .tk-orb[data-state=ended]{border-color:rgb(var(--border,218 220 224));background:transparent;color:rgb(var(--muted,95 99 104))}
.tk .tk-state{font-weight:600;font-size:1.05rem}
.tk .tk-gate{display:flex;flex-direction:column;gap:.75rem}
.tk .tk-gate label{display:flex;flex-direction:column;gap:.25rem}
.tk .tk-gate input{font:inherit;color:inherit;width:100%;box-sizing:border-box;min-height:2.75rem;padding:.5rem .7rem;border-radius:.6rem;border:1px solid rgb(var(--field,118 124 130));background:rgb(var(--surface,255 255 255))}
.tk .tk-row{display:flex;flex-wrap:wrap;gap:.5rem}
.tk .tk-log{display:flex;flex-direction:column;gap:.55rem;max-height:18rem;overflow-y:auto;margin:0;padding:0;list-style:none}
.tk .tk-log li{border-radius:1rem 1rem 1rem .3rem;padding:.5rem .85rem;background:rgb(var(--raised,241 243 244));align-self:flex-start;max-width:88%}
.tk .tk-log li[data-who=guest]{align-self:flex-end;border-radius:1rem 1rem .3rem 1rem;background:rgb(var(--a) / .16)}
.tk .tk-who{display:block;font-size:.75rem;color:rgb(var(--muted,95 99 104))}
.tk dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,14rem),1fr));gap:.7rem;margin:0}
.tk dt{font-size:.875rem;color:rgb(var(--muted,95 99 104))}
.tk dd{margin:.2rem 0 0;border:1px solid rgb(var(--border,218 220 224));border-radius:.6rem;padding:.45rem .7rem;min-height:2.4rem;background:rgb(var(--bg,248 249 250))}
.tk dd[data-empty=true]{color:rgb(var(--muted,95 99 104));font-style:italic}
.tk dd[data-empty=false]{border-color:rgb(var(--a) / .55);font-weight:600}
.tk dd.tk-new{animation:tk-new 1.6s ease-out}
.tk .tk-alert{border:1px solid rgb(var(--danger,197 34 31));color:rgb(var(--danger,197 34 31));background:rgb(var(--surface,255 255 255));border-radius:.7rem;padding:.6rem .8rem}
.tk .tk-pick{position:relative;border-radius:1.1rem;cursor:grab;outline:2px dashed transparent;outline-offset:.3rem}
.tk .tk-pick:hover{outline-color:rgb(var(--a) / .6)}
.tk .tk-pick:focus-visible,.tk .tk-pick[aria-pressed=true]{outline:2px solid rgb(var(--a))}
.tk .tk-pick[data-drop=before]::before,.tk .tk-pick[data-drop=after]::before{content:"";position:absolute;left:0;right:0;height:4px;border-radius:4px;background:rgb(var(--a));z-index:1}
.tk .tk-pick[data-drop=before]::before{top:-.75rem}
.tk .tk-pick[data-drop=after]::before{bottom:-.75rem}
@keyframes tk-ring{0%{opacity:.75;transform:scale(1)}100%{opacity:0;transform:scale(1.5)}}
@keyframes tk-spin{to{transform:rotate(360deg)}}
@keyframes tk-new{from{background:rgb(var(--a) / .35);border-color:rgb(var(--a))}}
@media (prefers-reduced-motion:reduce){.tk *,.tk *::before,.tk *::after{animation:none!important;transition:none!important}}
`;
