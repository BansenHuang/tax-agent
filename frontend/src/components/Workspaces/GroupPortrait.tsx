import { useQuery, useQueryClient } from "@tanstack/react-query"
import { AxiosError } from "axios"
import { useId, useState } from "react"

import {
  GroupPortraitService,
  type PillarTwoCalculationResult,
  PillarTwoService,
} from "@/client"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { classifyNotes, eurMillions } from "./presentation"
import { continueFlow } from "./workspaceFlowApi"

type SourceRef = {
  input_id: string | null
  source_type?: string | null
  source_id?: string | null
  page: number | null
  quote: string
}
type Entity = {
  key: string
  name: string
  country: string | null
  region: string | null
  tax_residence: string | null
  functions: string[]
  sources: SourceRef[]
}
type Relation = {
  source: string
  target: string
  description: string | null
  percentage: number | null
  amount: string | null
  currency: string | null
  sources: SourceRef[]
}
type CalculatorDraft = {
  fiscal_year: number | null
  consolidated_revenues: { year: number; amount: string }[]
  entities: {
    name: string
    jurisdiction: string
    financial_accounting_net_income: string | null
    net_taxes_expense: string | null
    current_tax_expense: string | null
    other_income_adjustments: string | null
    other_covered_tax_adjustments: string | null
    eligible_payroll: string | null
    eligible_tangible_assets: string | null
  }[]
  jurisdictions: {
    name: string
    additional_current_topup_tax: string | null
    domestic_topup_tax: string | null
  }[]
  sources: SourceRef[]
}
type Portrait = {
  id: string
  status: "draft" | "confirmed" | "stale"
  content: {
    entities: Entity[]
    ownership: Relation[]
    business_flows: Relation[]
    money_flows: Relation[]
    missing: string[]
    calculator_draft: CalculatorDraft
    review_notes?: string | null
  }
  calculator_ready: boolean
  calculator_missing: string[]
  fact_diff?: {
    fact_key: string
    old: unknown
    new: unknown
    change: string
  }[]
}

const numericFields = [
  ["financial_accounting_net_income", "会计净利润"],
  ["net_taxes_expense", "净所得税费用"],
  ["current_tax_expense", "当期所得税费用"],
  ["other_income_adjustments", "其他所得调整"],
  ["other_covered_tax_adjustments", "其他涵盖税额调整"],
  ["eligible_payroll", "合格工资"],
  ["eligible_tangible_assets", "合格有形资产"],
] as const

