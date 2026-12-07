import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Download, FileText, Upload } from "lucide-react"
import { type FormEvent, useState } from "react"

import { type WorkspaceInputPublic, WorkspaceInputsService } from "@/client"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

const MAX_FILE_BYTES = 10 * 1024 * 1024

export function WorkspaceInputs({ workspaceId }: { workspaceId: string }) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [text, setText] = useState("")
  const [file, setFile] = useState<File | null>(null)
  const [savingText, setSavingText] = useState(false)
  const [savingFile, setSavingFile] = useState(false)
  const [showArchived, setShowArchived] = useState(false)
  const { data, isPending, isError } = useQuery({
    queryKey: ["workspace-inputs", workspaceId, showArchived],
    queryFn: async () =>
      (
        await WorkspaceInputsService.inputsReadInputs({
          path: { workspace_id: workspaceId },
          query: { include_archived: showArchived },
        })
      ).data,
  })

  const refresh = () =>
    Promise.all([
      queryClient.invalidateQueries({
        queryKey: ["workspace-inputs", workspaceId],
      }),
      queryClient.invalidateQueries({
        queryKey: ["group-portrait", workspaceId],
      }),
      queryClient.invalidateQueries({ queryKey: ["analyses", workspaceId] }),
      queryClient.invalidateQueries({ queryKey: ["workspace-flow", workspaceId] }),
    ])

  const saveText = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!text.trim()) return
    setSavingText(true)
    try {
      await WorkspaceInputsService.inputsCreateTextInput({
        path: { workspace_id: workspaceId },
        body: { content: text.trim() },
      })
      setText("")
      await refresh()
      showSuccessToast("文字资料已保存")
    } catch (error) {
      handleError.call(showErrorToast, error as Error)
    } finally {
      setSavingText(false)
    }
  }

  const uploadFile = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!file) return
    if (file.size === 0 || file.size > MAX_FILE_BYTES) {
      showErrorToast("文件大小须在 1 字节到 10 MB 之间")
      return
    }
    setSavingFile(true)
    try {
      await WorkspaceInputsService.inputsCreateFileInput({
        path: { workspace_id: workspaceId },
        body: { file },
      })
      setFile(null)
      const input = document.getElementById(
        "workspace-file",
      ) as HTMLInputElement | null
      if (input) input.value = ""
      await refresh()
      showSuccessToast("文件已上传")
    } catch (error) {
      handleError.call(showErrorToast, error as Error)
    } finally {
      setSavingFile(false)
    }
  }

  const downloadFile = async (item: WorkspaceInputPublic) => {
    try {
      const response = await WorkspaceInputsService.inputsDownloadFileInput({
        path: { workspace_id: workspaceId, input_id: item.id },
        responseType: "blob",
      })
      const url = URL.createObjectURL(response.data as Blob)
      const link = document.createElement("a")
      link.href = url
      link.download = item.filename ?? "download"
      document.body.append(link)
      link.click()
      link.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (error) {
      handleError.call(showErrorToast, error as Error)
    }
  }

  const archiveInput = async (item: WorkspaceInputPublic) => {
    if (
      !window.confirm(
        "归档后，这份资料将退出当前分析；原件和历史来源会保留。确定继续？",
      )
    )
      return
    try {
      await WorkspaceInputsService.inputsArchiveInput({
        path: { workspace_id: workspaceId, input_id: item.id },
      })
      await refresh()
      showSuccessToast("资料已归档，依赖结果需要重新核对")
    } catch (error) {
      handleError.call(showErrorToast, error as Error)
    }
  }

  return (
    <section className="consult-materials space-y-6">
      <div><p className="consult-kicker">Source materials / 01</p><h2 className="mt-2 text-xl font-semibold">输入资料</h2></div>
      <form onSubmit={saveText} className="space-y-3">
        <label htmlFor="workspace-text" className="text-sm font-medium">
          文字输入
        </label>
        <textarea
          id="workspace-text"
          className="min-h-28 w-full rounded-md border bg-background p-3 text-sm"
          placeholder="输入集团或交易资料…"
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <Button type="submit" disabled={!text.trim() || savingText}>
          {savingText ? "保存中…" : "保存文字"}
        </Button>
      </form>
      <form onSubmit={uploadFile} className="space-y-3">
        <label htmlFor="workspace-file" className="text-sm font-medium">
          上传文件（最大 10 MB）
        </label>
        <Input
          id="workspace-file"
          type="file"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
        />
        <Button type="submit" variant="outline" disabled={!file || savingFile}>
          <Upload /> {savingFile ? "上传中…" : "上传文件"}
        </Button>
      </form>
      <div className="space-y-3">
        <h3 className="font-medium">已保存资料</h3>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={showArchived}
            onChange={(event) => setShowArchived(event.target.checked)}
          />
          查看归档资料
        </label>
        {isPending && <p className="text-sm text-muted-foreground">加载中…</p>}
        {isError && (
          <p role="alert" className="text-sm text-destructive">
            加载资料失败
          </p>
        )}
        {data?.data.length === 0 && (
          <p className="text-sm text-muted-foreground">暂无资料</p>
        )}
        {data?.data.map((item) => (
          <div key={item.id} className="rounded-lg border p-4">
            <p className="mb-2 text-xs text-muted-foreground">
              资料 {item.id.slice(0, 8)}
              {item.active ? "" : " · 已归档"}
            </p>
            {item.kind === "text" ? (
              <p className="whitespace-pre-wrap text-sm">{item.content}</p>
            ) : (
              <div className="flex items-center justify-between gap-3">
                <span className="flex min-w-0 items-center gap-2 text-sm">
                  <FileText className="size-4 shrink-0" />
                  <span className="truncate">{item.filename}</span>
                </span>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => downloadFile(item)}
                >
                  <Download /> 下载
                </Button>
              </div>
            )}
            {item.active && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => archiveInput(item)}
              >
                归档资料
              </Button>
            )}
          </div>
        ))}
      </div>
    </section>
  )
}
