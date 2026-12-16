import { cp, rm } from "node:fs/promises";

await rm("dist", { recursive: true, force: true });
await Bun.build({
  entrypoints: ["src/app.js", "src/styles.css"],
  outdir: "dist/static",
  minify: true,
});
await cp("public", "dist", { recursive: true });