/** 让用户核对居民地和计算字段，并记录人工修订依据。 */
function ReviewForm({
  portrait,
  workspaceId,
  onSaved,
}: {
  portrait: Portrait
  workspaceId: string
  onSaved: () => Promise<unknown>
}) {
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [draft, setDraft] = useState<CalculatorDraft>(() =>
    structuredClone(portrait.content.calculator_draft),
  )
  const [residences, setResidences] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      portrait.content.entities.map((entity) => [
        entity.key,
        entity.tax_residence ?? "",
      ]),
    ),
  )
  // 每次修订都要求重新填写说明，避免沿用与新数值矛盾的旧假设。
  const [notes, setNotes] = useState("")
  const [missingText, setMissingText] = useState(
    portrait.content.missing.join("\n"),
  )
  const [saving, setSaving] = useState(false)

  /** 修改一个实体的计算字段，空输入保留为未知值。 */
  const setEntityValue = (
    index: number,
    field: (typeof numericFields)[number][0],
    value: string,
  ) => {
    setDraft((current) => {
      const next = structuredClone(current)
      next.entities[index][field] = value === "" ? null : value
      return next
    })
  }

  /** 保存人工核对结果，随后刷新画像状态。 */
  const save = async () => {
    if (!notes.trim()) {
      showErrorToast("请填写修订依据或计算假设")
      return
    }
    setSaving(true)
    try {
      await GroupPortraitService.portraitReviewGroupPortrait({
        path: { workspace_id: workspaceId },
        body: {
          tax_residences: Object.fromEntries(
            Object.entries(residences).map(([key, value]) => [
              key,
              value.trim() || null,
            ]),
          ),
          calculator_draft: draft,
          missing: missingText
            .split("\n")
            .map((item) => item.trim())
            .filter(Boolean),
          review_notes: notes.trim(),
        },
      })
      await onSaved()
      showSuccessToast("核对结果已保存，请确认画像")
    } catch (error) {
      handleError.call(showErrorToast, error as Error)
    } finally {
      setSaving(false)
    }
  }

  const year = draft.fiscal_year ?? 2026
  return (
    <div className="space-y-4 rounded-lg border p-4 text-sm">
      <h3 className="font-medium">核对已提取事实与 Pillar Two 输入</h3>
      <p className="text-muted-foreground">
        仅在资料与草稿不符时修改；资料未给出的数值保持空白，不要为了通过计算填
        0。
      </p>
      <p className="rounded border bg-muted/30 p-3 text-muted-foreground">
        这些金额用于 2026 年简化 Pillar Two
        测算，单位均为百万欧元。请根据财务报表、税务资料或明确的计算假设填写；“未知”与“实际为零”不同。
      </p>
      <h4 className="font-medium">① 集团范围判断（百万欧元）</h4>
      <p className="text-muted-foreground">
        前四年的集团合并收入用于判断是否达到最低税规则的规模门槛。
      </p>
      <label htmlFor="portrait-fiscal-year" className="block">
        计算财年
        <Input
          id="portrait-fiscal-year"
          type="number"
          value={draft.fiscal_year ?? ""}
          onChange={(event) =>
            setDraft({
              ...draft,
              fiscal_year: event.target.value
                ? Number(event.target.value)
                : null,
            })
          }
        />
      </label>
      <div className="grid gap-2 sm:grid-cols-4">
        {[year - 4, year - 3, year - 2, year - 1].map((revenueYear) => (
          <label key={revenueYear} htmlFor={`portrait-revenue-${revenueYear}`}>
            {revenueYear} 年合并收入
            <Input
              id={`portrait-revenue-${revenueYear}`}
              type="number"
              step="any"
              value={
                draft.consolidated_revenues.find(
                  (item) => item.year === revenueYear,
                )?.amount ?? ""
              }
              onChange={(event) =>
                setDraft((current) => ({
                  ...current,
                  consolidated_revenues: [
                    ...current.consolidated_revenues.filter(
                      (item) => item.year !== revenueYear,
                    ),
                    ...(event.target.value
                      ? [{ year: revenueYear, amount: event.target.value }]
                      : []),
                  ],
                }))
              }
            />
          </label>
        ))}
      </div>
      <h4 className="font-medium">② 实体及税收居民地</h4>
      {portrait.content.entities.map((entity, index) => (
        <label
          key={entity.key}
          htmlFor={`portrait-residence-${index}`}
          className="block"
        >
          {entity.name}的税收居民地
          <Input
            id={`portrait-residence-${index}`}
            value={residences[entity.key] ?? ""}
            onChange={(event) =>
              setResidences({ ...residences, [entity.key]: event.target.value })
            }
            placeholder="资料未证实时留空"
          />
        </label>
      ))}
      <h4 className="font-medium">③ 各实体财务输入（百万欧元）</h4>
      <p className="text-muted-foreground">
        会计利润和税费用于计算各地区的有效税率；工资及有形资产用于计算规则允许的实体活动扣除。
      </p>
      {draft.entities.map((entity, index) => (
        <div
          key={`${entity.name}-${index}`}
          className="space-y-2 rounded border p-3"
        >
          <strong>
            {entity.name}（{entity.jurisdiction}）
          </strong>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            {numericFields.map(([field, label]) => (
              <label key={field} htmlFor={`portrait-entity-${index}-${field}`}>
                {label}
                <Input
                  id={`portrait-entity-${index}-${field}`}
                  type="number"
                  step="any"
                  value={entity[field] ?? ""}
                  onChange={(event) =>
                    setEntityValue(index, field, event.target.value)
                  }
                />
              </label>
            ))}
          </div>
        </div>
      ))}
      <h4 className="font-medium">④ 管辖区税额调整（百万欧元）</h4>
      <p className="text-muted-foreground">
        只有取得明确的税额或可以说明实际为零时才填写；这些金额会影响最终补足税。
      </p>
      {draft.jurisdictions.map((item, index) => (
        <div
          key={`${item.name}-${index}`}
          className="grid gap-2 sm:grid-cols-2"
        >
          {(
            ["additional_current_topup_tax", "domestic_topup_tax"] as const
          ).map((field) => (
            <label
              key={field}
              htmlFor={`portrait-jurisdiction-${index}-${field}`}
            >
              {item.name} ·{" "}
              {field === "domestic_topup_tax" ? "本地补足税" : "额外当期补足税"}
              <Input
                id={`portrait-jurisdiction-${index}-${field}`}
                type="number"
                step="any"
                value={item[field] ?? ""}
                onChange={(event) =>
                  setDraft((current) => {
                    const next = structuredClone(current)
                    next.jurisdictions[index][field] =
                      event.target.value === "" ? null : event.target.value
                    return next
                  })
                }
              />
            </label>
          ))}
        </div>
      ))}
      <h4 className="font-medium">⑤ 修订依据、计算假设与缺失信息</h4>
      <label className="block">
        修订依据或计算假设
        <textarea
          className="min-h-20 w-full rounded-md border bg-background p-2"
          value={notes}
          onChange={(event) => setNotes(event.target.value)}
          placeholder="例如：PDF 第 2 页写明没有其他调整；A 国本地补足税假设为 0"
        />
      </label>
      <label className="block">
        待核验事项（每行一项；不会因确认画像而自动解决）
        <textarea
          className="min-h-20 w-full rounded-md border bg-background p-2"
          value={missingText}
          onChange={(event) => setMissingText(event.target.value)}
        />
      </label>
      <Button type="button" disabled={saving} onClick={save}>
        {saving ? "保存中…" : "保存核对结果"}
      </Button>
    </div>
  )
}

