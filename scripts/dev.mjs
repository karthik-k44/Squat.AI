import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, "..");
const backendDir = path.join(rootDir, "backend");
const frontendDir = path.join(rootDir, "frontend");
const port = process.env.PORT || "3000";
// `npm run dev` restarts the server when backend code changes; `npm start` does not.
const reload = process.argv.includes("--reload") ? ["--reload"] : [];

function findPython() {
  const candidates =
    process.platform === "win32"
      ? [path.join(backendDir, ".venv", "Scripts", "python.exe"), "python"]
      : [path.join(backendDir, ".venv", "bin", "python"), "python3", "python"];

  for (const cmd of candidates) {
    if (cmd.includes(path.sep)) {
      if (fs.existsSync(cmd)) return cmd;
    } else {
      return cmd;
    }
  }
  return "python";
}

console.log("Building frontend...");
const npmCmd = process.platform === "win32" ? "npm.cmd" : "npm";
const build = spawnSync(npmCmd, ["run", "build"], {
  cwd: frontendDir,
  stdio: "inherit",
  shell: process.platform === "win32",
});

if (build.status !== 0) {
  console.error("Frontend build failed. Fix the error above and try again.");
  process.exit(build.status ?? 1);
}

const pythonExe = findPython();
console.log(`\nStarting Squat.AI (frontend + backend) on http://localhost:${port}`);
console.log(`Using Python: ${pythonExe}\n`);

const server = spawn(
  pythonExe,
  ["-m", "uvicorn", "app.main:app", ...reload, "--host", "127.0.0.1", "--port", String(port)],
  {
    cwd: backendDir,
    stdio: "inherit",
  }
);

const shutdown = () => {
  if (!server.killed) {
    server.kill("SIGINT");
  }
};
process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);

server.on("exit", (code) => {
  process.exit(code ?? 0);
});
