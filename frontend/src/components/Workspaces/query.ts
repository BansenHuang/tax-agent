import { WorkspacesService } from "@/client"

export const workspacesQuery = {
  queryKey: ["workspaces"],
  queryFn: async () =>
    (await WorkspacesService.readWorkspaces({ query: { skip: 0, limit: 100 } }))
      .data,
}