/** 展示事实对应的资料 ID、PDF 页码和原文摘录。 */
function Sources({ sources }: { sources: SourceRef[] }) {
  if (!sources.length) return <span className="text-amber-700">未标注来源</span>
  return (
    <ul className="mt-1 space-y-1 text-xs text-muted-foreground">
      {sources.map((source, index) => (
        <li
          key={`${source.source_id ?? source.input_id}-${source.page}-${index}`}
        >
          {source.source_type === "chat" ? "人工补充" : "资料"}{" "}
          {(source.source_id ?? source.input_id ?? "").slice(0, 8)}
          {source.page ? ` · 第 ${source.page} 页` : ""}：{source.quote}
        </li>
      ))}
    </ul>
  )
}

/** 根据公司节点和关系边绘制架构、业务或资金流图。 */
function Graph({
  title,
  entities,
  relations,
  showSources = true,
}: {
  title: string
  entities: Entity[]
  relations: Relation[]
  showSources?: boolean
}) {
  const markerId = useId()
  const isOwnership = title === "集团架构图"
  const keys = new Set(entities.map((entity) => entity.key))
  const validEdges = relations.filter(
    (edge) => keys.has(edge.source) && keys.has(edge.target) && edge.source !== edge.target,
  )
  // Build ownership layers only where the confirmed relationships permit it.
  // Cycles fall back to a neutral layout, rather than inventing a hierarchy.
  const depths = new Map<string, number>()
  if (isOwnership) {
    const remaining = new Set(keys)
    for (let pass = 0; pass < entities.length && remaining.size; pass++) {
      let advanced = false
      for (const key of remaining) {
        const parents = validEdges.filter((edge) => edge.target === key)
        if (parents.every((edge) => depths.has(edge.source))) {
          depths.set(key, parents.length ? Math.max(...parents.map((edge) => depths.get(edge.source) ?? 0)) + 1 : 0)
          remaining.delete(key)
          advanced = true
        }
      }
      if (!advanced) break
    }
  }
  const layered = isOwnership && depths.size === entities.length
  const layers = new Map<number, Entity[]>()
  if (layered) {
    for (const entity of entities) {
      const depth = depths.get(entity.key) ?? 0
      layers.set(depth, [...(layers.get(depth) ?? []), entity])
    }
  }
  const maxColumns = layered ? Math.max(1, ...Array.from(layers.values(), (items) => items.length)) : Math.min(2, Math.max(1, entities.length))
  const width = Math.max(700, maxColumns * 270 + 60)
  const rows = layered ? Math.max(1, layers.size) : Math.ceil(entities.length / 2)
  const height = Math.max(180, rows * 125 + 30)
  const positions = new Map<string, { x: number; y: number }>()
  if (layered) {
    for (const [depth, items] of layers) {
      items.forEach((entity, index) => positions.set(entity.key, {
        x: width / 2 + (index - (items.length - 1) / 2) * 270,
        y: 75 + depth * 125,
      }))
    }
  } else {
    entities.forEach((entity, index) => positions.set(entity.key, {
      x: maxColumns === 1 ? width / 2 : width * (index % 2 === 0 ? 0.25 : 0.75),
      y: 75 + Math.floor(index / 2) * 125,
    }))
  }
  function boundary(point: { x: number; y: number }, toward: { x: number; y: number }) {
    const dx = toward.x - point.x
    const dy = toward.y - point.y
    const ratio = Math.min(dx === 0 ? Infinity : 116 / Math.abs(dx), dy === 0 ? Infinity : 34 / Math.abs(dy))
    return Number.isFinite(ratio) ? { x: point.x + dx * ratio, y: point.y + dy * ratio } : point
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="font-semibold">{title}</h4>
        <span className="text-xs text-muted-foreground">{entities.length} 个主体 · {relations.length} 条关系</span>
      </div>
      <div className="consult-graph overflow-x-auto rounded-lg border">
        <svg viewBox={`0 0 ${width} ${height}`} width={width} height={height} role="img" aria-label={title} className="mx-auto h-auto max-w-none">
          <defs>
            <marker id={markerId} markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
              <path d="M0 0 L8 4 L0 8z" className="consult-graph-arrow" />
            </marker>
          </defs>
          {validEdges.map((relation, index) => {
            const from = positions.get(relation.source)
            const to = positions.get(relation.target)
            if (!from || !to) return null
            const a = boundary(from, to)
            const b = boundary(to, from)
            const label = relation.percentage != null ? `${relation.percentage}%` : relation.amount ? `${relation.amount} ${relation.currency ?? ""}` : (relation.description ?? "")
            const mid = (a.y + b.y) / 2
            const path = layered && b.y > a.y ? `M ${a.x} ${a.y} V ${mid} H ${b.x} V ${b.y}` : `M ${a.x} ${a.y} L ${b.x} ${b.y}`
            return (
              <g key={`${relation.source}-${relation.target}-${index}`}>
                <path d={path} fill="none" className="consult-graph-edge" strokeWidth="1.5" markerEnd={`url(#${markerId})`} />
                {label && <text x={(a.x + b.x) / 2 + (Math.abs(a.x - b.x) < 1 ? 10 : 0)} y={mid - 7} textAnchor={Math.abs(a.x - b.x) < 1 ? "start" : "middle"} fontSize="11" className="consult-graph-label"><title>{label}</title>{label.slice(0, 35)}</text>}
              </g>
            )
          })}
          {entities.map((entity) => {
            const point = positions.get(entity.key)
            if (!point) return null
            const root = layered && depths.get(entity.key) === 0
            return (
              <g key={entity.key} className={root ? "consult-graph-node consult-graph-root" : "consult-graph-node"}>
                <title>{entity.name} · 税收居民地：{entity.tax_residence ?? "待确认"}</title>
                <rect x={point.x - 116} y={point.y - 34} width="232" height="68" rx="5" />
                <text x={point.x} y={point.y - 5} textAnchor="middle" fontSize="13" fontWeight="600">{entity.name.length > 30 ? entity.name.slice(0, 29) + "…" : entity.name}</text>
                <text x={point.x} y={point.y + 16} textAnchor="middle" fontSize="11" className="consult-graph-residence">{entity.tax_residence ? `居民地：${entity.tax_residence}` : "税收居民地：待确认"}</text>
              </g>
            )
          })}
        </svg>
      </div>
      {relations.length === 0 && (
        <p className="text-sm text-muted-foreground">
          资料中尚无可确认的关系。
        </p>
      )}
      {relations.map((relation, index) => (
        <div
          key={`${relation.source}-${relation.target}-${index}`}
          className="text-sm"
        >
          {entities.find((item) => item.key === relation.source)?.name ??
            "未知主体"}{" "}
          →{" "}
          {entities.find((item) => item.key === relation.target)?.name ??
            "未知主体"}
          ：{relation.description ?? "关系未说明"}
          {relation.percentage != null ? `（${relation.percentage}%）` : ""}
          {relation.amount
            ? `（${relation.amount} ${relation.currency ?? ""}）`
            : ""}
          {showSources && <Sources sources={relation.sources} />}
        </div>
      ))}
    </div>
  )
}

