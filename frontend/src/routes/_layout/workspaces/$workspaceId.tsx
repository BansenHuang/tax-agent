import { useQuery } from "@tanstack/react-query"
import { createFileRoute, useNavigate } from "@tanstack/react-router"

import { WorkspacesService } from "@/client"
import { WorkspaceAssistant } from "@/components/Workspaces/WorkspaceAssistant"
import { WorkspaceChat } from "@/components/Workspaces/WorkspaceChat"
import { readFlowState } from "@/components/Workspaces/workspaceFlowApi"
import {
  isWorkspaceModule,
  moduleForStep,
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
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Workspace: {data.name}</h1>
        {data.description && (
          <p className="text-muted-foreground">{data.description}</p>
        )}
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
