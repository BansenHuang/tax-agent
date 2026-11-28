import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { Folder } from "lucide-react"

import { workspacesQuery } from "@/components/Workspaces/query"

export const Route = createFileRoute("/_layout/workspaces/")({
  component: WorkspacesPage,
})

function WorkspacesPage() {
  const { data, isPending, isError } = useQuery(workspacesQuery)

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">我的 Workspace</h1>
        <p className="text-muted-foreground">在左侧新建或选择工作空间。</p>
      </div>
      {isPending && <p>加载中…</p>}
      {isError && <p role="alert">加载 Workspace 失败。</p>}
      {data?.data.length === 0 && (
        <p className="text-muted-foreground">暂无 Workspace</p>
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        {data?.data.map((workspace) => (
          <Link
            key={workspace.id}
            to="/workspaces/$workspaceId"
            params={{ workspaceId: workspace.id }}
            className="rounded-lg border p-4 hover:bg-accent"
          >
            <div className="flex items-center gap-2 font-medium">
              <Folder className="size-4" /> {workspace.name}
            </div>
            {workspace.description && (
              <p className="mt-2 text-sm text-muted-foreground">
                {workspace.description}
              </p>
            )}
          </Link>
        ))}
      </div>
    </div>
  )
}