/** 加载当前 Workspace 的画像，并提供生成与确认操作。 */
export function GroupPortrait({
  workspaceId,
  assistantMode = false,
  calculatorOnly = false,
}: {
  workspaceId: string
  assistantMode?: boolean
  calculatorOnly?: boolean
}) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [working, setWorking] = useState<"generate" | "confirm" | null>(null)
  const [editing, setEditing] = useState(false)
  const [calculating, setCalculating] = useState(false)
  const [calculation, setCalculation] =
    useState<PillarTwoCalculationResult | null>(null)
  const { data, isPending, isError } = useQuery({
    queryKey: ["group-portrait", workspaceId],
    queryFn: async (): Promise<Portrait | null> => {
      try {
        const response = await GroupPortraitService.portraitReadGroupPortrait({
          path: { workspace_id: workspaceId },
        })
        return response.data as Portrait
      } catch (error) {
        if (error instanceof AxiosError && error.response?.status === 404)
          return null
        throw error
      }
    },
  })

  /** 调用生成或确认接口，完成后刷新页面中的画像数据。 */
  const action = async (name: "generate" | "confirm") => {
    setWorking(name)
    try {
      if (name === "generate") {
        await GroupPortraitService.portraitGenerateGroupPortrait({
          path: { workspace_id: workspaceId },
          query: { reextract: Boolean(data) },
          timeout: 300_000,
        })
      } else {
        await GroupPortraitService.portraitConfirmGroupPortrait({
          path: { workspace_id: workspaceId },
        })
        await continueFlow(workspaceId)
      }
      await queryClient.invalidateQueries({
        queryKey: ["group-portrait", workspaceId],
      })
      await queryClient.invalidateQueries({
        queryKey: ["workspace-flow", workspaceId],
      })
      setCalculation(null)
      showSuccessToast(
        name === "generate" ? "集团画像草稿已生成" : "集团画像已确认",
      )
    } catch (error) {
      if (name === "confirm") {
        await queryClient.invalidateQueries({
          queryKey: ["workspace-fact-conflicts", workspaceId],
        })
      }
      handleError.call(showErrorToast, error as Error)
    } finally {
      setWorking(null)
    }
  }

  /** 使用已确认且完整的画像运行计算器，并展示辖区结果。 */
  const calculate = async () => {
    setCalculating(true)
    try {
      const response = await PillarTwoService.twoCalculateFromPortrait({
        path: { workspace_id: workspaceId },
      })
      setCalculation(response.data)
      await queryClient.invalidateQueries({
        queryKey: ["analyses", workspaceId],
      })
      await queryClient.invalidateQueries({
        queryKey: ["workspace-flow", workspaceId],
      })
    } catch (error) {
      handleError.call(showErrorToast, error as Error)
    } finally {
      setCalculating(false)
    }
  }

  if (calculatorOnly) {
    return (
      <section
        className="space-y-3 rounded-lg border p-5"
        aria-label="Pillar Two 计算输入"
      >
        <h2 className="text-xl font-semibold">Pillar Two 计算输入</h2>
        {isPending && <p>加载计算输入…</p>}
        {isError && <p role="alert">计算输入读取失败。</p>}
        {!isPending && !isError && !data && (
          <p>请先在“集团画像”中生成并确认资料。</p>
        )}
        {data && (
          <>
            <div className="rounded border bg-background p-3 text-sm">
              <h3 className="font-semibold">核心结论</h3>
              <p>
                {data.calculator_ready
                  ? "计算输入已齐全。"
                  : `仍缺少 ${data.calculator_missing.length} 项计算输入。`}
              </p>
            </div>
            <div className="rounded border bg-background p-3 text-sm">
              <h3 className="font-semibold">关键依据</h3>
              <p>
                计算财年：
                {data.content.calculator_draft.fiscal_year ?? "待确认"}
                ；金额单位：百万欧元。
              </p>
              <p>
                前四年合并收入用于规模判断；各实体利润、税费、工资和有形资产用于有效税率与补足税测算。
              </p>
            </div>
            <div className="rounded border bg-background p-3 text-sm">
              <h3 className="font-semibold">待核验事项</h3>
              <p>
                {data.calculator_missing.length
                  ? data.calculator_missing.slice(0, 3).join("；")
                  : "当前没有缺失的计算必需字段。"}
              </p>
              {data.calculator_missing.length > 3 && (
                <p>
                  另有 {data.calculator_missing.length - 3} 项，详见下方核对表。
                </p>
              )}
            </div>
            <p className="rounded border-l-4 border-primary bg-background p-3 text-sm">
              <strong>下一步操作：</strong>
              {data.calculator_ready
                ? "核对已保存的测算结果。"
                : "打开核对表补全有依据的数值；未知值保持空白。"}
            </p>
            <Button
              type="button"
              variant="outline"
              onClick={() => setEditing(!editing)}
            >
              {editing ? "收起计算输入核对表" : "核对计算输入"}
            </Button>
            {editing && (
              <ReviewForm
                key={data.id + data.status + data.content.review_notes}
                portrait={data}
                workspaceId={workspaceId}
                onSaved={async () => {
                  await queryClient.invalidateQueries({
                    queryKey: ["group-portrait", workspaceId],
                  })
                  await queryClient.invalidateQueries({
                    queryKey: ["workspace-flow", workspaceId],
                  })
                  setEditing(false)
                }}
              />
            )}
            <details className="rounded border p-3 text-sm">
              <summary className="cursor-pointer font-medium">
                专业明细：各实体财务输入与来源
              </summary>
              <div className="mt-2 space-y-2">
                <p>
                  合并收入：
                  {data.content.calculator_draft.consolidated_revenues
                    .map(
                      (item) => `${item.year} 年 ${eurMillions(item.amount)}`,
                    )
                    .join("；") || "待确认"}
                </p>
                {data.content.calculator_draft.entities.map((entity, index) => (
                  <p key={`${entity.name}-${index}`}>
                    {entity.name}（{entity.jurisdiction}）：会计净利润{" "}
                    {eurMillions(entity.financial_accounting_net_income)}
                    ；当期税 {eurMillions(entity.current_tax_expense)}；合格工资{" "}
                    {eurMillions(entity.eligible_payroll)}；有形资产{" "}
                    {eurMillions(entity.eligible_tangible_assets)}
                  </p>
                ))}
                <Sources sources={data.content.calculator_draft.sources} />
              </div>
            </details>
          </>
        )}
      </section>
    )
  }

  return (
    <section className="space-y-5 rounded-lg border p-5">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-xl font-semibold">集团画像</h2>
        {!assistantMode && (
          <Button
            type="button"
            onClick={() => action("generate")}
            disabled={working !== null}
          >
            {working === "generate"
              ? "分析中…"
              : data
                ? "重新生成"
                : "生成画像"}
          </Button>
        )}
      </div>
      {isPending && <p>加载中…</p>}
      {isError && (
        <p role="alert" className="text-destructive">
          画像加载失败
        </p>
      )}
      {!isPending && !isError && !data && (
        <p className="text-muted-foreground">暂无画像。请先上传资料。</p>
      )}
      {data && (
        <>
          <p className="text-sm">
            状态：
            {data.status === "draft"
              ? "待确认"
              : data.status === "stale"
                ? "资料已变化，请重新生成"
                : "已确认"}
          </p>
          <div className="space-y-3 rounded border bg-background p-4 text-sm">
            <h3 className="font-semibold">核心结论</h3>
            <p>
              已识别 {data.content.entities.length} 家公司、
              {data.content.ownership.length} 条股权关系。
              {data.calculator_ready
                ? "Pillar Two 计算所需字段已齐全。"
                : `Pillar Two 计算尚缺 ${data.calculator_missing.length} 项输入。`}
            </p>
            <div className="grid gap-2 sm:grid-cols-2">
              {data.content.entities.map((entity) => (
                <div key={entity.key} className="rounded border p-3">
                  <strong>{entity.name}</strong>
                  <p>税收居民地：{entity.tax_residence ?? "待核实"}</p>
                  <p>主要职能：{entity.functions.join("、") || "待核实"}</p>
                </div>
              ))}
            </div>
          </div>
          <Graph
            title="集团架构图"
            entities={data.content.entities}
            relations={data.content.ownership}
            showSources={false}
          />
          <div className="rounded border bg-background p-3 text-sm">
            <h3 className="font-semibold">关键依据</h3>
            <p className="text-muted-foreground">
              公司与股权关系均可在下方专业明细中逐项核对资料、页码和原文。
            </p>
            {data.content.entities[0]?.sources[0] && (
              <p className="mt-1">
                例如：{data.content.entities[0].sources[0].quote.slice(0, 120)}
              </p>
            )}
          </div>
          {data.content.missing.length > 0 && (
            <div className="rounded border bg-background p-3 text-sm">
              <h3 className="font-semibold">待核验事项</h3>
              <p className="text-muted-foreground">
                这些提示不都阻断画像确认；计算必需字段由页面顶部助手单独提示。
              </p>
              {(
                [
                  ["企业事实待补充", classifyNotes(data.content.missing).facts],
                  [
                    "专业材料待补充",
                    classifyNotes(data.content.missing).materials,
                  ],
                  ["法律规则待核验", classifyNotes(data.content.missing).rules],
                ] as const
              ).map(([title, items]) =>
                items.length ? (
                  <p key={title} className="mt-1">
                    {title}：{items.length} 项
                  </p>
                ) : null,
              )}
            </div>
          )}
          <p className="rounded border-l-4 border-primary bg-background p-3 text-sm">
            <strong>下一步操作：</strong>
            {data.status === "draft"
              ? "核对公司、股权、居民地与关键来源；有误时修订，确认后使用顶部按钮继续。"
              : data.status === "stale"
                ? "资料已有变化，请重新提取并核对画像。"
                : "画像已确认；如需纠正事实，可使用下方对话入口。"}
          </p>
          {data.status !== "stale" && (
            <div className="flex gap-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => setEditing(!editing)}
              >
                {editing ? "收起核对表" : "核对并补全"}
              </Button>
              {data.status === "draft" && !assistantMode && (
                <Button
                  type="button"
                  variant="outline"
                  disabled={working !== null}
                  onClick={() => action("confirm")}
                >
                  {working === "confirm" ? "确认中…" : "确认画像事实"}
                </Button>
              )}
            </div>
          )}
          {editing && data.status !== "stale" && (
            <ReviewForm
              key={data.id + data.status + data.content.review_notes}
              portrait={data}
              workspaceId={workspaceId}
              onSaved={async () => {
                await queryClient.invalidateQueries({
                  queryKey: ["group-portrait", workspaceId],
                })
                await queryClient.invalidateQueries({
                  queryKey: ["workspace-flow", workspaceId],
                })
                setEditing(false)
                setCalculation(null)
              }}
            />
          )}
          <details
            className="rounded border p-3"
            key={`${data.id}-${data.status}`}
          >
            <summary className="cursor-pointer font-medium">
              专业明细：业务、资金、来源与计算输入
            </summary>
            <div className="mt-3 space-y-4">
              <div className="space-y-2 rounded border p-3 text-sm">
                <h3 className="font-medium">股权关系来源</h3>
                {data.content.ownership.map((relation, index) => (
                  <div key={`${relation.source}-${relation.target}-${index}`}>
                    {data.content.entities.find(
                      (item) => item.key === relation.source,
                    )?.name ?? "未知主体"}{" "}
                    →{" "}
                    {data.content.entities.find(
                      (item) => item.key === relation.target,
                    )?.name ?? "未知主体"}
                    <Sources sources={relation.sources} />
                  </div>
                ))}
              </div>
              <Graph
                title="业务关系图"
                entities={data.content.entities}
                relations={data.content.business_flows}
              />
              <Graph
                title="资金流向图"
                entities={data.content.entities}
                relations={data.content.money_flows}
              />
              <div className="space-y-2">
                <h3 className="font-medium">公司与职能</h3>
                {data.content.entities.map((entity) => (
                  <div key={entity.key} className="rounded border p-3 text-sm">
                    <strong>{entity.name}</strong> ·{" "}
                    {entity.region ?? "地区待确认"} /{" "}
                    {entity.country ?? "国家待确认"} · 税收居民地：
                    {entity.tax_residence ?? "待确认"}
                    <p>职能：{entity.functions.join("、") || "待确认"}</p>
                    <Sources sources={entity.sources} />
                  </div>
                ))}
              </div>
              {data.content.missing.length > 0 && (
                <div className="space-y-2 rounded border p-3 text-sm">
                  <h3 className="font-medium">待核验事项</h3>
                  <p className="text-muted-foreground">
                    这些提示不等于画像确认失败；法律规则请在法律分析阶段核验。
                  </p>
                  {(
                    [
                      [
                        "企业事实待补充",
                        classifyNotes(data.content.missing).facts,
                      ],
                      [
                        "专业材料待补充",
                        classifyNotes(data.content.missing).materials,
                      ],
                      [
                        "法律规则待核验",
                        classifyNotes(data.content.missing).rules,
                      ],
                    ] as const
                  ).map(([title, items]) =>
                    items.length ? (
                      <div key={title}>
                        <h4 className="font-medium">{title}</h4>
                        <ul className="list-disc pl-5">
                          {items.map((item, index) => (
                            <li key={`${title}-${index}`}>{item}</li>
                          ))}
                        </ul>
                      </div>
                    ) : null,
                  )}
                </div>
              )}
              <div className="space-y-2 rounded border p-3 text-sm">
                <h3 className="font-medium">
                  Pillar Two 计算输入预览（百万欧元）
                </h3>
                <p className="text-muted-foreground">
                  依次用于集团范围判断、各实体 GloBE
                  所得和涵盖税额、管辖区有效税率与补足税计算。
                </p>
                <p>
                  财年：{data.content.calculator_draft.fiscal_year ?? "待确认"}
                </p>
                <p>
                  合并收入：
                  {data.content.calculator_draft.consolidated_revenues
                    .map(
                      (item) => `${item.year} 年 ${eurMillions(item.amount)}`,
                    )
                    .join("；") || "待确认"}
                </p>
                {data.content.calculator_draft.entities.map((entity, index) => (
                  <p key={`${entity.name}-${index}`}>
                    {entity.name}（{entity.jurisdiction}）：会计净利润{" "}
                    {eurMillions(entity.financial_accounting_net_income)}
                    ，所得税费用 {eurMillions(entity.net_taxes_expense)}，当期税{" "}
                    {eurMillions(entity.current_tax_expense)}，工资{" "}
                    {eurMillions(entity.eligible_payroll)}，有形资产{" "}
                    {eurMillions(entity.eligible_tangible_assets)}
                  </p>
                ))}
                {data.content.calculator_draft.jurisdictions.map((item) => (
                  <p key={item.name}>
                    {item.name}：额外当期补足税{" "}
                    {eurMillions(item.additional_current_topup_tax)}，本地补足税{" "}
                    {eurMillions(item.domestic_topup_tax)}
                  </p>
                ))}
                <Sources sources={data.content.calculator_draft.sources} />
              </div>
              <div className="text-sm">
                计算器输入：
                {data.calculator_ready ? "已确认且字段齐全" : "暂不可用"}
                {data.calculator_missing.length > 0 && (
                  <p className="text-muted-foreground">
                    缺少：{data.calculator_missing.join("、")}
                  </p>
                )}
              </div>
              {data.content.review_notes && (
                <p className="text-sm">
                  人工核对说明：{data.content.review_notes}
                </p>
              )}
              {data.status === "draft" && Boolean(data.fact_diff?.length) && (
                <details className="rounded border p-3 text-sm">
                  <summary className="cursor-pointer">
                    技术事实差异（{data.fact_diff?.length}）
                  </summary>
                  <ul className="mt-2 max-h-64 space-y-2 overflow-auto">
                    {data.fact_diff?.map((item, index) => (
                      <li
                        key={`${item.fact_key}-${index}`}
                        className="border-t pt-2"
                      >
                        {item.fact_key} · {item.change}：
                        {JSON.stringify(item.old) ?? "无"} →{" "}
                        {JSON.stringify(item.new)}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </div>
          </details>
          {data.calculator_ready && !assistantMode && (
            <Button type="button" disabled={calculating} onClick={calculate}>
              {calculating ? "计算中…" : "运行 Pillar Two 计算器"}
            </Button>
          )}
          {assistantMode && data && (
            <details className="text-sm">
              <summary className="cursor-pointer">重新提取这份资料</summary>
              <Button
                type="button"
                variant="outline"
                className="mt-2"
                disabled={working !== null}
                onClick={() => action("generate")}
              >
                {working === "generate" ? "分析中…" : "重新提取并生成画像草稿"}
              </Button>
            </details>
          )}
          {calculation && (
            <div className="space-y-2 rounded border p-3 text-sm">
              <h3 className="font-medium">
                Pillar Two 测算结果（{calculation.unit}）
              </h3>
              <p>
                适用范围：
                {calculation.in_scope
                  ? "是"
                  : calculation.in_scope === false
                    ? "否"
                    : "资料不足"}
              </p>
              {calculation.jurisdictions.map((item) => (
                <p key={item.name}>
                  {item.name}：状态 {item.status}；ETR{" "}
                  {item.effective_tax_rate ?? "—"}；补足税{" "}
                  {item.topup_tax ?? "—"}
                  {item.missing.length
                    ? `；缺少 ${item.missing.join("、")}`
                    : ""}
                </p>
              ))}
              <p className="text-muted-foreground">{calculation.limitation}</p>
            </div>
          )}
        </>
      )}
    </section>
  )
}
