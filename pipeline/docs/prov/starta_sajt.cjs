// Starts the site (the checkout at C:\Users\<user>\Documents\ai-kartan) locally on port 4321 with
// the pixel map switched on, for the trials in this folder. Used by .claude/launch.json ("sajt").
const { spawn } = require("child_process");
const child = spawn("npx", ["astro", "dev", "--port", "4321", "--host", "localhost"], {
  cwd: "C:/Users/<user>/Documents/ai-kartan",
  env: { ...process.env, PUBLIC_PIXELKARTA_URL: "https://pixelkarta.gustaf-garnow.workers.dev/v1" },
  stdio: "inherit",
  shell: true,
});
child.on("exit", (code) => process.exit(code ?? 0));
for (const signal of ["SIGINT", "SIGTERM"]) process.on(signal, () => child.kill());
