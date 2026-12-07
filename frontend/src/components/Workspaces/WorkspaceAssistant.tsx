import { useQuery, useQueryClient } from "@tanstack/react-query"
import { AxiosError } from "axios"
import { useState } from "react"

import {
  AnalysesService,
  GroupPortraitService,
  WorkspaceInputsService,
} from "@/client"
import { Button } from "@/components/ui/button"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { BusinessAnalyses } from "./BusinessAnalyses"
import { GroupPortrait } from "./GroupPortrait"
import { WorkspaceInputs } from "./WorkspaceInputs"
import { continueFlow, readFlowState } from "./workspaceFlowApi"
import {
  moduleForStep,
  type WorkspaceModule,
  workspaceModules,
} from "./workspaceNavigation"

const stepLabels: Record<string, string> = {
  input: "上传资料",
  group_portrait: "集团画像",
  law: "税法与协定",
  pillar_two: "Pillar Two 计算",
  case: "判例分析",
  risk: "风险诊断",
  scenario: "数值敏感性分析",
  proposal: "A/B/C 方案",
  done: "分析完成",
}

const progressSteps = [
  "group_portrait",
  "law",
  "pillar_two",
  "case",
  "risk",
  "scenario",
  "proposal",
] as const

const reviewReasons: Record<string, string> = {
  group_portrait:
    "公司、职能、居民地与财务输入会成为下游分析依据，需由你核对来源后确认。",
  law: "法条、适用条件和税率会影响后续判断；请核对原文、页码和适用年度。",
  case: "AI 选出的判例仅作比较参考；请核对事实可比性与原文。",
  risk: "风险结论依赖已确认的事实、法律、计算和判例，需由你审核。",
  proposal: "A/B/C 方案是建议草稿；请核对税负、风险、成本与实施条件。",
}

