import { AxiosError } from "axios"

function extractErrorMessage(err: Error): string {
  if (err instanceof AxiosError) {
    const errDetail = (err.response?.data as any)?.detail
    if (errDetail?.status === "pending" && Array.isArray(errDetail.missing)) {
      const names: Record<string, string> = {
        group_portrait: "集团画像",
        law: "税法与协定分析",
        pillar_two: "Pillar Two 计算",
        case: "判例分析",
        risk: "风险诊断",
        scenario: "敏感性分析",
      }
      return `请先完成并确认：${errDetail.missing.map((item: string) => names[item] ?? item).join("、")}`
    }
    if (errDetail?.status === "stale") {
      return "上游结果已过期，请重新生成并确认后再继续"
    }
    if (Array.isArray(errDetail) && errDetail.length > 0) {
      return errDetail[0].msg
    }
    if (typeof errDetail === "string") {
      return errDetail
    }
    return err.message
  }
  return "Something went wrong."
}

export const handleError = function (this: (msg: string) => void, err: Error) {
  const errorMessage = extractErrorMessage(err)
  this(errorMessage)
}

export const getInitials = (name: string): string => {
  return name
    .split(" ")
    .slice(0, 2)
    .map((word) => word[0])
    .join("")
    .toUpperCase()
}
