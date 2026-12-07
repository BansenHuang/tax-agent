import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { ArrowRight, BookOpen, FileText, GitBranch, Scale, ShieldAlert, ListChecks, Calculator } from "lucide-react"
import { workspacesQuery } from "@/components/Workspaces/query"
import useAuth from "@/hooks/useAuth"

export const Route = createFileRoute("/_layout/")({
  component: Dashboard,
  head: () => ({ meta: [{ title: "工作台 · Tax Agent" }] }),
})

const capabilities = [
  { icon: GitBranch, title: "集团画像", detail: "识别股权、经营职能与跨境交易关系" },
  { icon: Scale, title: "税法与协定", detail: "匹配法规、适用条件及原文证据" },
  { icon: BookOpen, title: "判例研究", detail: "比较裁判逻辑与企业事实" },
  { icon: ShieldAlert, title: "风险诊断", detail: "识别风险来源、影响及待核验事项" },
  { icon: Calculator, title: "Pillar Two", detail: "2026 年简化全球最低税测算" },
  { icon: ListChecks, title: "决策方案", detail: "形成可供专业人员审核的建议草稿" },
]

function Dashboard() {
  const { user: currentUser } = useAuth()
  const { data, isPending, isError } = useQuery(workspacesQuery)
  return (
    <div className="consult-home space-y-10">
      <section className="consult-hero relative overflow-hidden">
        <svg aria-hidden="true" viewBox="0 0 600 350" className="pointer-events-none absolute right-0 top-0 h-full w-[48%] opacity-70" preserveAspectRatio="xMidYMid slice">
          <g fill="none" stroke="currentColor" strokeWidth="0.7">
            {Array.from({ length: 18 }, (_, i) => <path key={i} d={`M ${120 + i * 28} 350 L ${340 + i * 11} 0`} />)}
            {Array.from({ length: 10 }, (_, i) => <path key={i} d={`M 0 ${350 - i * 39} L 600 ${230 - i * 29}`} />)}
          </g>
        </svg>
        <div className="relative z-10 max-w-2xl">
          <p className="consult-kicker">Tax Agent / Cross-border intelligence</p>
          <h1 className="consult-display mt-5">跨境税务<br className="sm:hidden" />智能分析平台</h1>
          <p className="mt-4 max-w-lg text-base leading-8 text-muted-foreground">从企业事实出发，连接法律依据、司法判例与风险判断，为跨境经营提供可追溯的税务决策支持。</p>
          <Link to="/workspaces" className="consult-primary mt-7 inline-flex items-center gap-3">进入项目工作区 <ArrowRight className="size-4" /></Link>
        </div>
      </section>
      <section className="grid gap-7 lg:grid-cols-[1.5fr_1fr]">
        <div className="min-w-0">
          <div className="consult-section-head">
            <div><p className="consult-kicker">01 / Engagements</p><h2>我的分析项目</h2></div>
            <Link to="/workspaces" className="consult-text-link">全部项目 <ArrowRight className="size-4" /></Link>
          </div>
          <div className="consult-metric-strip">
            <div><p>项目总数</p><strong>{isPending || isError ? "—" : (data?.count ?? 0)}</strong></div>
            <div><p>分析方法</p><strong className="!text-xl">证据驱动</strong></div>
            <div><p>审核机制</p><strong className="!text-xl">人工确认</strong></div>
          </div>
          {isPending && <p className="py-5 text-sm text-muted-foreground">加载项目中…</p>}
          {isError && <p role="alert" className="py-5 text-sm text-destructive">暂时无法读取项目，请稍后重试。</p>}
          {data?.data.length === 0 && <div className="consult-empty"><FileText className="size-7 text-primary" /><p className="font-medium">开始你的第一个税务分析项目</p><p className="text-sm text-muted-foreground">在左侧创建 Workspace，上传企业原始资料。</p></div>}
          <div className="divide-y">
            {data?.data.slice(0, 6).map((workspace) => (
              <Link key={workspace.id} to="/workspaces/$workspaceId" params={{ workspaceId: workspace.id }} className="consult-project-row">
                <div className="consult-project-icon"><FileText className="size-5" /></div>
                <div className="min-w-0 flex-1"><p className="truncate font-semibold">{workspace.name}</p><p className="mt-1 truncate text-sm text-muted-foreground">{workspace.description || "跨境税务分析项目"}</p></div>
                <ArrowRight className="size-4 shrink-0 text-primary" />
              </Link>
            ))}
          </div>
        </div>
        <div className="min-w-0">
          <div className="consult-section-head"><div><p className="consult-kicker">02 / Methodology</p><h2>核心分析能力</h2></div></div>
          <div className="divide-y border-t">
            {capabilities.map(({ icon: Icon, title, detail }) => <div key={title} className="flex items-start gap-4 py-4"><Icon className="mt-1 size-5 shrink-0 text-primary" /><div><p className="font-semibold">{title}</p><p className="mt-1 text-sm leading-6 text-muted-foreground">{detail}</p></div></div>)}
          </div>
        </div>
      </section>
      <div className="flex flex-wrap justify-between gap-2 border-t pt-4 text-xs text-muted-foreground"><span>Hi, {currentUser?.full_name || currentUser?.email}</span><span>分析结果需经专业人员复核 · Evidence-led analysis</span></div>
    </div>
  )
}
