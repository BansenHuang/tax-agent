import { useQuery, useQueryClient } from "@tanstack/react-query"
import { type FormEvent, useState } from "react"

import {
  type GroupPortraitPublic,
  GroupPortraitService,
  WorkspaceChatService,
} from "@/client"
import { Button } from "@/components/ui/button"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { factFieldLabels, percent, readableValue } from "./presentation"
import { type FlowState, readFlowState } from "./workspaceFlowApi"

/** 用公司与交易名称解释稳定事实键；技术键只留在折叠明细中。 */
function factLabel(
  key: string,
  portrait: GroupPortraitPublic | null | undefined,
): string {
  const parts = key.split("/")
  const entities = portrait?.content.entities ?? []
  const companyName = (id: string) =>
    entities.find((item) => item.key === id)?.name ?? "当前公司"
  const field = factFieldLabels[parts[parts.length - 1] ?? ""] ?? "相关信息"
  if (parts[0] === "entity" && parts.length >= 3)
    return `${companyName(parts[1])} · ${field}`
  if (parts[0] === "calculator" && parts[1] === "entity")
    return `${companyName(parts[2])} · ${field}`
  if (parts[0] === "calculator" && parts[1] === "jurisdiction")
    return `${parts[2] ?? "当前地区"} · ${field}`
  if (parts[0] === "relation") {
    const kind = parts[1] as "ownership" | "business_flows" | "money_flows"
    const relations = portrait?.content[kind] ?? []
    const relation = relations.find((item) => item.id === parts[2])
    return relation
      ? `${companyName(relation.source)} → ${companyName(relation.target)} · ${field}`
      : `集团关系 · ${field}`
  }
  if (parts[0] === "transaction") {
    const transaction = portrait?.content.transactions?.find(
      (item) => item.id === parts[1],
    )
    return transaction
      ? `${companyName(transaction.source)} → ${companyName(transaction.target)} · ${field}`
      : `集团交易 · ${field}`
  }
  return field
}

/** 百分比字段按用户阅读方式显示，不把未知值解释为零。 */
function previewValue(key: string, value: unknown): string {
  if (value == null || value === "") return "未知"
  const parts = key.split("/")
  const field = parts[parts.length - 1]
  if (field === "interest_rate") return percent(readableValue(value))
  if (field === "percentage") return `${readableValue(value)}%`
  return readableValue(value)
}

