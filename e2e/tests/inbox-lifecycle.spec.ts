import { expect, test } from "@playwright/test";
import { customerSays, openWidget, staffLogin } from "./helpers";

test("đóng và mở lại hội thoại từ Inbox", async ({ browser }) => {
  const staff = await staffLogin(browser);
  const { widget } = await openWidget(browser);
  const text = `Cần hỗ trợ đóng mở ${Date.now()}`;
  await customerSays(widget, text);

  const row = staff
    .getByRole("navigation", { name: "Danh sách hội thoại" })
    .getByRole("button", { name: new RegExp(text) });
  await expect(row).toBeVisible();
  await row.click();

  await staff.getByRole("button", { name: "Đóng hội thoại" }).click();
  await expect(staff.getByRole("button", { name: "Mở lại" })).toBeVisible();
  await expect(staff.getByLabel("Trả lời khách")).toBeDisabled();

  await staff.getByRole("button", { name: "Mở lại" }).click();
  await expect(staff.getByRole("button", { name: "Đóng hội thoại" })).toBeVisible();
  await expect(staff.getByLabel("Trả lời khách")).toBeEnabled();
});

test("liên kết khách chéo kênh, xem hội thoại liên kết và gỡ liên kết", async ({ browser }) => {
  const staff = await staffLogin(browser);
  const { widget: w1 } = await openWidget(browser);
  const { widget: w2 } = await openWidget(browser);
  const stamp = Date.now();
  const text1 = `Khách A hỏi đơn ${stamp}`;
  const text2 = `Khách B hỏi thêm ${stamp}`;

  await customerSays(w1, text1);
  await customerSays(w2, text2);

  const nav = staff.getByRole("navigation", { name: "Danh sách hội thoại" });
  const row1 = nav.getByRole("button", { name: new RegExp(text1) });
  await expect(row1).toBeVisible();
  await row1.click();

  const bar = staff.getByRole("region", { name: "Khách hàng liên kết chéo kênh" });
  await expect(bar.getByText("Chưa liên kết kênh khác")).toBeVisible();

  await bar.getByRole("button", { name: "Nối khách" }).click();
  const select = bar.getByLabel("Chọn khách hàng cần nối");
  await expect
    .poll(async () => select.locator("option").count())
    .toBeGreaterThan(1);
  const targetValue = await select.locator("option").nth(1).getAttribute("value");
  expect(targetValue).toBeTruthy();
  await select.selectOption(targetValue!);
  await bar.getByLabel("Ghi chú liên kết").fill("Cùng SĐT e2e");
  await bar.getByRole("button", { name: "Xác nhận nối" }).click();

  await expect(bar.getByText("Khách liên kết (1)")).toBeVisible();
  await expect(bar.getByText("Cùng SĐT e2e")).toBeVisible();

  // Chuyển sang hội thoại liên kết (chỉ xem, không gộp lịch sử) và xác nhận đối xứng.
  await bar.locator("button.linked-conv-chip").first().click();
  await expect(bar.getByText("Khách liên kết (1)")).toBeVisible();

  await bar.getByRole("button", { name: "Gỡ liên kết" }).first().click();
  await expect(bar.getByText("Chưa liên kết kênh khác")).toBeVisible();
});

test("xóa dữ liệu cá nhân (PII) của khách hàng yêu cầu gõ XOA", async ({ browser }) => {
  const staff = await staffLogin(browser);
  const { widget } = await openWidget(browser);
  const secret = `SĐT bí mật 0909888777 ${Date.now()}`;
  await customerSays(widget, secret);

  const row = staff
    .getByRole("navigation", { name: "Danh sách hội thoại" })
    .getByRole("button", { name: new RegExp(secret) });
  await expect(row).toBeVisible();
  await row.click();

  await staff.getByRole("button", { name: "Xóa dữ liệu cá nhân" }).click();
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
