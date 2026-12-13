import { defineConfig } from "@playwright/test";
import { randomBytes } from "node:crypto";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const baseURL = "http://127.0.0.1:5173";
const dbDir = mkdtempSync(join(tmpdir(), "outthere-e2e-"));
const python = process.env.PYTHON ?? "python";

export default defineConfig({
  testDir: "./tests",
  timeout: 60_000,
  use: {
    baseURL,
    timezoneId: "UTC",
    launchOptions: process.env.CHROMIUM_PATH
      ? {
          executablePath: process.env.CHROMIUM_PATH,
          args: ["--disable-dev-shm-usage"],
        }
      : {},
  },
  reporter: "list",
  webServer: [
    {
      command:
        '"' +
        python +
        '" -m uvicorn app:production_app --factory --host 127.0.0.1 --port 8000',
      cwd: "../backend",
      url: "http://127.0.0.1:8000/openapi.json",
      env: {
        DB_PATH: join(dbDir, "test.sqlite3"),
        JWT_SECRET: randomBytes(32).toString("hex"),
        ADMIN_EMAIL: "admin@example.test",
        ADMIN_PASSWORD: "local-test-admin-password",
        NO_PROXY: "127.0.0.1,localhost",
      },
    },
    {
      command:
        process.env.E2E_PREVIEW === "1"
          ? "npm run preview -- --host 127.0.0.1 --port 5173 --strictPort"
          : "npm run dev -- --host 127.0.0.1 --strictPort",
      url: baseURL,
    },
  ],
});
