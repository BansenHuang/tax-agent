# Pillar Two 演示案例与底座验收

[输入版测试 PDF](../../output/pdf/fictional_group_input_2026.pdf) 包含集团股权、公司职能、交易和计算基础数据，不提供计算结果。后续做 Calculator 时，应使用这一份作为上传输入。

[结构化计算输入](./fictional_group_input_2026.json) 与输入版 PDF 使用同一组财务数字，可直接作为基础计算 API 的 JSON 请求体。PDF 解析尚未接入计算流程，计算结果也尚未持久化。

[原演示案例 PDF](../../output/pdf/fictional_group_2026.pdf) 包含旧版答案，仅用于回看，不可作为新版计算器的预期结果。旧版直接给定实质性所得排除额 20；新版依据工资、有形资产和 2026 年过渡比例算出 27.42，因此补足税结果不同。本目录的 `fictional_group_2026.txt` 保留为旧版可编辑原稿。虚构案例与 `knowledge/pillar_two/` 的 OECD 原文分开存放，避免把演示数字当作法规事实。

## 案例用途

- **当前阶段**：核验 Workspace 和输入资料的保存、读取、下载及刷新后的持久化。
- **计算器阶段**：核对简化的收入门槛、辖区 ETR 和辖区补足税计算。期望结果写在案例文件第四、五节。
- **范围限制**：案例直接给出已调整的 GloBE Income、Adjusted Covered Taxes 和 Substance-based Income Exclusion；不能据此验证这些数值的上游计算，也不能验证 IIR、UTPR、QDMTT 或真实国家的适用法律。

本案例的公式参照 [OECD GloBE Model Rules (2021)](https://www.oecd.org/content/dam/oecd/en/publications/reports/2021/12/tax-challenges-arising-from-digitalisation-of-the-economy-global-anti-base-erosion-model-rules-pillar-two_eed81a23/782bac33-en.pdf) Article 1.1、5.1、5.2。案例数字及结果由本项目构造，并非 OECD 官方示例。

## 用当前页面手动核验底座

1. 登录后创建名为“星河集团 Pillar Two 2026”的 Workspace；在侧栏打开详情页，刷新浏览器，确认名称和详情仍在。
2. 在“文字输入”中填写“案例备注：2026 年先验证 B 国 ETR 与补足税。”并保存；刷新页面，确认文字仍显示。
3. 在“上传文件”中选择 `output/pdf/fictional_group_input_2026.pdf`，确认列表出现该文件；刷新页面，确认文件仍显示。
4. 点击“下载”，与原文件比较内容；若用命令行，可分别对原文件与下载文件运行 `shasum -a 256 <文件路径>`，两项哈希应相同。
5. 再创建一个 Workspace，确认两个 Workspace 的资料列表互不混合。重新登录后检查资料仍可读取。
6. 如果要核验删除清理，先记录测试 Workspace 的 `owner_id` 和 `workspace_id`，删除该 Workspace 后检查 `data/workspaces/<owner_id>/<workspace_id>/` 已被清理。此步骤会删除该测试 Workspace 及其资料。

上述步骤目前能核验 [开发计划](../../docs/development_plan.md)中的 Workspace、文件与文字输入，以及这些数据的持久化。**分析结果复用与缓存**需要业务分析结果和缓存实现后再验收；当前页面也不会计算案例中的 6.5。