/** 显示唯一的下一步操作，审核和补值仍由用户完成。 */
export function WorkspaceAssistant({
  workspaceId,
  visibleModule,
  onStepChange,
}: {
  workspaceId: string
  visibleModule: WorkspaceModule
  onStepChange: (step: Parameters<typeof moduleForStep>[0]) => Promise<void>
}) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const [busy, setBusy] = useState(false)
  const state = useQuery({
    queryKey: ["workspace-flow", workspaceId],
    queryFn: () => readFlowState(workspaceId),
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
  const inputs = useQuery({
    queryKey: ["workspace-inputs", workspaceId, false],
    queryFn: async () =>
      (
        await WorkspaceInputsService.inputsReadInputs({
          path: { workspace_id: workspaceId },
          query: { include_archived: false },
        })
      ).data,
  })
  const portrait = useQuery({
    queryKey: ["group-portrait", workspaceId],
    queryFn: async () => {
      try {
        return (
          await GroupPortraitService.portraitReadGroupPortrait({
            path: { workspace_id: workspaceId },
          })
        ).data
      } catch (error) {
        if (error instanceof AxiosError && error.response?.status === 404)
          return null
        throw error
      }
    },
  })
  const value = state.data
  const entities = portrait.data?.content.entities ?? []
  const hasScenario = analyses.data?.some(
    (item) => item.kind === "scenario" && item.status === "confirmed",
  )
  const currentIndex =
    value?.step === "done"
      ? progressSteps.length
      : progressSteps.indexOf(value?.step as (typeof progressSteps)[number])
  const blocking = value?.status === "awaiting_input" ? value.missing : []
  const viewingCurrent = visibleModule === moduleForStep(value?.step)
  const analysisModule = [
    "law",
    "pillar_two",
    "case",
    "risk",
    "scenario",
    "proposal",
  ].includes(visibleModule)
    ? (visibleModule as Exclude<WorkspaceModule, "input" | "group_portrait">)
    : null
  const recognized = entities.length
    ? "已识别 " +
      entities.length +
      " 家公司：" +
      entities
        .slice(0, 3)
        .map((item) => item.name)
        .join("、") +
      (entities.length > 3 ? " 等" : "") +
      "。画像" +
      (portrait.data?.status === "confirmed"
        ? "已确认。"
        : portrait.data?.status === "stale"
          ? "原画像已过期，需重新提取核对。"
          : "待核对。")
    : "已保存 " +
      (inputs.data?.count ?? 0) +
      " 份原始资料；尚未提取公司与交易事实。"
  const reviewReason =
    value?.status === "awaiting_review"
      ? reviewReasons[value.step]
      : value?.step === "pillar_two" && value.status === "awaiting_input"
        ? "计算器不能把未知金额当作 0，需要先补全画像中的财务字段。"
        : "需要人工确认的草稿出现时，流程会在这里暂停。"
  const nextAction =
    value?.status === "awaiting_review"
      ? "核对下方草稿与来源后，点击“我已核对，确认并继续”。"
      : value?.step === "input"
        ? "在下方上传 PDF/TXT 或保存文字资料。"
        : value?.status === "completed"
          ? "当前链路完成；可展开结果或在对话中补充事实。"
          : "点击顶部按钮；助手会自动运行到下一处人工审核。敏感性分析可按需进行。"
  const canContinue =
    value &&
    (value.status === "idle" ||
      value.status === "failed" ||
      value.status === "running") &&
    value.step !== "input"

  /** 刷新同一个 Workspace 的流程、资料和分析结果。 */
  const refresh = async () => {
    await Promise.all([
      queryClient.invalidateQueries({
        queryKey: ["workspace-flow", workspaceId],
      }),
      queryClient.invalidateQueries({
        queryKey: ["group-portrait", workspaceId],
      }),
      queryClient.invalidateQueries({ queryKey: ["analyses", workspaceId] }),
      queryClient.invalidateQueries({
        queryKey: ["workspace-inputs", workspaceId],
      }),
    ])
  }

  const advance = async () => {
    setBusy(true)
    try {
      const next = await continueFlow(workspaceId)
      await refresh()
      await onStepChange(next.step)
      if (next.status === "failed") showErrorToast(next.message)
    } catch (error) {
      handleError.call(showErrorToast, error as Error)
    } finally {
      setBusy(false)
    }
  }

  /** 用户确认当前草稿，再让流程自动运行到下一处审核节点。 */
  const confirmAndContinue = async () => {
    if (value?.status !== "awaiting_review") return
    setBusy(true)
    try {
      if (value.step === "group_portrait") {
        await GroupPortraitService.portraitConfirmGroupPortrait({
          path: { workspace_id: workspaceId },
        })
      } else if (value.review_id) {
        await AnalysesService.confirmAnalysis({
          path: { workspace_id: workspaceId, analysis_id: value.review_id },
        })
      } else {
        throw new Error("当前草稿缺少审核 ID，请刷新页面")
      }
      await refresh()
      const next = await continueFlow(workspaceId)
      await refresh()
      await onStepChange(next.step)
      if (next.status === "failed") showErrorToast(next.message)
    } catch (error) {
      await refresh()
      handleError.call(showErrorToast, error as Error)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section
      className="consult-analysis space-y-6 rounded-lg border bg-card p-5 md:p-7"
      aria-label="Workspace 分析引导"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="consult-kicker">Analysis / Workflow</p>
          <h2 className="mt-2 text-xl font-semibold">Workspace 助手</h2>
          <p className="text-sm text-muted-foreground">
            当前步骤：{stepLabels[value?.step ?? "input"]}
          </p>
        </div>
        {value && !viewingCurrent ? (
          <Button
            type="button"
            variant="outline"
            onClick={() => onStepChange(value.step)}
          >
            返回当前步骤：{stepLabels[value.step]}
          </Button>
        ) : value?.status === "awaiting_review" ? (
          <Button type="button" disabled={busy} onClick={confirmAndContinue}>
            {busy ? "确认并分析中…" : "我已核对，确认并继续"}
          </Button>
        ) : canContinue ? (
          <Button type="button" disabled={busy} onClick={advance}>
            {busy
              ? "分析中…"
              : value.status === "failed"
                ? "重试这一步"
                : value.step === "group_portrait"
                  ? "开始分析"
                  : "继续分析"}
          </Button>
        ) : null}
      </div>
      <ol
        className="consult-steps grid grid-cols-2 gap-2 text-xs sm:grid-cols-4 xl:grid-cols-7"
        aria-label="整体分析流程"
      >
        {progressSteps.map((step, index) => (
          <li
            key={step}
            className={
              "rounded border px-2 py-2 " +
              (index === currentIndex
                ? "border-primary bg-primary/10 font-semibold"
                : index < currentIndex && (step !== "scenario" || hasScenario)
                  ? "bg-muted/60"
                  : "text-muted-foreground")
            }
            aria-current={index === currentIndex ? "step" : undefined}
          >
            <span aria-hidden="true">
              {step === "scenario" && !hasScenario
                ? "可选 · "
                : index < currentIndex
                  ? "✓ "
                  : `${index + 1}. `}
            </span>
            {stepLabels[step]}
          </li>
        ))}
      </ol>
      {state.isPending && <p>读取流程状态…</p>}
      {state.isError && (
        <p role="alert">暂时无法读取流程状态，请刷新页面重试。</p>
      )}
      {value && (
        <>
          {!viewingCurrent && (
            <p className="rounded border bg-background p-3 text-sm">
              正在查看“
              {
                workspaceModules.find((item) => item.key === visibleModule)
                  ?.label
              }
              ”模块；当前流程仍在“{stepLabels[value.step]}”。
            </p>
          )}
          {viewingCurrent && (
            <div className="consult-review-grid grid gap-x-6 gap-y-4 text-sm md:grid-cols-2">
              <div className="rounded border bg-background p-3">
                <h3 className="font-semibold">已识别什么</h3>
                <p className="mt-1">{recognized}</p>
              </div>
              <div className="rounded border bg-background p-3">
                <h3 className="font-semibold">还缺什么</h3>
                {value.step === "input" ? (
                  <p className="mt-1">需要至少一份集团资料。</p>
                ) : value.step === "scenario" &&
                  value.status === "awaiting_input" ? (
                  <p className="mt-1">
                    需要选择一家公司、调整后的数值，并说明假设理由。
                  </p>
                ) : blocking.length ? (
                  <>
                    <p className="mt-1">
                      当前阻断流程：{blocking.slice(0, 2).join("；")}
                    </p>
                    {blocking.length > 2 && (
                      <details className="mt-1">
                        <summary className="cursor-pointer">
                          查看全部 {blocking.length} 项必需输入
                        </summary>
                        <ul className="mt-1 list-disc pl-5">
                          {blocking.map((item, index) => (
                            <li key={item + index}>{item}</li>
                          ))}
                        </ul>
                      </details>
                    )}
                  </>
                ) : (
                  <p className="mt-1">
                    当前没有阻断流程的必需信息。其他待核验事项见对应结果卡。
                  </p>
                )}
              </div>
              <div className="rounded border bg-background p-3">
                <h3 className="font-semibold">当前准备执行什么</h3>
                <p className="mt-1">{value.message}</p>
              </div>
              <div className="rounded border bg-background p-3">
                <h3 className="font-semibold">为什么需要用户确认</h3>
                <p className="mt-1">{reviewReason}</p>
              </div>
            </div>
          )}
          {viewingCurrent && (
            <p className="rounded border-l-4 border-primary bg-background p-3 text-sm">
              <strong>下一步：</strong>
              {nextAction}
            </p>
          )}
          {visibleModule === "input" && (
            <WorkspaceInputs workspaceId={workspaceId} />
          )}
          {visibleModule === "group_portrait" && (
            <section className="space-y-3" aria-label="集团画像模块">
              <GroupPortrait workspaceId={workspaceId} assistantMode />
            </section>
          )}
          {visibleModule === "pillar_two" && portrait.data && (
            <GroupPortrait
              workspaceId={workspaceId}
              assistantMode
              calculatorOnly
            />
          )}
          {analysisModule && (
            <BusinessAnalyses
              workspaceId={workspaceId}
              focusKind={analysisModule}
              assistantMode
              onStepChange={onStepChange}
            />
          )}
        </>
      )}
    </section>
  )
}
