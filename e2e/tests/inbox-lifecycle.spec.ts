import { expect, test } from "@playwright/test";
import { customerSays, openWidget, seed, staffLogin } from "./helpers";

test("trang chat độc lập /c/{key}, đóng/mở hội thoại, liên kết khách và xóa PII", async ({
  browser,
}) => {
  const staff = await staffLogin(browser);

  // 1. Kiểm tra link /c/{key} trên ChannelsPage và header chống iframe khi mở trực tiếp.
  await staff
    .getByRole("navigation", { name: "Màn hình" })
    .getByRole("button", { name: /Kênh/i })
    .click();
  const openLink = staff.getByRole("link", { name: "Mở trang chat" }).first();
  await expect(openLink).toBeVisible();
  const chatUrl = await openLink.getAttribute("href");
  expect(chatUrl).toBeTruthy();
  expect(chatUrl!).toContain(`/c/${seed.publicKey}`);

  const customerPage = await (await browser.newContext()).newPage();
  const response = await customerPage.goto(chatUrl!, { waitUntil: "domcontentloaded" });
  expect(response?.status()).toBe(200);
  expect(response?.headers()["x-frame-options"]).toBe("DENY");
  expect(response?.headers()["content-security-policy"]).toContain("frame-ancestors 'none'");

  const secret = `Tin độc lập SĐT 0909888777 ${Date.now()}`;
  const input = customerPage.getByLabel("Nhập tin nhắn");
  await input.fill(secret);
  await expect(customerPage.getByRole("button", { name: "Gửi" })).toBeEnabled();
  await input.press("Enter");
  await expect(customerPage.getByRole("log").getByText(secret)).toBeVisible();

  // 2. Quay lại Hộp thư, mở hội thoại vừa nhận realtime.
  await staff
    .getByRole("navigation", { name: "Màn hình" })
    .getByRole("button", { name: /Hộp thư/i })
    .click();
  const convNav = staff.getByRole("navigation", { name: "Danh sách hội thoại" });
  const row = convNav.getByRole("button", { name: new RegExp(secret) });
  await expect(row).toBeVisible();
  await row.click();

  // 3. Đóng và mở lại hội thoại.
  const customerName = (await staff.locator("header.ws-head h2").textContent())?.trim() || "";
  expect(customerName).toBeTruthy();

  await staff.getByRole("button", { name: "Đóng hội thoại", exact: true }).click();
  await expect(staff.getByRole("button", { name: "Mở lại", exact: true })).toBeVisible();
  await expect(staff.getByLabel("Trả lời khách")).toBeDisabled();

  await staff.getByRole("button", { name: "Mở lại", exact: true }).click();
  await expect(staff.getByRole("button", { name: "Đóng hội thoại", exact: true })).toBeVisible();
  await expect(staff.getByLabel("Trả lời khách")).toBeEnabled();

  // 4. Liên kết khách chéo kênh (dùng khách có sẵn trong Hộp thư; chỉ mở widget phụ khi chạy lẻ).
  const bar = staff.getByRole("region", { name: "Khách hàng liên kết chéo kênh" });
  await expect(bar.getByText("Chưa liên kết kênh khác")).toBeVisible();
  await bar.getByRole("button", { name: "Nối khách" }).click();
  const select = bar.getByLabel("Chọn khách hàng cần nối");
  if ((await select.locator("option").count()) <= 1) {
    const { widget: w2 } = await openWidget(browser);
    await customerSays(w2, `Khách phụ liên kết ${Date.now()}`);
    await expect.poll(async () => select.locator("option").count()).toBeGreaterThan(1);
  }
  const targetValue = await select.locator("option").nth(1).getAttribute("value");
  expect(targetValue).toBeTruthy();
  await select.selectOption(targetValue!);
  await bar.getByLabel("Ghi chú liên kết").fill("Cùng SĐT e2e");
  await bar.getByRole("button", { name: "Xác nhận nối" }).click();

  await expect(bar.getByText("Khách liên kết (1)")).toBeVisible();
  await expect(bar.getByText("Cùng SĐT e2e")).toBeVisible();

  // Chuyển sang hội thoại liên kết (chỉ xem, không gộp lịch sử), xác nhận đối xứng rồi gỡ liên kết.
  await bar.locator("button.linked-conv-chip").first().click();
  await expect(bar.getByText("Khách liên kết (1)")).toBeVisible();
  await bar.getByRole("button", { name: "Gỡ liên kết" }).first().click();
  await expect(bar.getByText("Chưa liên kết kênh khác")).toBeVisible();

  // 5. Quay lại hội thoại ban đầu (theo tên khách vì bot có thể đã gửi câu chào làm đổi preview) và xóa PII.
  await convNav.getByRole("button", { name: new RegExp(customerName.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")) }).first().click();
  await staff.getByRole("button", { name: "Xóa dữ liệu cá nhân", exact: true }).click();
  const confirmRegion = staff.getByRole("region", { name: "Xác nhận xóa dữ liệu cá nhân" });
  const confirmBtn = confirmRegion.getByRole("button", { name: "Xác nhận xóa" });
  await expect(confirmBtn).toBeDisabled();

  await confirmRegion.getByLabel("Gõ XOA để xác nhận").fill("XOA");
  await expect(confirmBtn).toBeEnabled();
  await confirmBtn.click();

  await expect(staff.getByRole("heading", { name: "Khách đã xóa dữ liệu" })).toBeVisible();
  await expect(staff.getByRole("log").getByText("[Đã xóa dữ liệu theo yêu cầu]")).toBeVisible();
  await expect(staff.getByRole("log").getByText(secret)).toHaveCount(0);
});
