import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { ArrowRight, Folder } from "lucide-react"
import { workspacesQuery } from "@/components/Workspaces/query"

export const Route = createFileRoute("/_layout/workspaces/")({
  component: WorkspacesPage,
})

function WorkspacesPage() {
  const { data, isPending, isError } = useQuery(workspacesQuery)
  return (
    <div className="space-y-8">
      <div className="border-b pb-7">
        <p className="consult-kicker">Portfolio / Engagements</p>
        <h1 className="consult-display mt-3">我的 Workspace</h1>
        <p className="mt-3 text-muted-foreground">管理跨境税务项目，在左侧新建或选择工作空间。</p>
      </div>
      <div className="flex items-center justify-between"><h2 className="text-lg font-semibold">全部项目</h2><span className="text-sm text-muted-foreground">{isPending || isError ? "—" : data?.count ?? 0} 个项目</span></div>
      {isPending && <p>加载中…</p>}
      {isError && <p role="alert">加载 Workspace 失败。</p>}
      {data?.data.length === 0 && <div className="consult-empty"><Folder className="size-8 text-primary" /><p>暂无 Workspace</p><p className="text-sm text-muted-foreground">点击左侧加号创建新项目。</p></div>}
      <div className="divide-y border-y">
        {data?.data.map((workspace) => (
          <Link key={workspace.id} to="/workspaces/$workspaceId" params={{ workspaceId: workspace.id }} className="consult-project-row">
            <div className="consult-project-icon"><Folder className="size-5" /></div>
            <div className="min-w-0 flex-1"><p className="font-semibold">{workspace.name}</p><p className="mt-1 text-sm text-muted-foreground">{workspace.description || "跨境税务分析项目"}</p></div>
            <ArrowRight className="size-4 shrink-0 text-primary" />
          </Link>
        ))}
      </div>
    </div>
  )
}
