// Browser end-to-end test of Supabase mode: sign up → pending → admin approval → portal → suspension.
// Run via: python tests/e2e/run_supabase_e2e.py
const { chromium } = require("playwright");
const APP = process.env.APP_URL, SHOTS = process.env.SHOTS, ADM = process.env.ADMISSION_NO;
const results = [];
const check = (name, ok, extra = "") => { results.push({ name, ok, extra }); console.log(`${ok ? "PASS" : "FAIL"}  ${name}${extra ? "  · " + extra : ""}`); };

(async () => {
  const browser = await chromium.launch();
  const errors = [];
  const newPage = async () => {
    const ctx = await browser.newContext({ viewport: { width: 1360, height: 860 } });
    const p = await ctx.newPage();
    p.on("pageerror", (e) => errors.push(e.message));
    p.on("console", (m) => { if (m.type() === "error" && !/status of (401|403|409|429)/.test(m.text())) errors.push(m.text()); });
    p.on("dialog", (d) => d.accept());
    return p;
  };
  const signIn = async (p, id, pw) => {
    await p.goto(APP); await p.waitForSelector("#f input[name=id]");
    await p.fill("#f input[name=id]", id); await p.fill("#f input[name=pw]", pw); await p.click("#go");
  };

  // 1. student signs up
  let p = await newPage();
  await p.goto(APP);
  try { await p.waitForSelector("#f", { timeout: 15000 }); }
  catch (e) { console.log("PAGE:", (await p.textContent("body")).slice(0, 300)); console.log("ERRORS:", errors.join(" | ")); throw e; }
  check("login page shows Google button when enabled", (await p.locator("#g-btn").count()) === 1);
  await p.screenshot({ path: SHOTS + "/1-login.png" });
  await p.click("[data-m=signup]"); await p.waitForSelector("input[name=full_name]");
  await p.fill("input[name=full_name]", "Ali Hassan"); await p.fill("input[name=username]", "ali.h");
  await p.waitForTimeout(600);
  check("username availability check", /available/.test(await p.textContent("#u-hint")));
  await p.fill("input[name=number]", ADM); await p.fill("input[name=email]", "ali@example.com"); await p.fill("input[name=pw]", "student-pass-123");
  await p.screenshot({ path: SHOTS + "/2-signup.png" });
  await p.click("#go"); await p.waitForSelector("text=Check your email");
  check("sign-up asks to confirm email", true);

  // 2. student signs in with USERNAME → pending gate
  await signIn(p, "ali.h", "student-pass-123");
  await p.waitForSelector("text=Waiting for approval", { timeout: 15000 });
  check("pending student sees the approval gate (username login)", true);
  await p.screenshot({ path: SHOTS + "/3-pending.png" });
  const direct = await p.evaluate(async () => (await fetch("/api/students", { headers: { Authorization: "Bearer " + JSON.parse(Object.entries(localStorage).find(([k]) => k.endsWith("-auth-token"))[1]).access_token } })).status);
  check("pending student's token is refused by the school API", direct === 403, `status ${direct}`);
  await p.click("#out"); await p.waitForSelector("#f input[name=id]");

  // 3. wrong password gives the same generic message for username and email
  await signIn(p, "ali.h", "wrong-password");
  await p.waitForSelector("#auth-msg .notice-bar");
  check("wrong password → generic error", /don't match/.test(await p.textContent("#auth-msg")));

  // 4. owner (bootstrapped super admin) approves
  const owner = await newPage();
  await signIn(owner, "owner@school.pk", "owner-pass-123");
  await owner.waitForSelector(".shell", { timeout: 15000 });
  check("super admin enters the principal portal", (await owner.textContent(".user-chip")).includes("Principal"));
  await owner.waitForTimeout(1200);
  const badge = await owner.locator('[data-count="registrations"]').textContent().catch(() => "");
  check("sidebar shows pending registrations", badge.trim() === "1", `badge "${badge}"`);
  await owner.goto(APP + "/#/settings?tab=users"); await owner.waitForSelector("[data-ok]");
  await owner.screenshot({ path: SHOTS + "/4-registrations.png" });
  await owner.click("[data-ok]"); await owner.waitForSelector(".ref-hint span");
  await owner.waitForTimeout(500);
  const hint = await owner.textContent(".ref-hint");
  check("approval links to the real student record", hint.includes("✓"), hint.trim());
  await owner.screenshot({ path: SHOTS + "/5-approve.png" });
  await owner.click("#fm-ok"); await owner.waitForSelector("text=No one is waiting for approval.");
  check("request approved", true);

  // 5. student now enters their portal
  await p.goto(APP); await signIn(p, "ali@example.com", "student-pass-123");
  await p.waitForSelector(".shell", { timeout: 15000 });
  const chip = await p.textContent(".user-chip");
  check("approved student sees the student portal", chip.includes("Student"), chip.replace(/\s+/g, " ").trim());
  await p.screenshot({ path: SHOTS + "/6-student-home.png" });
  const blocked = await p.evaluate(async () => {
    const tok = JSON.parse(Object.entries(localStorage).find(([k]) => k.endsWith("-auth-token"))[1]).access_token;
    const h = { Authorization: "Bearer " + tok };
    return [(await fetch("/api/students", { headers: h })).status, (await fetch("/api/admin/accounts", { headers: h })).status,
            (await fetch("/api/fees/defaulters", { headers: h })).status];
  });
  check("student can't list students, accounts or defaulters", blocked.every((s) => s === 403), blocked.join(","));

  // 6. owner suspends the student → student is locked out
  await owner.goto(APP + "/#/settings?tab=users"); await owner.waitForSelector("[data-t=accounts]");
  await owner.click("[data-t=accounts]"); await owner.waitForSelector("[data-sus]");
  await owner.screenshot({ path: SHOTS + "/7-accounts.png" });
  await owner.click("[data-sus]"); await owner.fill("#cb-in", "Testing suspension"); await owner.click("#cb-ok");
  await owner.waitForSelector("[data-act]");
  await p.waitForTimeout(500); await p.reload();
  await p.waitForSelector("text=This account is suspended", { timeout: 15000 });
  check("suspended student is locked out", true);
  await p.screenshot({ path: SHOTS + "/8-suspended.png" });

  check("no JavaScript errors", errors.length === 0, errors.slice(0, 3).join(" | "));
  await browser.close();
  const failed = results.filter((r) => !r.ok).length;
  console.log(`\n${results.length - failed}/${results.length} checks passed`);
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
