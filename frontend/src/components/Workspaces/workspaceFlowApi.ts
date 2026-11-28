import { client } from "@/client/client.gen"

export type FlowState = {
  status:
    | "idle"
    | "running"
    | "awaiting_review"
    | "awaiting_input"
    | "completed"
    | "failed"
  step:
    | "input"
    | "group_portrait"
    | "law"
    | "pillar_two"
    | "case"
    | "risk"
    | "scenario"
    | "proposal"
    | "done"
  message: string
  target: string
  review_id: string | null
  missing: string[]
}

/** 读取已保存的流程位置；此操作不会调用模型。 */
export async function readFlowState(workspaceId: string): Promise<FlowState> {
  const response = await client.get<FlowState>({
    url: "/api/v1/workspaces/{workspace_id}/assistant/state",
    path: { workspace_id: workspaceId },
    security: [{ scheme: "bearer", type: "http" }],
  })
  return response.data as unknown as FlowState
}

/** 用户显式开始或继续分析，直到下一处人工审核。 */
export async function continueFlow(workspaceId: string): Promise<FlowState> {
  const response = await client.post<FlowState>({
    url: "/api/v1/workspaces/{workspace_id}/assistant/continue",
    path: { workspace_id: workspaceId },
    security: [{ scheme: "bearer", type: "http" }],
    timeout: 300_000,
  })
  return response.data as unknown as FlowState
}
