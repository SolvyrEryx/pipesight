import { defineConfig, devices } from "@playwright/test";
import { resolve } from "node:path";

const backend = "http://127.0.0.1:18137";
const python = resolve(
  process.env.PIPESIGHT_TEST_PYTHON ||
  (process.platform === "win32" ? "../.venv-gpu/Scripts/python.exe" : "../.venv/bin/python"),
);

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 20_000 },
  use: {
    baseURL: "http://127.0.0.1:13137",
    trace: "on-first-retry"
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], channel: process.env.PIPESIGHT_TEST_BROWSER }
    }
  ],
  webServer: [
    {
      command: `"${python}" -m uvicorn app.main:app --host 127.0.0.1 --port 18137`,
      cwd: "../backend",
      env: { APP_QUEUE_MODE: "sync", APP_DATA_DIR: "../data/e2e", APP_ANALYSIS_SAMPLE_FPS: "2" },
      url: `${backend}/api/health`,
      reuseExistingServer: !process.env.CI,
      timeout: 30_000
    },
    {
      command: "npm run dev -- --hostname 127.0.0.1 --port 13137",
      env: { NEXT_PUBLIC_API_BASE_URL: backend, NEXT_PUBLIC_WS_BASE_URL: "ws://127.0.0.1:18137" },
      cwd: ".",
      url: "http://127.0.0.1:13137",
      reuseExistingServer: !process.env.CI,
      timeout: 60_000
    }
  ]
});
