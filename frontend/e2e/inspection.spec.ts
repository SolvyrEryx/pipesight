import { execFileSync } from "node:child_process";
import { readFile } from "node:fs/promises";
import { expect, test, type Page } from "@playwright/test";

const api = "http://127.0.0.1:18137";

async function login(page: Page) {
  await page.goto("/");
  await page.getByPlaceholder("MW-001").fill("MW-001");
  await page.getByPlaceholder("123456").fill("123456");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Upload sewer camera footage" })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
}

test("location can be skipped or entered before a scan", async ({ page }, testInfo) => {
  const videoPath = testInfo.outputPath("location-dialog.mp4");
  execFileSync("ffmpeg", [
    "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=5",
    "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p", videoPath,
  ]);

  await login(page);
  await page.locator('input[type="file"]').setInputFiles(videoPath);
  await expect(page.getByText("Add an optional location")).toBeVisible();
  await expect(page.getByRole("button", { name: "Start scan without location" })).toBeEnabled();
  const startWithLocation = page.getByRole("button", { name: "Start scan", exact: true });
  await expect(startWithLocation).toBeDisabled();
  await page.getByRole("button", { name: "Address", exact: true }).click();
  await page.getByLabel("Address", { exact: true }).fill("Example Street");
  await expect(startWithLocation).toBeEnabled();
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(page.getByText("Add an optional location")).toBeHidden();
});

test("runs real YOLO upload, evidence review, and CSV", async ({ page, request }) => {
  const testVideo = process.env.PIPESIGHT_TEST_VIDEO;
  test.skip(!testVideo, "Set PIPESIGHT_TEST_VIDEO to the documented CCTV test clip.");
  const filename = `cctv-e2e-${Date.now()}.mp4`;
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    return url.hostname === "127.0.0.1" ? route.continue() : route.abort();
  });
  await login(page);
  await page.locator('input[type="file"]').setInputFiles({
    name: filename, mimeType: "video/mp4", buffer: await readFile(testVideo!),
  });
  const scan = page.waitForResponse(r => r.url().endsWith("/analyze") && r.request().method() === "POST");
  await page.getByRole("button", { name: "Start scan without location" }).click();
  const job = await (await scan).json();
  expect(job).toMatchObject({ status: "completed", model_id: "pipesight-yolo11n" });
  const eventUrl = `${api}/api/videos/${job.video_id}/events`;
  const initialEvents = await (await request.get(eventUrl)).json();
  expect(initialEvents.some((event: { detection_count: number }) => event.detection_count > 1)).toBeTruthy();

  await page.getByRole("button", { name: /^Inspections/ }).first().click();
  const row = page.locator(".street-row").filter({ hasText: filename.replace(".mp4", "") });
  await row.getByRole("button", { name: / open$/ }).click();
  await expect(page.getByText("Pending review", { exact: true })).toBeVisible();

  const review = async (button: string, decision: string, play: boolean) => {
    await page.locator(".col-open .finding-card").first().click();
    await expect(page.getByRole("img", { name: /^Detection frame for/ })).toBeVisible();
    if (play) {
      await page.getByRole("button", { name: /^Play video at/ }).click();
      await page.waitForFunction(() => (document.querySelector("video")?.readyState ?? 0) >= 1);
      await page.locator("video").evaluate(v => (v as HTMLVideoElement).play());
      await page.waitForFunction(() => (document.querySelector("video")?.currentTime ?? 0) > 0.15);
      await page.getByRole("button", { name: "Show frame" }).click();
    }
    await page.getByPlaceholder("Add a review note…").fill(`Browser test ${decision}`);
    const save = page.waitForResponse(r =>
      r.url().endsWith("/review") && r.request().method() === "PATCH" &&
      r.request().postDataJSON()?.status === decision,
    );
    await page.getByRole("button", { name: button }).click();
    expect(await (await save).json()).toMatchObject({
      review_status: decision, review_note: `Browser test ${decision}`,
    });
    await page.getByRole("button", { name: "Close finding" }).click();
  };

  await review("Confirm finding", "accepted", true);
  await review("Reject finding", "rejected", false);
  await expect(page.locator(".col-conf .finding-card")).toHaveCount(1);
  await expect(page.locator(".col-rej .finding-card")).toHaveCount(1);

  const exportDownload = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download findings CSV" }).click();
  const download = await exportDownload;
  const csv = await readFile(await download.path(), "utf8");
  expect(csv).toContain("start_sec,end_sec,evidence_sec");
  expect(csv).toContain(filename);
  expect(csv).toContain(",accepted,Browser test accepted");
  expect(csv).toContain(",rejected,Browser test rejected");
  const persisted = await (await request.get(eventUrl)).json();
  expect(persisted).toEqual(expect.arrayContaining([
    expect.objectContaining({ review_status: "accepted" }),
    expect.objectContaining({ review_status: "rejected" }),
  ]));
});