export function WorkspaceChat({
  workspaceId,
  onStepChange,
}: {
  workspaceId: string
  onStepChange?: (step: FlowState["step"]) => Promise<void>
}) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const [text, setText] = useState("")
  const [busy, setBusy] = useState(false)
  const [selectedIdentities, setSelectedIdentities] = useState<
    Record<string, string>
  >({})
  const portrait = useQuery({
    queryKey: ["group-portrait", workspaceId],
    queryFn: async (): Promise<GroupPortraitPublic | null> => {
      const result = await GroupPortraitService.portraitReadGroupPortrait({
        path: { workspace_id: workspaceId },
      })
      return result.data
    },
    retry: false,
  })
  const messages = useQuery({
    queryKey: ["workspace-chat", workspaceId],
    queryFn: async () =>
      (
        await WorkspaceChatService.chatListChatMessages({
          path: { workspace_id: workspaceId },
        })
      ).data,
  })
  const actions = useQuery({
    queryKey: ["workspace-chat-actions", workspaceId],
    queryFn: async () =>
      (
        await WorkspaceChatService.chatListChatActions({
          path: { workspace_id: workspaceId },
        })
      ).data,
  })
  const conflicts = useQuery({
    queryKey: ["workspace-fact-conflicts", workspaceId],
    queryFn: async () =>
      (
        await WorkspaceChatService.chatListFactConflicts({
          path: { workspace_id: workspaceId },
        })
      ).data,
  })

  const refresh = async () => {
    await Promise.all([
      queryClient.invalidateQueries({
        queryKey: ["workspace-chat", workspaceId],
      }),
      queryClient.invalidateQueries({
        queryKey: ["workspace-chat-actions", workspaceId],
      }),
      queryClient.invalidateQueries({
        queryKey: ["workspace-fact-conflicts", workspaceId],
      }),
      queryClient.invalidateQueries({
        queryKey: ["group-portrait", workspaceId],
      }),
      queryClient.invalidateQueries({ queryKey: ["analyses", workspaceId] }),
      queryClient.invalidateQueries({
        queryKey: ["workspace-flow", workspaceId],
      }),
    ])
  }

  const send = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!text.trim()) return
    setBusy(true)
    try {
      await WorkspaceChatService.chatCreateChatMessage({
        path: { workspace_id: workspaceId },
        body: { content: text.trim() },
        timeout: 300_000,
      })
      setText("")
      await refresh()
    } catch (error) {
      handleError.call(showErrorToast, error as Error)
    } finally {
      setBusy(false)
    }
  }

  const decide = async (actionId: string, confirm: boolean) => {
    setBusy(true)
    try {
      if (confirm) {
        await WorkspaceChatService.chatConfirmChatAction({
          path: { workspace_id: workspaceId, action_id: actionId },
          timeout: 300_000,
        })
      } else {
        await WorkspaceChatService.chatDismissChatAction({
          path: { workspace_id: workspaceId, action_id: actionId },
        })
      }
      await refresh()
      if (confirm) await onStepChange?.((await readFlowState(workspaceId)).step)
    } catch (error) {
      handleError.call(showErrorToast, error as Error)
    } finally {
      setBusy(false)
    }
  }

  const resolveConflict = async (conflictId: string, createNew: boolean) => {
    setBusy(true)
    try {
      await WorkspaceChatService.chatResolveFactConflict({
        path: { workspace_id: workspaceId, conflict_id: conflictId },
        body: {
          create_new: createNew,
          selected_id: createNew ? null : selectedIdentities[conflictId],
        },
      })
      await refresh()
      await onStepChange?.((await readFlowState(workspaceId)).step)
    } catch (error) {
      handleError.call(showErrorToast, error as Error)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="consult-chat space-y-3 rounded-lg border bg-card p-5 md:p-6">
      <h2 className="text-xl font-semibold">与助手对话</h2>
      <p className="text-sm text-muted-foreground">
        可输入“继续分析”，也可补充或纠正事实、追问结果。事实修改会先显示预览，确认后才生效。
      </p>
      <div className="max-h-80 space-y-2 overflow-y-auto" aria-live="polite">
        {messages.data?.map((message) => (
          <div
            key={message.id}
            className={`rounded p-2 text-sm ${message.role === "user" ? "bg-muted" : "border"}`}
          >
            <span className="font-medium">
              {message.role === "user"
                ? "你"
                : message.role === "review"
                  ? "人工审核"
                  : "助手"}
              ：
            </span>
            <span className="whitespace-pre-wrap">{message.content}</span>
          </div>
        ))}
      </div>
      {actions.data?.map((action) => (
        <div
          key={action.id}
          className="space-y-2 rounded border border-amber-500 p-3 text-sm"
        >
          <p className="font-medium">待确认操作</p>
          {action.kind === "fact_change" ? (
            <div className="space-y-2">
              <p>
                <strong>
                  {factLabel(String(action.preview.fact_key), portrait.data)}
                </strong>
                ：
              </p>
              <p>
                当前值：
                {previewValue(
                  String(action.preview.fact_key),
                  action.preview.old,
                )}{" "}
                → 修改为：
                {previewValue(
                  String(action.preview.fact_key),
                  action.preview.new,
                )}
              </p>
              <p className="text-muted-foreground">
                确认后旧值仍可追溯，依赖旧事实的分析会标记为过期。
              </p>
              <details>
                <summary className="cursor-pointer">查看技术明细</summary>
                <code className="break-all">
                  {String(action.preview.fact_key)} ·{" "}
                  {JSON.stringify(action.preview.old)} →{" "}
                  {JSON.stringify(action.preview.new)}
                </code>
              </details>
            </div>
          ) : (
            <p>
              运行{" "}
              {String(action.preview.operation) === "workflow"
                ? "下一阶段分析"
                : String(action.preview.operation)}
            </p>
          )}
          <div className="flex gap-2">
            <Button
              type="button"
              size="sm"
              disabled={busy}
              onClick={() => decide(action.id, true)}
            >
              确认执行
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={busy}
              onClick={() => decide(action.id, false)}
            >
              舍弃
            </Button>
          </div>
        </div>
      ))}
      {conflicts.data?.map((conflict) => (
        <div
          key={conflict.id}
          className="space-y-2 rounded border border-amber-500 p-3 text-sm"
        >
          <p className="font-medium">
            实体或关系身份冲突：{String(conflict.candidate.kind)}
          </p>
          <p>
            这条新事实可能对应已有公司或交易，请先确认它的身份，避免重复创建。
          </p>
          <details>
            <summary className="cursor-pointer">查看候选技术明细</summary>
            <p className="break-all">
              {JSON.stringify(conflict.candidate.value)}
            </p>
          </details>
          <select
            aria-label="选择对应的已有实例"
            className="rounded border bg-background p-2"
            value={selectedIdentities[conflict.id] ?? ""}
            onChange={(event) =>
              setSelectedIdentities((current) => ({
                ...current,
                [conflict.id]: event.target.value,
              }))
            }
          >
            <option value="">选择已有实例</option>
            {conflict.possible_fact_keys.map((key) => (
              <option key={key} value={key}>
                {factLabel(key, portrait.data)}
              </option>
            ))}
          </select>
          <div className="flex gap-2">
            <Button
              type="button"
              size="sm"
              disabled={busy || !selectedIdentities[conflict.id]}
              onClick={() => resolveConflict(conflict.id, false)}
            >
              确认匹配
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={busy}
              onClick={() => resolveConflict(conflict.id, true)}
            >
              明确创建新实例
            </Button>
          </div>
        </div>
      ))}
      <form onSubmit={send} className="flex gap-2">
        <input
          aria-label="向 Workspace 助手提问"
          className="min-w-0 flex-1 rounded-md border bg-background px-3 py-2 text-sm"
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="例如：香港公司的税收居民地应为中国"
        />
        <Button type="submit" disabled={busy || !text.trim()}>
          {busy ? "处理中…" : "发送"}
        </Button>
      </form>
    </section>
  )
}
