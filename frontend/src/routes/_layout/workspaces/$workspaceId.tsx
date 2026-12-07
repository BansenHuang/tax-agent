import { useQuery } from "@tanstack/react-query"
import { createFileRoute, useNavigate } from "@tanstack/react-router"

import { WorkspacesService } from "@/client"
import { WorkspaceAssistant } from "@/components/Workspaces/WorkspaceAssistant"
import { WorkspaceChat } from "@/components/Workspaces/WorkspaceChat"
import { readFlowState } from "@/components/Workspaces/workspaceFlowApi"
import {
  isWorkspaceModule,
  moduleForStep,
  workspaceModules,
  type WorkspaceModule,
} from "@/components/Workspaces/workspaceNavigation"

export const Route = createFileRoute("/_layout/workspaces/$workspaceId")({
  component: WorkspacePage,
  validateSearch: (
    search: Record<string, unknown>,
  ): { module?: WorkspaceModule } =>
    isWorkspaceModule(search.module) ? { module: search.module } : {},
})

function WorkspacePage() {
  const { workspaceId } = Route.useParams()
  const { module } = Route.useSearch()
  const navigate = useNavigate()
  const { data, isPending, isError } = useQuery({
    queryKey: ["workspace", workspaceId],
    queryFn: async () =>
      (
        await WorkspacesService.readWorkspace({
          path: { workspace_id: workspaceId },
        })
      ).data,
  })
  const flow = useQuery({
    queryKey: ["workspace-flow", workspaceId],
    queryFn: () => readFlowState(workspaceId),
  })
  const visibleModule = module ?? moduleForStep(flow.data?.step)

  /** 自动推进后打开新阶段；用户手动切换页面时不调用此函数。 */
  const followFlow = async (step: Parameters<typeof moduleForStep>[0]) => {
    await navigate({
      to: "/workspaces/$workspaceId",
      params: { workspaceId },
      search: { module: moduleForStep(step) },
    })
  }

  if (isPending) return <p>加载中…</p>
  if (isError) return <p role="alert">无法打开此 Workspace。</p>

  return (
    <div className="consult-workspace space-y-7">
      <div className="border-b pb-6">
        <p className="consult-kicker">Engagement / Workspace</p>
        <div className="mt-3 flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <h1 className="consult-display break-words">{data.name}</h1>
            {data.description && <p className="mt-3 max-w-3xl leading-7 text-muted-foreground">{data.description}</p>}
          </div>
          <div className="border-l-2 border-primary pl-4 text-sm">
            <p className="consult-kicker">当前阶段</p>
            <p className="mt-1 font-semibold">{flow.isError ? "状态读取失败" : flow.isPending ? "读取中" : workspaceModules.find((item) => item.key === moduleForStep(flow.data?.step))?.label}</p>
          </div>
        </div>
      </div>
      <WorkspaceAssistant
        workspaceId={workspaceId}
        visibleModule={visibleModule}
        onStepChange={followFlow}
      />
      <WorkspaceChat workspaceId={workspaceId} onStepChange={followFlow} />
    </div>
  )
}
