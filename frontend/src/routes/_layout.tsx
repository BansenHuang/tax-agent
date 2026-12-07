import { createFileRoute, Link, Outlet, redirect } from "@tanstack/react-router"

import { Footer } from "@/components/Common/Footer"
import AppSidebar from "@/components/Sidebar/AppSidebar"
import { SidebarInset, SidebarProvider, SidebarTrigger } from "@/components/ui/sidebar"
import { isLoggedIn } from "@/hooks/useAuth"

export const Route = createFileRoute("/_layout")({
  component: Layout,
  beforeLoad: async () => {
    if (!isLoggedIn()) throw redirect({ to: "/login" })
  },
})

function Layout() {
  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset className="consult-shell">
        <header className="consult-topbar sticky top-0 z-10 flex h-16 shrink-0 items-center gap-3 border-b bg-background px-5 md:px-8">
          <SidebarTrigger className="-ml-1 text-muted-foreground" />
          <span className="h-5 border-l" />
          <Link to="/" className="text-sm font-semibold">工作台</Link>
          <Link to="/workspaces" className="text-sm text-muted-foreground hover:text-primary">项目管理</Link>
          <span className="ml-auto hidden text-xs tracking-wide text-muted-foreground sm:inline">CROSS-BORDER TAX INTELLIGENCE</span>
        </header>
        <main className="flex-1 p-5 md:p-8 lg:p-10">
          <div className="mx-auto max-w-[1440px]"><Outlet /></div>
        </main>
        <Footer />
      </SidebarInset>
    </SidebarProvider>
  )
}
