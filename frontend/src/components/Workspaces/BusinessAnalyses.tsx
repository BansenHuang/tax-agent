import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"

import {
  AnalysesService,
  type AnalysisPublic,
  type KnowledgeDocumentPublic,
} from "@/client"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import {
  classifyNotes,
  eurMillions,
  factFieldLabels,
  percent,
} from "./presentation"
import { continueFlow, type FlowState, readFlowState } from "./workspaceFlowApi"

type Ref = { source_id: string; page?: number | null; quote: string }
type Finding = {
  title: string
  description: string
  jurisdiction?: string | null
  article?: string | null
  rule_type?: string | null
  tax_base_description?: string | null
  rate?: string | null
  risk_level?: string | null
  conditions?: string[]
  sources?: Ref[]
}
type Option = {
  name: string
  actions: string[]
  tax_effect: string
  risk: string
  cost: string
  steps: string[]
  sources?: Ref[]
}
type Content = {
  summary?: string
  findings?: Finding[]
  relations?: {
    source: string
    target: string
    description: string
    sources?: Ref[]
  }[]
  options?: Option[]
  recommended_option?: string | null
  recommendation_reason?: string | null
  missing?: string[]
  [key: string]: unknown
}

const labels: Record<string, string> = {
  law: "税法与协定分析",
  case: "判例分析",
  pillar_two: "Pillar Two 计算",
  tax_calculation: "交易税额计算",
  risk: "税务风险诊断",
  scenario: "数值敏感性分析",
  proposal: "A/B/C 建议草稿",
}

const SHOW_TRANSACTION_EXPERIMENT = false

/** 显示资料出处，让人工核对结论与原文。 */
function Sources({
  refs,
  documents,
}: {
  refs?: Ref[]
  documents: KnowledgeDocumentPublic[]
}) {
  if (!refs?.length) return <span className="text-amber-700">未标注来源</span>
  return (
    <ul className="mt-1 space-y-1 text-xs text-muted-foreground">
      {refs.map((ref, index) => {
        const document = documents.find(
          (item) => ref.source_id === `knowledge:${item.id}`,
        )
        return (
          <li key={`${ref.source_id}-${index}`}>
            {document?.source_url ? (
              <a
                className="underline"
                href={document.source_url}
                target="_blank"
                rel="noreferrer"
              >
                {document.title}
              </a>
            ) : (
              (document?.title ?? ref.source_id)
            )}
            {ref.page ? ` · 第 ${ref.page} 页` : ""}：{ref.quote}
          </li>
        )
      })}
    </ul>
  )
}

/** 核心风险关系保持可见，逐条来源仍放在专业明细。 */
function RelationsDiagram({
  relations,
}: {
  relations: NonNullable<Content["relations"]>
}) {
  return (
    <div className="overflow-x-auto rounded border bg-background p-3">
      <p className="mb-2 font-medium">交易与风险关系</p>
      <svg
        role="img"
        aria-label="交易与风险关系图"
        width="720"
        height={relations.length * 76 + 12}
      >
        {relations.map((edge, index) => (
          <g
            key={`${edge.source}-${edge.target}-${index}`}
            transform={`translate(0 ${index * 76 + 8})`}
          >
            <rect
              x="4"
              y="5"
              width="190"
              height="42"
              rx="6"
              fill="none"
              stroke="currentColor"
            />
            <text
              x="99"
              y="31"
              textAnchor="middle"
              fill="currentColor"
              fontSize="13"
            >
              {edge.source.slice(0, 16)}
            </text>
            <line x1="195" y1="26" x2="475" y2="26" stroke="currentColor" />
            <text
              x="335"
              y="20"
              textAnchor="middle"
              fill="currentColor"
              fontSize="11"
            >
              {edge.description.slice(0, 32)}
            </text>
            <path
              d="M 475 26 L 466 21 M 475 26 L 466 31"
              stroke="currentColor"
            />
            <rect
              x="476"
              y="5"
              width="190"
              height="42"
              rx="6"
              fill="none"
              stroke="currentColor"
            />
            <text
              x="571"
              y="31"
              textAnchor="middle"
              fill="currentColor"
              fontSize="13"
            >
              {edge.target.slice(0, 16)}
            </text>
          </g>
        ))}
      </svg>
    </div>
  )
}

