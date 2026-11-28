import type { FlowState } from "./workspaceFlowApi"

export const workspaceModules = [
  { key: "input", label: "原始资料" },
  { key: "group_portrait", label: "集团画像" },
  { key: "law", label: "税法与协定" },
  { key: "pillar_two", label: "Pillar Two 计算" },
  { key: "case", label: "判例分析" },
  { key: "risk", label: "风险诊断" },
  { key: "scenario", label: "数值敏感性分析（可选）" },
  { key: "proposal", label: "A/B/C 方案" },
] as const

export type WorkspaceModule = (typeof workspaceModules)[number]["key"]

/** 完成后的流程仍落在方案页；切换页面本身不修改流程状态。 */
export function moduleForStep(step?: FlowState["step"]): WorkspaceModule {
  if (step === "done") return "proposal"
  return workspaceModules.find((item) => item.key === step)?.key ?? "input"
}

export function isWorkspaceModule(value: unknown): value is WorkspaceModule {
  return workspaceModules.some((item) => item.key === value)
}
