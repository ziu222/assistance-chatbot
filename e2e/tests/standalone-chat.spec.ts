import { expect, test } from "@playwright/test";
import { seed, staffLogin } from "./helpers";

test("ChannelsPage hiển thị link /c/{key} và trang chat độc lập gửi tin vào Inbox", async ({
  browser,
}) => {
  const staff = await staffLogin(browser);
  await staff.getByRole("navigation", { name: "Màn hình" }).getByRole("button", { name: /Kênh/i }).click();

  const openLink = staff.getByRole("link", { name: "Mở trang chat" }).first();
  await expect(openLink).toBeVisible();
  const chatUrl = await openLink.getAttribute("href");
  expect(chatUrl).toBeTruthy();
  expect(chatUrl!).toContain(`/c/${seed.publicKey}`);

  // Mở trang chat độc lập /c/{key} và kiểm tra header chống nhúng iframe.
  const customerPage = await (await browser.newContext()).newPage();
  const response = await customerPage.goto(chatUrl!, { waitUntil: "domcontentloaded" });
  expect(response?.status()).toBe(200);
  expect(response?.headers()["x-frame-options"]).toBe("DENY");
  expect(response?.headers()["content-security-policy"]).toContain("frame-ancestors 'none'");

  const message = `Tin từ trang chat độc lập ${Date.now()}`;
  const input = customerPage.getByLabel("Nhập tin nhắn");
  await input.fill(message);
  await expect(customerPage.getByRole("button", { name: "Gửi" })).toBeEnabled();
  await input.press("Enter");
  await expect(customerPage.getByRole("log").getByText(message)).toBeVisible();

  // Quay lại Hộp thư xác nhận tin nhắn đã vào realtime.
  await staff.getByRole("navigation", { name: "Màn hình" }).getByRole("button", { name: /Hộp thư/i }).click();
  await expect(
    staff
      .getByRole("navigation", { name: "Danh sách hội thoại" })
      .getByRole("button", { name: new RegExp(message) }),
  ).toBeVisible();
});
