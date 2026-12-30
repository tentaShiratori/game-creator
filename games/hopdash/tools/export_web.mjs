import { spawnSync } from "node:child_process";
import { mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const outDir = join(root, "export", "web");
const outHtml = join(outDir, "index.html");

mkdirSync(outDir, { recursive: true });

const godot = process.platform === "win32" ? "godot_console" : "godot";
const result = spawnSync(
  godot,
  ["--headless", "--path", root, "--export-release", "Web", outHtml],
  { stdio: "inherit" },
);

if (result.status !== 0) {
  process.exit(result.status ?? 1);
}
