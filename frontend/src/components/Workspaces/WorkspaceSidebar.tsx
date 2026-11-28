import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Link, useNavigate, useRouterState } from "@tanstack/react-router"
import {
  BookOpen,
  Calculator,
  ChartColumn,
  FileText,
  Folder,
  GitBranch,
  ListChecks,
  MoreHorizontal,
  Pencil,
  Plus,
  Scale,
  ShieldAlert,
  Trash2,
} from "lucide-react"
import { type FormEvent, useState } from "react"

import { type WorkspacePublic, WorkspacesService } from "@/client"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarMenu,
  SidebarMenuAction,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { workspacesQuery } from "./query"
import { readFlowState } from "./workspaceFlowApi"
import {
  isWorkspaceModule,
  moduleForStep,
  type WorkspaceModule,
  workspaceModules,
} from "./workspaceNavigation"

const moduleIcons = {
  input: FileText,
  group_portrait: GitBranch,
  law: Scale,
  pillar_two: Calculator,
  case: BookOpen,
  risk: ShieldAlert,
  scenario: ChartColumn,
  proposal: ListChecks,
} satisfies Record<WorkspaceModule, typeof FileText>

export function WorkspaceSidebar() {
  const { data, isPending, isError } = useQuery(workspacesQuery)
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const location = useRouterState({ select: (state) => state.location })
  const pathname = location.pathname
  const activeWorkspaceId = pathname.match(/^\/workspaces\/([^/]+)$/)?.[1]
  const flow = useQuery({
    queryKey: ["workspace-flow", activeWorkspaceId],
    queryFn: () => readFlowState(activeWorkspaceId ?? ""),
    enabled: Boolean(activeWorkspaceId),
  })
  const selectedModule = isWorkspaceModule(location.search.module)
    ? location.search.module
    : moduleForStep(flow.data?.step)
  const { isMobile, setOpenMobile } = useSidebar()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [editor, setEditor] = useState<WorkspacePublic | "create" | null>(null)
  const [deleting, setDeleting] = useState<WorkspacePublic | null>(null)
  const [name, setName] = useState("")
  const [description, setDescription] = useState("")
  const [saving, setSaving] = useState(false)
  const [removing, setRemoving] = useState(false)

  const openCreate = () => {
    setName("")
    setDescription("")
    setEditor("create")
  }

  const openEdit = (workspace: WorkspacePublic) => {
    setName(workspace.name)
    setDescription(workspace.description ?? "")
    setEditor(workspace)
  }

  const save = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!editor || !name.trim()) return
    setSaving(true)
    try {
      const body = {
        name: name.trim(),
        description: description.trim() || null,
      }
      if (editor === "create") {
        const response = await WorkspacesService.createWorkspace({ body })
        await navigate({
          to: "/workspaces/$workspaceId",
          params: { workspaceId: response.data.id },
        })
        showSuccessToast("工作空间已创建")
      } else {
        await WorkspacesService.updateWorkspace({
          path: { workspace_id: editor.id },
          body,
        })
        await queryClient.invalidateQueries({
          queryKey: ["workspace", editor.id],
        })
        showSuccessToast("工作空间已更新")
      }
      await queryClient.invalidateQueries({ queryKey: ["workspaces"] })
      setEditor(null)
    } catch (error) {
      handleError.call(showErrorToast, error as Error)
    } finally {
      setSaving(false)
    }
  }

  const remove = async () => {
    if (!deleting) return
    setRemoving(true)
    try {
      await WorkspacesService.deleteWorkspace({
        path: { workspace_id: deleting.id },
      })
      if (pathname === `/workspaces/${deleting.id}`) {
        await navigate({ to: "/workspaces" })
      }
      await queryClient.invalidateQueries({ queryKey: ["workspaces"] })
      queryClient.removeQueries({ queryKey: ["workspace", deleting.id] })
      showSuccessToast("工作空间已删除")
      setDeleting(null)
    } catch (error) {
      handleError.call(showErrorToast, error as Error)
    } finally {
      setRemoving(false)
    }
  }

  return (
    <>
      <SidebarGroup>
        <div className="flex items-center justify-between pr-2 group-data-[collapsible=icon]:justify-center">
          <SidebarGroupLabel asChild>
            <Link to="/workspaces">我的 Workspace</Link>
          </SidebarGroupLabel>
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            aria-label="新建 Workspace"
            title="新建 Workspace"
            onClick={openCreate}
          >
            <Plus />
          </Button>
        </div>
        <SidebarGroupContent>
          <SidebarMenu>
            {isPending && (
              <p className="px-2 text-xs text-muted-foreground">加载中…</p>
            )}
            {isError && (
              <p className="px-2 text-xs text-destructive">加载失败</p>
            )}
            {data?.data.length === 0 && (
              <p className="px-2 text-xs text-muted-foreground group-data-[collapsible=icon]:hidden">
                暂无 Workspace
              </p>
            )}
            {data?.data.map((workspace) => (
              <SidebarMenuItem key={workspace.id}>
                <SidebarMenuButton
                  asChild
                  tooltip={workspace.name}
                  isActive={pathname === `/workspaces/${workspace.id}`}
                >
                  <Link
                    to="/workspaces/$workspaceId"
                    params={{ workspaceId: workspace.id }}
                    onClick={() => isMobile && setOpenMobile(false)}
                  >
                    <Folder />
                    <span>{workspace.name}</span>
                  </Link>
                </SidebarMenuButton>
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <SidebarMenuAction
                      showOnHover
                      aria-label={`${workspace.name} 更多选项`}
                    >
                      <MoreHorizontal />
                    </SidebarMenuAction>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent side="right" align="start">
                    <DropdownMenuItem onSelect={() => openEdit(workspace)}>
                      <Pencil /> 编辑项目
                    </DropdownMenuItem>
                    <DropdownMenuItem
                      variant="destructive"
                      onSelect={() => setDeleting(workspace)}
                    >
                      <Trash2 /> 删除项目
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              </SidebarMenuItem>
            ))}
          </SidebarMenu>
          {activeWorkspaceId && (
            <div className="mt-3 border-t pt-3">
              <SidebarGroupLabel>当前 Workspace</SidebarGroupLabel>
              <SidebarMenu aria-label="Workspace 业务模块">
                {workspaceModules.map(({ key, label }) => {
                  const Icon = moduleIcons[key]
                  return (
                    <SidebarMenuItem key={key}>
                      <SidebarMenuButton
                        asChild
                        tooltip={label}
                        isActive={selectedModule === key}
                      >
                        <Link
                          to="/workspaces/$workspaceId"
                          params={{ workspaceId: activeWorkspaceId }}
                          search={{ module: key }}
                          onClick={() => isMobile && setOpenMobile(false)}
                        >
                          <Icon />
                          <span>{label}</span>
                        </Link>
                      </SidebarMenuButton>
                    </SidebarMenuItem>
                  )
                })}
              </SidebarMenu>
            </div>
          )}
        </SidebarGroupContent>
      </SidebarGroup>

      <Dialog
        open={editor !== null}
        onOpenChange={(open) => !open && setEditor(null)}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {editor === "create" ? "新建 Workspace" : "编辑 Workspace"}
            </DialogTitle>
            <DialogDescription>填写工作空间名称和可选说明。</DialogDescription>
          </DialogHeader>
          <form onSubmit={save} className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="workspace-name">名称</Label>
              <Input
                id="workspace-name"
                value={name}
                onChange={(event) => setName(event.target.value)}
                maxLength={255}
                required
                autoFocus
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="workspace-description">描述</Label>
              <Input
                id="workspace-description"
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                maxLength={255}
              />
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setEditor(null)}
                disabled={saving}
              >
                取消
              </Button>
              <Button type="submit" disabled={saving || !name.trim()}>
                {saving ? "保存中…" : "保存"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>删除 Workspace？</DialogTitle>
            <DialogDescription>
              确定删除“{deleting?.name}”吗？此操作无法撤销。
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => setDeleting(null)}
              disabled={removing}
            >
              取消
            </Button>
            <Button
              type="button"
              variant="destructive"
              onClick={remove}
              disabled={removing}
            >
              {removing ? "删除中…" : "删除"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
