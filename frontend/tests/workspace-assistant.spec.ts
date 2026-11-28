import { expect, test } from "@playwright/test"

test("Workspace 助手在保存资料后给出下一步，刷新后保持一致", async ({
  page,
}) => {
  await page.goto("/")
  const token = await page.evaluate(() => localStorage.getItem("access_token"))
  expect(token).toBeTruthy()
  const headers = { Authorization: `Bearer ${token}` }
  const created = await page.request.post("/api/v1/workspaces/", {
    headers,
    data: { name: `助手验收 ${Date.now()}` },
  })
  expect(created.ok()).toBeTruthy()
  const workspace = (await created.json()) as { id: string }

  try {
    await page.goto(`/workspaces/${workspace.id}`)
    const assistant = page.getByRole("region", { name: "Workspace 分析引导" })
    await expect(
      page.getByRole("list", { name: "整体分析流程" }).locator("li"),
    ).toHaveCount(7)
    await expect(assistant).toContainText("先上传 PDF/TXT")
    await page
      .locator("#workspace-text")
      .fill("测试集团资料：一家中国内地公司。")
    await page.getByRole("button", { name: "保存文字" }).click()
    await expect(assistant).toContainText("已收到 1 份资料")
    await expect(
      assistant.getByRole("button", { name: "开始分析" }),
    ).toBeVisible()

    await page.reload()
    await expect(assistant).toContainText("已收到 1 份资料")
    await assistant.getByText("补充或查看原始资料").click()
    await expect(
      page.getByText("测试集团资料：一家中国内地公司。", { exact: true }),
    ).toBeVisible()
  } finally {
    await page.request.delete(`/api/v1/workspaces/${workspace.id}`, { headers })
  }
})
