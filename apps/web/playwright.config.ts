import { defineConfig } from "@playwright/test";
const apiPort = process.env.COTA_E2E_API_PORT ?? "8000";
const webPort = process.env.COTA_E2E_WEB_PORT ?? "5173";
const webOrigin = `http://127.0.0.1:${webPort}`;
const isolatedPorts = apiPort !== "8000" || webPort !== "5173";
export default defineConfig({
  testDir: "tests",
  workers: 1,
  timeout: 210000,
  use: {
    baseURL: webOrigin,
    viewport: { width: 1360, height: 830 },
  },
  webServer: [
    {
      command: `python -m uvicorn cota.api:app --app-dir backend/src --host 127.0.0.1 --port ${apiPort} --no-access-log`,
      cwd: "../..",
      url: `http://127.0.0.1:${apiPort}/api/v1/health/ready`,
      env: { APP_ORIGIN: webOrigin },
      reuseExistingServer: !isolatedPorts,
    },
    {
      command: `npm run dev -- --port ${webPort}`,
      url: webOrigin,
      env: { COTA_API_PORT: apiPort },
      reuseExistingServer: !isolatedPorts,
    },
  ],
});
