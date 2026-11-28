# Pillar Two / GloBE 资料

本目录用于开发和验证 Pillar Two 资料提取与计算功能。规则适用时应同时记录司法管辖区、纳税年度和文件版本；OECD 文件不能代替各地已生效的国内法。

## 已保存文件

| 文件 | 发布日期 / 版本 | 来源 | 用途 |
| --- | --- | --- | --- |
| `00_pwc_data_input_catalog_2023.pdf` | PwC，2023；原有文件，未重新下载 | 原文件名：`ch-fy23-pwc-pillar-two-data-input-catalog.pdf` | 输入字段目录参考。它不是 OECD 规则文件，也不是计算结果标准。 |
| `01_oecd_globe_model_rules_2021.pdf` | 2021-12-20 | [OECD 官方出版页](https://www.oecd.org/en/publications/tax-challenges-arising-from-digitalisation-of-the-economy-global-anti-base-erosion-model-rules-pillar-two_782bac33-en.html) · [PDF](https://www.oecd.org/content/dam/oecd/en/publications/reports/2021/12/tax-challenges-arising-from-digitalisation-of-the-economy-global-anti-base-erosion-model-rules-pillar-two_eed81a23/782bac33-en.pdf) | GloBE Model Rules 基础规范，供定义规则结构、术语及计算流程。 |
| `02_oecd_globe_commentary_2026.pdf` | 2026-05-28；整合截至 2026-01 发布的 Agreed Administrative Guidance | [OECD 官方出版页](https://www.oecd.org/en/publications/2026/05/tax-challenges-arising-from-the-digitalisation-of-the-economy-consolidated-commentary-to-the-global-anti-base-erosion-model-rules-2026_24289ddf.html) · [PDF](https://www.oecd.org/content/dam/oecd/en/publications/reports/2026/05/tax-challenges-arising-from-the-digitalisation-of-the-economy-consolidated-commentary-to-the-global-anti-base-erosion-model-rules-2026_24289ddf/4377e89f-en.pdf) | 解释 Model Rules 和示例适用方式，辅助实现规则及理解边界。 |
| `03_oecd_globe_information_return_2026.pdf` | 2026-09-11；适用于 2025-12-31 或之后开始的财年 GIR 申报 | [OECD 官方出版页](https://www.oecd.org/en/publications/2026/09/tax-challenges-arising-from-the-digitalisation-of-the-economy-globe-information-return-september-2026_16d0f09e.html) · [PDF](https://www.oecd.org/content/dam/oecd/en/publications/reports/2026/09/tax-challenges-arising-from-the-digitalisation-of-the-economy-globe-information-return-september-2026_16d0f09e/0f9da895-en.pdf) | 校准 GIR 申报字段和数据结构。OECD 页面说明该版本纳入 2026 年 1 月 Side-by-Side Package。 |
| `04_oecd_globe_illustrative_examples_2025.pdf` | OECD，2025 | [OECD 官方文件页 / PDF](https://www.oecd.org/content/dam/oecd/en/topics/policy-sub-issues/global-minimum-tax/tax-challenges-arising-from-the-digitalisation-of-the-economy-global-anti-erosion-model-rules-pillar-two-examples.pdf) | 官方示例，可整理成带输入、预期计算过程和结果的回归样例。使用前应记录对应规则条款和示例版本。 |
| `05_oecd_side_by_side_package_2026.pdf` | 2026-01 | [OECD 官方 PDF](https://www.oecd.org/content/dam/oecd/en/topics/policy-sub-issues/global-minimum-tax/side-by-side-package.pdf) · [OECD 说明](https://www.oecd.org/en/events/2026/01/global-minimum-tax-understanding-the-side-by-side-package.html) | 补充 2026 年 Side-by-Side Package，包括相关安全港和简化安排。落地时需进一步核对适用条件及当地实施。 |

## 在线更新来源

以下是动态网页，当前记录链接，不作为固定 PDF 保存：

- [OECD Global Minimum Tax Central Record](https://www.oecd.org/en/topics/sub-issues/global-minimum-tax/central-record-of-legislation-with-transitional-qualified-status.html)：核对各司法管辖区立法及 qualified status、适用期间等信息。
- [OECD GloBE Model Rules / Guidance 汇总页](https://www.oecd.org/en/topics/sub-issues/global-minimum-tax/global-anti-base-erosion-model-rules-pillar-two.html)：跟踪后续行政指引和官方材料更新。

## 完整性检查

上述 PDF 已从 OECD 官方域名下载（PwC 文件为仓库原有文件），并检查文件签名及 PDF 类型；Model Rules 文件识别为 70 页。其余 PDF 文件均返回 PDF 内容并可识别为 PDF 文档。系统未安装 PDF 页面解析器，因此这里没有逐页渲染检查。