test("reviews and exports reinspection timestamps from an edited CCTV upload", async ({ page, request }) => {
  const editedVideo = process.env.PIPESIGHT_VISIBILITY_TEST_VIDEO;
  test.skip(!editedVideo, "Set PIPESIGHT_VISIBILITY_TEST_VIDEO to the documented edited CCTV fixture.");
  const filename = `visibility-edited-demo-${Date.now()}.mp4`;
  await page.route("**/*", route => {
    return new URL(route.request().url()).hostname === "127.0.0.1" ? route.continue() : route.abort();
  });
  await login(page);
  await page.locator('input[type="file"]').setInputFiles({
    name: filename, mimeType: "video/mp4", buffer: await readFile(editedVideo!),
  });
  const scan = page.waitForResponse(r => r.url().endsWith("/analyze") && r.request().method() === "POST");
  await page.getByRole("button", { name: "Start scan without location" }).click();
  const job = await (await scan).json();
  expect(job).toMatchObject({ status: "completed", model_id: "pipesight-yolo11n" });
  const visibilityUrl = `${api}/api/videos/${job.video_id}/visibility`;
  const inspection = await (await request.get(visibilityUrl)).json();
  expect(inspection.gaps.map((gap: { reason: string }) => gap.reason)).toEqual(["dark", "blurry"]);
  expect(inspection.gaps[0].start_sec).toBeCloseTo(1.75, 1);
  expect(inspection.gaps[0].end_sec).toBeCloseTo(4.75, 1);
  expect(inspection.gaps[1].start_sec).toBeCloseTo(5.75, 1);
  expect(inspection.gaps[1].end_sec).toBeCloseTo(8.75, 1);

  async function openReview() {
    await page.getByRole("button", { name: /^Inspections/ }).first().click();
    const row = page.locator(".street-row").filter({ hasText: filename.replace(".mp4", "") });
    await row.click();
    await expect(page.getByRole("heading", { name: "Inspection details" })).toBeVisible();
    await expect(page.getByText(/No location|No confirmed coordinates|location not available/i)).toHaveCount(0);
    await row.getByRole("button", { name: / open$/ }).click();
    await expect(page.getByRole("region", { name: "Visibility timeline" })).toBeVisible();
  }
  await openReview();
  await page.getByRole("button", { name: "Import camera log" }).click();
  await page.getByLabel("Camera distance CSV").setInputFiles({
    name: "demo-camera-log.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("timestamp_sec,distance_m\n" + Array.from({ length: 13 }, (_, n) => `${n},${12 + 2 * n}`).join("\n")),
  });
  await page.getByLabel("Pipe ID").fill("DEMO-PIPE-07");
  await page.getByLabel("Simulated demo readings").check();
  await page.getByRole("button", { name: "Save camera log" }).click();
  await expect(page.getByText(/Pipe DEMO-PIPE-07.*Simulated demo log/)).toBeVisible();
  const georeferenced = await (await request.get(visibilityUrl)).json();
  expect(georeferenced.gaps[0].start_m).toBeCloseTo(15.5035, 3);
  expect(georeferenced.gaps[0].end_m).toBeCloseTo(21.5095, 3);
  expect(georeferenced.gaps[1].evidence_m).toBeCloseTo(28.016, 3);
  const track = page.getByTestId("visibility-track");
  const dark = track.getByRole("button", { name: /^Too dark/ });
  const blurry = track.getByRole("button", { name: /^Blurry/ });
  await dark.click();
  await expect(page.getByText("15.50 → 21.51 m along the pipe")).toBeVisible();
  const player = page.getByLabel("Visibility gap clip");
  await expect(player).toBeVisible();
  await page.waitForFunction(() => {
    const video = document.querySelector<HTMLVideoElement>('video[aria-label="Visibility gap clip"]');
    return video && video.readyState >= 1 && video.currentTime > 1.3;
  });
  const poster = await player.getAttribute("poster");
  expect((await request.get(poster!)).ok()).toBeTruthy();
  await player.evaluate(video => (video as HTMLVideoElement).play());
  await page.waitForFunction(() => {
    const video = document.querySelector<HTMLVideoElement>('video[aria-label="Visibility gap clip"]');
    return video && video.currentTime > 1.65;
  });
  await page.getByRole("button", { name: "Flag for reinspection" }).click();
  await expect(page.getByText("Flagged for reinspection", { exact: true })).toBeVisible();
  await blurry.click();
  await expect(page.getByText(/Sharpness score/)).toBeVisible();
  await page.getByRole("button", { name: "Flag for reinspection" }).click();
  const csvLink = page.getByRole("link", { name: "Download reinspection CSV (2)", exact: true });
  await expect(csvLink).toBeVisible();
  const downloadPromise = page.waitForEvent("download");
  await csvLink.click();
  const download = await downloadPromise;
  const csv = await readFile(await download.path(), "utf8");
  if (process.env.PIPESIGHT_REINSPECTION_CSV) {
    await download.saveAs(process.env.PIPESIGHT_REINSPECTION_CSV);
  }
  expect(csv.split(/\r?\n/).filter(line => line.trim())).toHaveLength(3);
  expect(csv).toContain(`,${filename},dark,1.752,4.755,`);
  expect(csv).toContain(`,${filename},blurry,5.756,8.759,`);
  expect(csv).toContain(",simulated,DEMO-PIPE-07");
  const handoffPromise = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download offline handoff" }).click();
  const handoff = await handoffPromise;
  const zip = await readFile(await handoff.path());
  expect(zip.subarray(0, 2).toString()).toBe("PK");
  expect(zip.includes(Buffer.from("index.html"))).toBeTruthy();
  expect(zip.includes(Buffer.from("clips/002.mp4"))).toBeTruthy();
  if (process.env.PIPESIGHT_HANDOFF_ZIP) await handoff.saveAs(process.env.PIPESIGHT_HANDOFF_ZIP);

  await page.reload();
  const signIn = page.getByRole("heading", { name: "Sign in" });
  const dashboard = page.getByRole("heading", { name: "Upload sewer camera footage" });
  await expect(signIn.or(dashboard)).toBeVisible();
  if (await signIn.isVisible()) await login(page);
  await openReview();
  await expect(csvLink).toBeVisible();
  await expect(page.getByText(/Pipe DEMO-PIPE-07.*Simulated demo log/)).toBeVisible();
  await dark.click();
  await page.getByRole("button", { name: "Remove reinspection flag" }).click();
  await expect(page.getByRole("link", { name: "Download reinspection CSV (1)", exact: true })).toBeVisible();
  const saved = await (await request.get(visibilityUrl)).json();
  expect(saved.gaps[0].flagged_at).toBeNull();
  expect(saved.gaps[1].flagged_at).toBeTruthy();
  await page.getByRole("button", { name: "Flag for reinspection" }).click();
  await expect(csvLink).toBeVisible();
});
