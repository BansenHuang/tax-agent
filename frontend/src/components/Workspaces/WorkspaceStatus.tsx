import { useQuery } from "@tanstack/react-query"
import { AxiosError } from "axios"

import { AnalysesService, GroupPortraitService } from "@/client"

const modules = [
  {
    key: "group",
    label: "集团画像",
    dependency: "输入资料",
    target: "portrait",
  },
  {
    key: "law",
    label: "税法与协定",
    dependency: "已确认集团画像",
    target: "analyses",
  },
  {
    key: "pillar_two",
    label: "Pillar Two 计算",
    dependency: "已确认画像及完整数值",
    target: "portrait",
  },
  {
    key: "case_risk",
    label: "判例与风险",
    dependency: "已确认法律、计算及判例",
    target: "analyses",
  },
  {
    key: "scenario",
    label: "敏感性分析（可选）",
    dependency: "已保存 Pillar Two 结果",
    target: "analyses",
  },
  {
    key: "proposal",
    label: "A/B/C 方案",
    dependency: "已确认风险与计算",
    target: "analyses",
  },
] as const

export function WorkspaceStatus({ workspaceId }: { workspaceId: string }) {
  const portrait = useQuery({
    queryKey: ["group-portrait", workspaceId],
    queryFn: async () =>
      (
        await GroupPortraitService.portraitReadGroupPortrait({
          path: { workspace_id: workspaceId },
        })
      ).data,
    retry: false,
  })
  const analyses = useQuery({
    queryKey: ["analyses", workspaceId],
    queryFn: async () =>
      (
        await AnalysesService.listAnalyses({
          path: { workspace_id: workspaceId },
        })
      ).data,
  })

  const statusFor = (key: string) => {
    if (key === "group") {
      if (
        portrait.isError &&
        !(
          portrait.error instanceof AxiosError &&
          portrait.error.response?.status === 404
        )
      )
        return "failed"
      return portrait.data?.status ?? "pending"
    }
    if (analyses.isError) return "failed"
    if (key === "case_risk") {
      const caseStatus =
        analyses.data?.find((item) => item.kind === "case")?.status ?? "pending"
      const riskStatus =
        analyses.data?.find((item) => item.kind === "risk")?.status ?? "pending"
      return `判例 ${caseStatus} / 风险 ${riskStatus}`
    }
    const result = analyses.data?.find((item) => item.kind === key)
    if (!result) return key === "scenario" ? "可选" : "pending"
    if (
      ["pillar_two", "scenario"].includes(key) &&
      result.status === "confirmed"
    ) {
      return "completed"
    }
    return result.status
  }

  return (
    <section className="space-y-3">
      <h2 className="text-xl font-semibold">业务流程</h2>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {modules.map((module, index) => {
          const status = statusFor(module.key)
          return (
            <a
              key={module.key}
              href={`#${module.target}`}
              className="rounded-lg border p-3 text-sm hover:bg-muted"
            >
              <div className="flex justify-between gap-2">
                <strong>
                  {index + 1}. {module.label}
                </strong>
                <span className="text-muted-foreground">{status}</span>
              </div>
              <p className="mt-1 text-muted-foreground">
                前置：{module.dependency}
              </p>
              <span className="mt-2 inline-block underline">查看与操作</span>
            </a>
          )
        })}
      </div>
    </section>
  )
}