/** 根据已保存的计算数字绘图，不让语言模型改写金额或税率。 */
function ScenarioComparison({ content }: { content: Content }) {
  const rawBefore = content.before_topup_tax ?? content.before
  const rawAfter = content.after_topup_tax ?? content.after
  const before = rawBefore == null || rawBefore === "" ? NaN : Number(rawBefore)
  const after = rawAfter == null || rawAfter === "" ? NaN : Number(rawAfter)
  const comparable =
    Number.isFinite(before) &&
    Number.isFinite(after) &&
    before >= 0 &&
    after >= 0
  const max = Math.max(before, after, 1)
  const unit =
    content.unit === "EUR million"
      ? "百万欧元"
      : String(content.unit ?? content.currency ?? "")
  return (
    <div className="space-y-2 rounded border p-3">
      <p className="font-medium">
        数值敏感性对比 · {String(content.jurisdiction ?? "相关地区")}
      </p>
      <p>
        调整：{String(content.entity_name ?? "实体")}的{" "}
        {factFieldLabels[String(content.field)] ?? String(content.field)} →{" "}
        {eurMillions(content.value as string | number | null | undefined)}
      </p>
      {comparable ? (
        <div
          role="img"
          aria-label={`调整前补足税 ${before}，调整后补足税 ${after}，单位 ${unit}`}
          className="space-y-2"
        >
          {(
            [
              ["调整前", before],
              ["调整后", after],
            ] as const
          ).map(([label, value]) => (
            <div
              key={label}
              className="grid grid-cols-[4rem_1fr_auto] items-center gap-2"
            >
              <span>{label}</span>
              <div className="h-5 rounded bg-muted">
                <div
                  className="h-5 rounded bg-teal-600"
                  style={{ width: `${(value / max) * 100}%` }}
                />
              </div>
              <span>
                {value} {unit}
              </span>
            </div>
          ))}
        </div>
      ) : (
        <p>当前结果无法形成数值图表。</p>
      )}
      <p>
        差额：{String(content.difference ?? "未知")} {unit}
      </p>
      <p className="text-xs text-muted-foreground">
        这里只重算已支持的 Pillar Two
        数值公式；法律适用、风险和实施成本未随之重算。
      </p>
      {typeof content.reason === "string" && (
        <p className="text-muted-foreground">假设：{content.reason}</p>
      )}
    </div>
  )
}

