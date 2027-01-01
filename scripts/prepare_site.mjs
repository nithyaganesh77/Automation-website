// Collects only what worker.js serves (static files and prerendered pages) into
// frontend/.site, so Next.js server code, traces and manifests are never uploaded.
// Wrangler runs this automatically before "wrangler deploy" and "wrangler dev".
import { cpSync, existsSync, mkdirSync, readdirSync, rmSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const frontend = join(dirname(fileURLToPath(import.meta.url)), "..", "frontend");
const build = join(frontend, ".next");
const site = join(frontend, ".site");
const pages = join("server", "app");

for (const required of ["static", join(pages, "index.html"), join(pages, "documents", "view.html")]) {
  if (!existsSync(join(build, required))) {
    console.error(`Missing frontend/.next/${required}. Run "npm run build" in frontend first.`);
    process.exit(1);
  }
}

rmSync(site, { recursive: true, force: true });
mkdirSync(site, { recursive: true });
cpSync(join(build, "static"), join(site, "static"), { recursive: true });
cpSync(join(build, pages), join(site, pages), {
  recursive: true,
  filter: (source) => statSync(source).isDirectory() || source.endsWith(".html"),
});

const count = readdirSync(site, { recursive: true, withFileTypes: true }).filter((f) => f.isFile()).length;
console.log(`Prepared ${count} public files in frontend/.site`);
