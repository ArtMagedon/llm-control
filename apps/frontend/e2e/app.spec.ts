import { expect, test } from "@playwright/test";

async function mockControlPlane(page: import("@playwright/test").Page) {
  const tokens: Array<Record<string, unknown>> = [];
  const observed: { tokenExpiry: string | null } = { tokenExpiry: null };
  await page.route("**/api/**", async route => {
    const request = route.request();
    const url = new URL(request.url());
    const method = request.method();
    const path = url.pathname;

    if (path === "/api/auth/me" && method === "GET") {
      await route.fulfill({ status: 401, json: { detail: "Authentication required" } });
      return;
    }
    if (path === "/api/auth/login" && method === "POST") {
      await route.fulfill({ status: 200, json: { username: "admin" } });
      return;
    }
    if (path === "/api/auth/logout" && method === "POST") {
      await route.fulfill({ status: 200, json: { ok: true } });
      return;
    }
    if (path === "/api/system/status" && method === "GET") {
      await route.fulfill({
        status: 200,
        json: { status: "OFFLINE", last_seen_seconds_ago: null, active_model: null, snapshot: {} },
      });
      return;
    }
    if (path === "/api/models" && method === "GET") {
      await route.fulfill({ status: 200, json: { available: false, models: [], active_model: null, loaded: [], stale: true } });
      return;
    }
    if (path === "/api/tokens" && method === "GET") {
      await route.fulfill({ status: 200, json: tokens });
      return;
    }
    if (path === "/api/tokens" && method === "POST") {
      const body = request.postDataJSON() as { name: string; expires_at: string | null };
      observed.tokenExpiry = body.expires_at;
      const token = {
        id: 1,
        name: body.name,
        token: "sk-e2e-test-token-visible-once",
        prefix: "sk-e2e-tes",
      };
      tokens.push({
        id: token.id,
        name: token.name,
        prefix: token.prefix,
        created_at: new Date().toISOString(),
        expires_at: body.expires_at,
        last_used_at: null,
        revoked_at: null,
        disabled_at: null,
      });
      await route.fulfill({ status: 200, json: token });
      return;
    }
    if (path === "/api/logs" && method === "GET") {
      await route.fulfill({ status: 200, json: [] });
      return;
    }
    if (path === "/api/settings" && method === "GET") {
      await route.fulfill({
        status: 200,
        json: { active_model: null, generation_defaults: { temperature: 0.7, top_p: 0.9, top_k: 40, num_ctx: 8192, num_predict: 2048 }, ollama: { keep_alive: "5m" } },
      });
      return;
    }
    if (path === "/api/settings" && method === "PUT") {
      await route.fulfill({ status: 200, json: { generation_defaults: {} } });
      return;
    }
    await route.fulfill({ status: 404, json: { detail: "Not mocked in E2E test" } });
  });
  return observed;
}

test("admin can use the control panel when the compute node is offline", async ({ page }) => {
  const observed = await mockControlPlane(page);
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "LLM Control" })).toBeVisible();
  await page.getByLabel("Username").fill("admin");
  await page.getByLabel("Password").fill("correct-horse-battery-staple");
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
  await expect(page.getByText("Compute offline")).toBeVisible();
  await expect(page.getByRole("button", { name: "Wake PC" })).toBeVisible();

  await page.getByRole("button", { name: "Models", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Model library" })).toBeVisible();
  await expect(page.getByText("No models found")).toBeVisible();

  await page.getByRole("button", { name: "API tokens" }).click();
  await expect(page.getByRole("heading", { name: "Create API token" })).toBeVisible();
  await page.getByLabel("Token name").fill("E2E OpenCode");
  await page.getByLabel("Token expiration").selectOption("30");
  await page.getByRole("button", { name: "Create token" }).click();
  await expect(page.getByText("sk-e2e-test-token-visible-once")).toBeVisible();
  expect(observed.tokenExpiry).not.toBeNull();
  const expiryTime = new Date(observed.tokenExpiry as string).getTime();
  expect(expiryTime).toBeGreaterThan(Date.now() + 29 * 24 * 60 * 60 * 1000);
  expect(expiryTime).toBeLessThan(Date.now() + 31 * 24 * 60 * 60 * 1000);
  await expect(page.getByText("Copy this token now. It will not be shown again.")).toBeVisible();
});