/** 展示一条已保存分析的结构化内容。 */
function AnalysisResult({
  result,
  documents,
  onConfirm,
  onReview,
  busy,
  assistantMode,
}: {
  result: AnalysisPublic
  documents: KnowledgeDocumentPublic[]
  onConfirm: (id: string) => Promise<void>
  onReview: (
    id: string,
    summary: string,
    missing: string[],
    notes: string,
  ) => Promise<void>
  busy: boolean
  assistantMode?: boolean
}) {
  const content = result.content as Content
  const [editing, setEditing] = useState(false)
  const [summary, setSummary] = useState(content.summary ?? "")
  const [missing, setMissing] = useState((content.missing ?? []).join("\n"))
  const [notes, setNotes] = useState("")
  const calculation =
    result.kind === "pillar_two"
      ? (content.result as
          | {
              jurisdictions?: {
                name: string
                effective_tax_rate?: string | null
                topup_tax?: string | null
                status: string
              }[]
              unit?: string
              in_scope?: boolean | null
              limitation?: string
            }
          | undefined)
      : undefined
  const missingGroups = classifyNotes(content.missing ?? [])
  return (
    <div className="space-y-3 rounded-lg border p-4 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <strong>{labels[result.kind] ?? result.kind}</strong>
          <span className="ml-2 text-muted-foreground">
            {result.status === "stale"
              ? "已过期"
              : result.status === "confirmed"
                ? "已确认"
                : "待确认"}{" "}
            · {new Date(result.created_at).toLocaleString("zh-CN")}
          </span>
        </div>
        {result.status === "draft" && (
          <div className="flex gap-2">
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={busy}
              onClick={() => setEditing(!editing)}
            >
              编辑草稿
            </Button>
            {!assistantMode && (
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={busy}
                onClick={() => onConfirm(result.id)}
              >
                确认结果
              </Button>
            )}
          </div>
        )}
      </div>
      {editing && result.status === "draft" && (
        <div className="space-y-2 rounded border p-3">
          <label className="block">
            摘要
            <textarea
              className="min-h-20 w-full rounded border bg-background p-2"
              value={summary}
              onChange={(event) => setSummary(event.target.value)}
            />
          </label>
          <label className="block">
            仍缺少的信息（每行一项）
            <textarea
              className="min-h-16 w-full rounded border bg-background p-2"
              value={missing}
              onChange={(event) => setMissing(event.target.value)}
            />
          </label>
          <label className="block">
            修订说明
            <textarea
              className="min-h-16 w-full rounded border bg-background p-2"
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
            />
          </label>
          <p className="text-xs text-muted-foreground">
            来源、页码、引文、法条税率与计算规则只读；发现错误请重新生成并核验。
          </p>
          <Button
            type="button"
            size="sm"
            disabled={busy || !summary.trim() || !notes.trim()}
            onClick={async () => {
              await onReview(
                result.id,
                summary,
                missing
                  .split("\n")
                  .map((item) => item.trim())
                  .filter(Boolean),
                notes,
              )
              setEditing(false)
            }}
          >
            保存草稿
          </Button>
        </div>
      )}
      <div className="consult-executive-summary space-y-2 p-5">
        <p className="consult-kicker">Executive summary</p>
        <h3 className="font-semibold">核心结论</h3>
        <p>
          {content.summary ??
            (calculation
              ? "已完成 2026 年简化 Pillar Two 测算。"
              : "结果已保存。")}
        </p>
        {calculation && (
          <p>
            集团规模范围：
            {calculation.in_scope === true
              ? "达到门槛"
              : calculation.in_scope === false
                ? "未达到门槛"
                : "资料不足，待确认"}
            。 这是一项模拟测算，不等于实际申报义务判断。
          </p>
        )}
        {content.recommended_option && (
          <p className="font-medium">
            优先考虑：{content.recommended_option}。
            {content.recommendation_reason ?? ""}
          </p>
        )}
      </div>
      <div className="space-y-2">
        <h3 className="font-semibold">关键依据与结果</h3>
        {calculation?.jurisdictions?.length ? (
          <div className="grid gap-2 sm:grid-cols-2">
            {calculation.jurisdictions.map((item) => (
              <div key={item.name} className="rounded border bg-background p-3">
                <strong>{item.name}</strong>
                <p>有效税率（ETR）：{percent(item.effective_tax_rate)}</p>
                <p>简化补足税：{eurMillions(item.topup_tax)}</p>
                {item.status !== "calculated" && (
                  <p className="text-amber-700">
                    计算状态：
                    {item.status === "missing_input"
                      ? "输入不足"
                      : item.status === "out_of_scope"
                        ? "不在本次测算范围"
                        : "需专业核验"}
                  </p>
                )}
              </div>
            ))}
          </div>
        ) : null}
        {content.findings?.length ? (
          <div className="consult-evidence-list divide-y border-y">
            {content.findings.map((finding, index) => {
              const firstSource = finding.sources?.[0]
              const document = documents.find(
                (item) => firstSource?.source_id === `knowledge:${item.id}`,
              )
              return (
                <div
                  key={`${finding.title}-${index}`}
                  className="grid gap-4 py-5 lg:grid-cols-[1.25fr_1fr]"
                >
                  <div className="min-w-0">
                  <p className="consult-kicker mb-2">Finding {String(index + 1).padStart(2, "0")}</p>
                  <strong>{finding.title}</strong>
                  {result.kind === "risk" && finding.risk_level && (
                    <span className="ml-2 rounded bg-amber-100 px-2 py-0.5 text-xs text-amber-900">
                      风险：
                      {finding.risk_level === "high"
                        ? "高"
                        : finding.risk_level === "medium"
                          ? "中"
                          : finding.risk_level === "low"
                            ? "低"
                            : "待核验"}
                    </span>
                  )}
                  <p className="mt-1">{finding.description}</p>
                  {finding.rate != null && (
                    <p>
                      法条税率：{percent(finding.rate)}（适用条件见专业明细）
                    </p>
                  )}
                  </div>
                  <aside className="consult-evidence-panel min-w-0 space-y-2 p-4 text-sm">
                    <p className="consult-kicker">Evidence / 证据来源</p>
                    <p className="font-medium">
                      {document?.title ??
                        (firstSource ? "当前集团资料或已确认事实" : "来源待核验")}
                      {firstSource?.page ? ` · 第 ${firstSource.page} 页` : ""}
                    </p>
                    {firstSource?.quote && <blockquote className="border-l-2 border-primary pl-3 text-xs leading-6 text-muted-foreground break-words">{firstSource.quote}</blockquote>}
                    {document?.source_url && <a href={document.source_url} target="_blank" rel="noreferrer" className="consult-text-link">查看来源 ↗</a>}
                  </aside>
                </div>
              )
            })}
          </div>
        ) : null}
        {result.kind === "risk" && Boolean(content.relations?.length) && (
          <RelationsDiagram relations={content.relations ?? []} />
        )}
        {result.kind === "scenario" && <ScenarioComparison content={content} />}
        {content.options?.length ? (
          <div className="overflow-x-auto rounded border bg-background p-3">
            <p className="mb-2 text-xs text-muted-foreground">
              方案是待核验建议；未知税负或成本不代表零。
            </p>
            <table className="w-full min-w-[640px] text-left text-sm">
              <thead>
                <tr className="border-b">
                  <th className="p-2">方案</th>
                  <th className="p-2">主要行动</th>
                  <th className="p-2">税务影响</th>
                  <th className="p-2">风险</th>
                  <th className="p-2">成本</th>
                </tr>
              </thead>
              <tbody>
                {content.options.map((option) => (
                  <tr key={option.name} className={`border-b align-top ${content.recommended_option === option.name ? "consult-option-recommended" : ""}`}>
                    <th className="p-2">{option.name}</th>
                    <td className="p-2">
                      {option.actions.join("；") || "待核验"}
                    </td>
                    <td className="p-2">{option.tax_effect || "未知"}</td>
                    <td className="p-2">{option.risk || "未知"}</td>
                    <td className="p-2">{option.cost || "未知"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
        {!calculation &&
          !content.findings?.length &&
          !content.options?.length &&
          result.kind !== "scenario" && (
            <p className="text-muted-foreground">
              没有可展示的结构化要点，请查看专业明细核验。
            </p>
          )}
      </div>
      <div className="rounded border bg-background p-3">
        <h3 className="font-semibold">待核验事项</h3>
        {content.missing?.length ? (
          <p className="mt-1 text-sm">
            企业事实 {missingGroups.facts.length} 项 · 专业材料{" "}
            {missingGroups.materials.length} 项 · 法律规则{" "}
            {missingGroups.rules.length} 项。
            具体内容见专业明细；这些事项不一定阻断当前流程。
          </p>
        ) : (
          <p className="mt-1 text-sm text-muted-foreground">
            当前结果没有列出待核验事项。
          </p>
        )}
      </div>
      <p className="rounded border-l-4 border-primary bg-background p-3">
        <strong>下一步操作：</strong>
        {result.status === "draft"
          ? "核对核心结论及出处，必要时编辑摘要；确认后通过页面顶部按钮继续。"
          : result.status === "stale"
            ? "依赖的事实或上游结果已变化，请重新分析。"
            : "结果已保存；如需追问或纠正事实，可使用 Workspace 对话。"}
      </p>
      {content.findings?.length ||
      content.relations?.length ||
      content.options?.length ||
      calculation ? (
        <details className="rounded border p-3">
          <summary className="cursor-pointer font-medium">
            专业明细：条件、过程与原文来源
          </summary>
          <div className="mt-3 space-y-3">
            {content.findings?.map((finding, index) => (
              <div
                key={`${finding.title}-${index}`}
                className="rounded border p-3"
              >
                <p className="font-medium">
                  {finding.title}
                  {finding.risk_level ? ` · 风险 ${finding.risk_level}` : ""}
                </p>
                <p>{finding.description}</p>
                {(finding.jurisdiction || finding.article || finding.rate) && (
                  <p className="text-muted-foreground">
                    {finding.jurisdiction} {finding.article}{" "}
                    {finding.rate != null
                      ? `· 税率 ${percent(finding.rate)}`
                      : ""}{" "}
                    {finding.rule_type
                      ? `· ${finding.rule_type === "domestic" ? "国内法" : finding.rule_type === "treaty" ? "税收协定" : "其他规则"}`
                      : ""}
                  </p>
                )}
                {finding.tax_base_description && (
                  <p>税基：{finding.tax_base_description}</p>
                )}
                {finding.conditions?.length ? (
                  <p>条件：{finding.conditions.join("；")}</p>
                ) : null}
                <Sources refs={finding.sources} documents={documents} />
              </div>
            ))}
            {content.relations?.length ? (
              <ul className="space-y-2 rounded border p-3">
                {content.relations.map((edge, index) => (
                  <li key={`${edge.source}-${edge.target}-${index}`}>
                    {edge.source} → {edge.target}：{edge.description}
                    <Sources refs={edge.sources} documents={documents} />
                  </li>
                ))}
              </ul>
            ) : null}
            {content.options?.length ? (
              <div className="grid gap-3 lg:grid-cols-3">
                {content.options.map((option) => (
                  <div key={option.name} className="rounded border p-3">
                    <strong>{option.name}</strong>
                    <p>步骤：{option.steps.join(" → ")}</p>
                    <Sources refs={option.sources} documents={documents} />
                  </div>
                ))}
              </div>
            ) : null}
            {calculation && (
              <div>
                <p>
                  适用范围：
                  {calculation.in_scope === true
                    ? "是"
                    : calculation.in_scope === false
                      ? "否"
                      : "待确认"}
                </p>
                {calculation.jurisdictions?.map((item) => (
                  <p key={item.name}>
                    {item.name}：{item.status}；有效税率{" "}
                    {percent(item.effective_tax_rate)}；补足税{" "}
                    {eurMillions(item.topup_tax)}
                  </p>
                ))}
                <p className="text-muted-foreground">
                  {calculation.limitation}
                </p>
              </div>
            )}
          </div>
        </details>
      ) : null}
      {result.kind === "tax_calculation" && (
        <p>
          交易：{String(content.transaction_name)}；税基{" "}
          {String(content.taxable_base)} × 税率 {String(content.rate)} ={" "}
          {String(content.tax_amount)} {String(content.currency)}
        </p>
      )}
      {typeof content.limitation === "string" && (
        <p className="text-muted-foreground">{content.limitation}</p>
      )}
      {content.missing?.length ? (
        <details className="text-amber-700">
          <summary className="cursor-pointer">
            查看全部待核验事项（{content.missing.length}）
          </summary>
          {(
            [
              ["企业事实待补充", missingGroups.facts],
              ["专业材料待补充", missingGroups.materials],
              ["法律规则待核验", missingGroups.rules],
            ] as const
          ).map(([title, items]) =>
            items.length ? (
              <div key={title} className="mt-2">
                <strong>{title}</strong>
                <ul className="list-disc pl-5">
                  {items.map((item, index) => (
                    <li key={`${item}-${index}`}>{item}</li>
                  ))}
                </ul>
              </div>
            ) : null,
          )}
        </details>
      ) : null}
    </div>
  )
}

/** 为一个 Workspace 串接法律、判例、计算、风险、调整与方案模块。 */
export function BusinessAnalyses({
  workspaceId,
  focusKind,
  assistantMode = false,
  summaryOnly = false,
  onStepChange,
}: {
  workspaceId: string
  focusKind?: "law" | "pillar_two" | "case" | "risk" | "scenario" | "proposal"
  assistantMode?: boolean
  summaryOnly?: boolean
  onStepChange?: (step: FlowState["step"]) => Promise<void>
}) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [search, setSearch] = useState("")
  const [selected, setSelected] = useState<string[]>([])
  const [subject, setSubject] = useState("")
  const [busy, setBusy] = useState<string | null>(null)
  const [calculationId, setCalculationId] = useState("")
  const [field, setField] = useState("current_tax_expense")
  const [newValue, setNewValue] = useState("")
  const [entityName, setEntityName] = useState("")
  const [reason, setReason] = useState("")

  const documentsQuery = useQuery({
    queryKey: ["knowledge-documents"],
    queryFn: async () => (await AnalysesService.listKnowledgeDocuments()).data,
  })
  const resultsQuery = useQuery({
    queryKey: ["analyses", workspaceId],
    queryFn: async () =>
      (
        await AnalysesService.listAnalyses({
          path: { workspace_id: workspaceId },
        })
      ).data,
  })
  const flowQuery = useQuery({
    queryKey: ["workspace-flow", workspaceId],
    queryFn: () => readFlowState(workspaceId),
  })
  const documents = documentsQuery.data ?? []
  const results = resultsQuery.data ?? []
  const visibleDocs = documents.filter(
    (item) =>
      !search ||
      `${item.title} ${item.jurisdiction}`
        .toLowerCase()
        .includes(search.toLowerCase()),
  )
  const visibleLaws = visibleDocs.filter((item) => item.kind === "law")
  const visibleCases = visibleDocs.filter((item) => item.kind === "case")
  const selectedLawCount = selected.filter((id) =>
    documents.some((item) => item.id === id && item.kind === "law"),
  ).length
  const selectedCaseCount = selected.filter((id) =>
    documents.some((item) => item.id === id && item.kind === "case"),
  ).length
  const calculations = results.filter(
    (item) =>
      ["tax_calculation", "pillar_two"].includes(item.kind) &&
      item.status === "confirmed",
  )
  const pillarCalculations = calculations.filter(
    (item) => item.kind === "pillar_two",
  )
  const selectedCalculationId = pillarCalculations.some(
    (item) => item.id === calculationId,
  )
    ? calculationId
    : (pillarCalculations[0]?.id ?? "")
  const selectedCalculation = pillarCalculations.find(
    (item) => item.id === selectedCalculationId,
  )
  const inputEntities =
    (
      selectedCalculation?.content as
        | {
            input?: {
              entities?: {
                name: string
                current_tax_expense?: string | null
                eligible_payroll?: string | null
                eligible_tangible_assets?: string | null
              }[]
            }
          }
        | undefined
    )?.input?.entities ?? []
  const baselineEntity = inputEntities.find((item) => item.name === entityName)
  const baselineValue =
    baselineEntity?.[
      field as
        | "current_tax_expense"
        | "eligible_payroll"
        | "eligible_tangible_assets"
    ]
  const transactionCalculations = results.filter(
    (item) => item.kind === "tax_calculation" && item.status === "confirmed",
  )
  const visibleResults = results.filter(
    (item) => item.kind !== "tax_calculation",
  )
  const latestResults = visibleResults.filter(
    (item, index) =>
      visibleResults.findIndex((candidate) => candidate.kind === item.kind) ===
      index,
  )
  const focusedResults = focusKind
    ? latestResults.filter((item) => item.kind === focusKind)
    : latestResults
  const historicalResults = visibleResults
    .filter((item) => !latestResults.includes(item))
    .filter((item) => !focusKind || item.kind === focusKind)

  /** 统一刷新已经持久化的业务分析列表。 */
  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ["analyses", workspaceId] })
    await queryClient.invalidateQueries({
      queryKey: ["workspace-flow", workspaceId],
    })
  }

  /** 生成法律、判例、风险或方案草稿。 */
  const generate = async (kind: "law" | "case" | "risk" | "proposal") => {
    const ids =
      kind === "proposal"
        ? []
        : selected.filter((id) =>
            documents.find((item) => item.id === id && item.kind === kind),
          )
    setBusy(kind)
    try {
      await AnalysesService.generateAnalysis({
        path: { workspace_id: workspaceId, kind },
        body: {
          knowledge_document_ids: ids,
          workspace_input_ids: [],
          subject: kind === "proposal" ? "" : subject,
        },
        timeout: 300_000,
      })
      await refresh()
      showSuccessToast(`${labels[kind]}草稿已保存`)
    } catch (error) {
      handleError.call(showErrorToast, error as Error)
    } finally {
      setBusy(null)
    }
  }

  /** 人工确认结果后供后续模块读取。 */
  const confirm = async (id: string) => {
    setBusy(id)
    try {
      await AnalysesService.confirmAnalysis({
        path: { workspace_id: workspaceId, analysis_id: id },
      })
      const next = await continueFlow(workspaceId)
      await refresh()
      await onStepChange?.(next.step)
      showSuccessToast("分析结果已确认")
    } catch (error) {
      handleError.call(showErrorToast, error as Error)
    } finally {
      setBusy(null)
    }
  }

  const review = async (
    id: string,
    summary: string,
    missing: string[],
    notes: string,
  ) => {
    setBusy(id)
    try {
      await AnalysesService.reviewAnalysis({
        path: { workspace_id: workspaceId, analysis_id: id },
        body: { summary, missing, review_notes: notes },
      })
      await refresh()
      showSuccessToast("草稿已保存，仍需人工确认")
    } catch (error) {
      handleError.call(showErrorToast, error as Error)
    } finally {
      setBusy(null)
    }
  }

  /** 对现有计算结果作一次数值敏感性分析。 */
  const adjust = async () => {
    if (
      !selectedCalculationId ||
      !entityName ||
      newValue === "" ||
      !reason.trim()
    ) {
      showErrorToast("请选择计算结果与实体，并填写调整数值和理由")
      return
    }
    setBusy("scenario")
    try {
      await AnalysesService.createScenario({
        path: { workspace_id: workspaceId },
        body: {
          calculation_id: selectedCalculationId,
          field: field as
            | "current_tax_expense"
            | "eligible_payroll"
            | "eligible_tangible_assets",
          value: newValue,
          entity_name: entityName || null,
          reason: reason.trim(),
        },
      })
      const next = await continueFlow(workspaceId)
      await refresh()
      await onStepChange?.(next.step)
      showSuccessToast("调整对比已保存")
    } catch (error) {
      handleError.call(showErrorToast, error as Error)
    } finally {
      setBusy(null)
    }
  }

  return (
    <section className="consult-findings space-y-6 rounded-lg border bg-card p-5">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold">
          {focusKind ? labels[focusKind] : "税法、判例与风险方案"}
        </h2>
        {!summaryOnly && (
          <Button variant="outline" type="button" onClick={refresh}>
            刷新结果
          </Button>
        )}
      </div>
      {!summaryOnly &&
        (!focusKind || ["law", "case", "risk"].includes(focusKind)) && (
          <details className="rounded border p-3">
            <summary className="cursor-pointer font-medium">
              手动生成或限定资料范围（共享资料库 {documents.length} 份）
            </summary>
            <div className="mt-3 space-y-3">
              <Input
                aria-label="搜索法规或判例"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="搜索标题或法域"
              />
              <details className="rounded border p-3 text-sm">
                <summary className="cursor-pointer font-medium">
                  法规范围（默认 AI 自动检索；已手选 {selectedLawCount} 份）
                </summary>
                <div className="mt-3 max-h-40 space-y-1 overflow-y-auto">
                  {visibleLaws.map((item) => (
                    <label key={item.id} className="flex items-start gap-2">
                      <input
                        type="checkbox"
                        checked={selected.includes(item.id)}
                        onChange={(event) =>
                          setSelected((current) =>
                            event.target.checked
                              ? [...current, item.id]
                              : current.filter((id) => id !== item.id),
                          )
                        }
                      />
                      <span>
                        {item.jurisdiction} · {item.title}
                        {item.page_count === 0 ? "（正文不可提取）" : ""}
                      </span>
                    </label>
                  ))}
                </div>
              </details>
              <details className="rounded border p-3 text-sm">
                <summary className="cursor-pointer font-medium">
                  判例范围（默认 AI 自动检索；已手选 {selectedCaseCount} 份）
                </summary>
                <div className="mt-3 space-y-3">
                  <div className="flex flex-wrap gap-2">
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        setSelected((current) => [
                          ...new Set([
                            ...current,
                            ...visibleCases.map((item) => item.id),
                          ]),
                        ])
                      }
                      disabled={!visibleCases.length}
                    >
                      全选当前筛选的判例
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        setSelected((current) =>
                          current.filter(
                            (id) =>
                              !documents.some(
                                (item) =>
                                  item.id === id && item.kind === "case",
                              ),
                          ),
                        )
                      }
                      disabled={!selectedCaseCount}
                    >
                      清空判例选择
                    </Button>
                  </div>
                  <div className="max-h-40 space-y-1 overflow-y-auto">
                    {visibleCases.map((item) => (
                      <label key={item.id} className="flex items-start gap-2">
                        <input
                          type="checkbox"
                          checked={selected.includes(item.id)}
                          onChange={(event) =>
                            setSelected((current) =>
                              event.target.checked
                                ? [...current, item.id]
                                : current.filter((id) => id !== item.id),
                            )
                          }
                        />
                        <span>
                          {item.jurisdiction} · {item.title}
                          {item.page_count === 0 ? "（正文不可提取）" : ""}
                        </span>
                      </label>
                    ))}
                  </div>
                </div>
              </details>
              <label htmlFor="analysis-subject" className="block text-sm">
                分析主题或交易背景（可选）
                <Input
                  id="analysis-subject"
                  value={subject}
                  onChange={(event) => setSubject(event.target.value)}
                  placeholder="留空则按已确认集团事实分析；也可指定某笔交易"
                />
              </label>
              <div className="flex flex-wrap gap-2">
                {(["law", "case", "risk"] as const)
                  .filter((kind) => !focusKind || kind === focusKind)
                  .map((kind) => (
                    <Button
                      key={kind}
                      type="button"
                      disabled={busy !== null}
                      onClick={() => generate(kind)}
                    >
                      {busy === kind
                        ? "分析中…"
                        : kind === "law" && !selectedLawCount
                          ? "AI 检索并生成税法与协定分析"
                          : kind === "case" && !selectedCaseCount
                            ? "AI 检索并生成判例分析"
                            : `生成${labels[kind]}`}
                    </Button>
                  ))}
              </div>
              <p className="text-xs text-muted-foreground">
                顺序：确认法律依据 → 运行 Pillar Two → AI 检索并确认判例 →
                生成风险诊断。
                风险诊断只使用已确认的判例结论，不会暗中确认模型挑选的案例。
              </p>
            </div>
          </details>
        )}
      {!summaryOnly && focusKind === "proposal" && (
        <div className="space-y-3 rounded border bg-background p-3 text-sm">
          <p>
            助手会读取这个 Workspace
            中已确认的集团画像、法律、计算、判例、风险和数值调整结果，生成 A/B/C
            建议草稿；无需在此填写资料或分析主题。
          </p>
          <p className="text-muted-foreground">
            草稿中的税务影响、风险和成本需要人工核对，不代表三个方案已经分别完成重算。
          </p>
          <Button
            type="button"
            disabled={busy !== null}
            onClick={() => generate("proposal")}
          >
            {busy === "proposal"
              ? "生成中…"
              : focusedResults.length
                ? "重新生成 A/B/C 建议草稿"
                : "生成 A/B/C 建议草稿"}
          </Button>
        </div>
      )}
      {!summaryOnly && (!focusKind || focusKind === "scenario") && (
        <details
          className="rounded border p-3"
          open={focusKind === "scenario" || flowQuery.data?.step === "scenario"}
        >
          <summary className="cursor-pointer font-medium">
            数值调整与敏感性分析
          </summary>
          <div className="mt-3 space-y-3">
            <p className="text-sm">
              此步骤可选。假设某家公司的一个财务数值发生变化，可比较补足税的前后差额；不填写也能继续生成
              A/B/C 建议草稿。
            </p>
            <p className="text-xs text-muted-foreground">
              当前以最新已确认的 Pillar Two
              测算为基准；本功能不修改法条税率，也不重算风险和实施成本。
            </p>
            <details className="rounded border p-3 text-sm">
              <summary className="cursor-pointer">
                高级设置：更换基准计算结果
              </summary>
              <select
                className="mt-2 w-full rounded border bg-background p-2"
                value={selectedCalculationId}
                onChange={(event) => {
                  setCalculationId(event.target.value)
                  setField("current_tax_expense")
                  setEntityName("")
                }}
              >
                <option value="">选择已保存的计算结果</option>
                {pillarCalculations.map((item) => (
                  <option key={item.id} value={item.id}>
                    {labels[item.kind]} ·{" "}
                    {new Date(item.created_at).toLocaleString("zh-CN")}
                  </option>
                ))}
              </select>
            </details>
            <select
              className="w-full rounded border bg-background p-2"
              value={field}
              onChange={(event) => setField(event.target.value)}
              aria-label="调整字段"
              disabled={!selectedCalculationId}
            >
              <option value="current_tax_expense">当期所得税费用</option>
              <option value="eligible_payroll">合格工资</option>
              <option value="eligible_tangible_assets">合格有形资产</option>
            </select>
            <select
              className="w-full rounded border bg-background p-2"
              value={entityName}
              onChange={(event) => setEntityName(event.target.value)}
              aria-label="选择实体"
              disabled={!selectedCalculationId}
            >
              <option value="">选择要调整的公司</option>
              {inputEntities.map((item) => (
                <option key={item.name} value={item.name}>
                  {item.name}
                </option>
              ))}
            </select>
            {baselineValue != null && (
              <p className="text-xs text-muted-foreground">
                当前数值：{baselineValue}{" "}
                百万欧元。下面填写调整后的完整数值，不是增量。
              </p>
            )}
            <label htmlFor="scenario-new-value" className="block text-sm">
              调整后的完整数值（百万欧元）
              <Input
                id="scenario-new-value"
                aria-label="调整后的数值"
                type="number"
                min="0"
                step="any"
                value={newValue}
                onChange={(event) => setNewValue(event.target.value)}
                placeholder="例如 10；未知时不要填 0"
              />
            </label>
            <label htmlFor="scenario-reason" className="block text-sm">
              调整理由或假设
              <Input
                id="scenario-reason"
                aria-label="调整理由"
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                placeholder="例如：根据新取得的财务报表修订"
              />
            </label>
            <details className="text-xs text-muted-foreground">
              <summary className="cursor-pointer">
                这些财务术语是什么意思？
              </summary>
              <p>
                当期所得税费用用于计算该地区税额；合格工资和合格有形资产用于计算规则允许的实体活动扣除。金额应来自资料或明确假设，未知值不等于零。
              </p>
            </details>
            <Button
              type="button"
              disabled={busy !== null || !selectedCalculationId || !entityName}
              onClick={adjust}
            >
              比较调整前后
            </Button>
          </div>
        </details>
      )}
      {resultsQuery.isPending && <p>加载已保存结果…</p>}
      {resultsQuery.isError && <p role="alert">分析结果读取失败</p>}
      {SHOW_TRANSACTION_EXPERIMENT && transactionCalculations.length > 1 && (
        <div className="overflow-x-auto rounded border p-3 text-sm">
          <h3 className="font-medium">交易条件测算对比</h3>
          <p className="text-muted-foreground">
            仅在交易、税基与币种相同时直接比较；不同条件为各自独立的条件测算。
          </p>
          <table className="mt-2 w-full text-left">
            <thead>
              <tr>
                <th>交易</th>
                <th>法域</th>
                <th>税基</th>
                <th>税率</th>
                <th>税额</th>
              </tr>
            </thead>
            <tbody>
              {transactionCalculations.map((item) => {
                const data = item.content as Content
                const rule = data.rule as Finding | undefined
                return (
                  <tr key={item.id} className="border-t">
                    <td>{String(data.transaction_name)}</td>
                    <td>{rule?.jurisdiction ?? "待核验"}</td>
                    <td>
                      {String(data.taxable_base)} {String(data.currency)}
                    </td>
                    <td>{String(data.rate)}</td>
                    <td>
                      {String(data.tax_amount)} {String(data.currency)}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      {focusedResults.map((item) => (
        <AnalysisResult
          key={item.id}
          result={item}
          documents={documents}
          onConfirm={confirm}
          onReview={review}
          busy={busy !== null}
          assistantMode={assistantMode}
        />
      ))}
      {historicalResults.length > 0 && (
        <details className="rounded border p-3">
          <summary className="cursor-pointer">
            查看历史分析结果（{historicalResults.length}）
          </summary>
          <div className="mt-3 space-y-3">
            {historicalResults.map((item) => (
              <AnalysisResult
                key={item.id}
                result={item}
                documents={documents}
                onConfirm={confirm}
                onReview={review}
                busy={busy !== null}
                assistantMode={assistantMode}
              />
            ))}
          </div>
        </details>
      )}
    </section>
  )
}
