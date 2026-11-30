import { defineConfig } from '@playwright/test';

// Design captures; not part of `pnpm test:e2e`. From apps/spot64-web, with
// Stockfish on PATH:
//   SCREENS_SET=<name> pnpm exec playwright test -c tests/design/playwright.config.ts
// Writes whole-page pictures and measurements.json to docs/design/screens/<name>/
// against a real server with a fresh database in the system temporary folder.
const port = Number(process.env.SCREENS_PORT ?? 8064);
const desktop = { width: 1440, height: 900 };
const phone = { width: 390, height: 844 };

export default defineConfig({
  testDir: '.',
  testMatch: process.env.SCREENS_SET ? 'screens.ts' : 'access.ts',
  workers: 1,
  timeout: 120_000,
  reporter: 'list',
  outputDir: '../../test-results/design',
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    serviceWorkers: 'block',
    actionTimeout: 20_000,
  },
  projects: (['light', 'dark'] as const).flatMap(colorScheme => [
    { name: `${colorScheme}-desktop`, use: { colorScheme, viewport: desktop } },
    { name: `${colorScheme}-phone`, use: { colorScheme, viewport: phone, hasTouch: true } },
  ]),
  webServer: {
    command: `bash serve.sh ${port}`,
    cwd: import.meta.dirname,
    url: `http://127.0.0.1:${port}/health`,
    timeout: 240_000,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 10_000 },
    reuseExistingServer: false,
  },
});
