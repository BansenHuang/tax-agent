/** 把计算器使用的小数税率展示为百分比；未知值始终保持未知。 */
export function percent(value: string | number | null | undefined): string {
  if (value == null || value === "") return "未知"
  const number = Number(value)
  return Number.isFinite(number)
    ? `${(number * 100).toFixed(2).replace(/\.00$/, "")}%`
    : "未知"
}

/** 当前 Pillar Two 输入与结果统一使用百万欧元。 */
export function eurMillions(value: string | number | null | undefined): string {
  if (value == null || value === "") return "未知"
  return `${value} 百万欧元`
}

export const factFieldLabels: Record<string, string> = {
  name: "公司名称",
  country: "所在国家",
  region: "所在地区",
  tax_residence: "税收居民地",
  functions: "经营职能",
  source: "交易发起方",
  target: "交易接收方",
  percentage: "持股比例",
  amount: "金额",
  currency: "币种",
  interest_rate: "利率",
  jurisdiction: "税收管辖区",
  fiscal_year: "计算财年",
  consolidated_revenues: "集团合并收入",
  financial_accounting_net_income: "会计净利润",
  net_taxes_expense: "所得税费用",
  current_tax_expense: "当期所得税费用",
  other_income_adjustments: "其他所得调整",
  other_covered_tax_adjustments: "其他涵盖税额调整",
  eligible_payroll: "合格工资",
  eligible_tangible_assets: "合格有形资产",
  additional_current_topup_tax: "额外当期补足税",
  domestic_topup_tax: "本地补足税",
}

/** 展示事实值时保留未知状态，不把 null 转换成零。 */
export function readableValue(value: unknown): string {
  if (value == null || value === "") return "未知"
  if (Array.isArray(value)) return value.map(readableValue).join("、") || "未知"
  if (typeof value === "object") {
    const object = value as Record<string, unknown>
    if ("value" in object) return readableValue(object.value)
    return "结构化内容（查看技术明细）"
  }
  return String(value)
}

/** 把非阻断事项分为企业资料、专业材料与规则核验。 */
export function classifyNotes(items: string[]) {
  const groups = {
    facts: [] as string[],
    materials: [] as string[],
    rules: [] as string[],
  }
  for (const item of items) {
    if (
      /QDMTT|IIR|UTPR|Safe Harbour|安全港|递延税|协定|法条|税法|法律|税率|规则|优惠资格/i.test(
        item,
      )
    ) {
      groups.rules.push(item)
    } else if (
      /转让定价|可比性|估值报告|评估报告|专项报告|审计报告/i.test(item)
    ) {
      groups.materials.push(item)
    } else {
      groups.facts.push(item)
    }
  }
  return groups
}
