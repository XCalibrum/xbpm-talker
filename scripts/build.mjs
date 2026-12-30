// SPDX-License-Identifier: Apache-2.0
// Buduje web/index.js (ekrany w XBPM) oraz web/public.js i web/worklet.js (strona rozmowy, bez Reacta).
// React, router i kontrolki daje XBPM (window.XBPM), więc nie trafiają do paczki.
import * as esbuild from "esbuild";

const HOST = {
  react: "window.XBPM.React",
  "react/jsx-runtime": "window.XBPM.jsx",
  "react-router-dom": "window.XBPM.router",
  "@xbpm/sdk": "window.XBPM",
};

const host = {
  name: "xbpm-host",
  setup(build) {
    build.onResolve({ filter: /^(react|react\/jsx-runtime|react-router-dom|@xbpm\/sdk)$/ }, (a) => ({ path: a.path, namespace: "host" }));
    build.onLoad({ filter: /.*/, namespace: "host" }, (a) => ({ contents: `module.exports = ${HOST[a.path]};`, loader: "js" }));
  },
};

await esbuild.build({
  entryPoints: ["web-src/index.jsx"],
  outfile: "web/index.js",
  bundle: true,
  format: "esm",
  jsx: "automatic",
  minify: true,
  legalComments: "eof",
  define: { "process.env.NODE_ENV": '"production"' },
  plugins: [host],
});

for (const [entry, outfile] of [["web-src/public/index.js", "web/public.js"], ["web-src/public/worklet.js", "web/worklet.js"]])
  await esbuild.build({ entryPoints: [entry], outfile, bundle: true, format: "esm", minify: true, legalComments: "eof" });
