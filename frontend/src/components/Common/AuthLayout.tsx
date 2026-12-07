import { Appearance } from "@/components/Common/Appearance"
import { Logo } from "@/components/Common/Logo"
import { Footer } from "./Footer"

interface AuthLayoutProps {
  children: React.ReactNode
}

export function AuthLayout({ children }: AuthLayoutProps) {
  return (
    <div className="grid min-h-svh lg:grid-cols-2">
      <div className="consult-auth-brand relative hidden overflow-hidden border-r bg-muted lg:flex lg:items-center lg:justify-center">
        <div className="relative z-10 max-w-lg px-12">
          <Logo variant="full" asLink={false} />
          <p className="consult-kicker mt-12">Evidence-led tax advisory</p>
          <h2 className="consult-display mt-4">从企业事实<br />到税务决策</h2>
          <p className="mt-5 leading-8 text-muted-foreground">集团画像 · 法律证据 · 判例研究 · 风险诊断</p>
        </div>
      </div>
      <div className="flex flex-col gap-4 p-6 md:p-10">
        <div className="flex justify-end">
          <Appearance />
        </div>
        <div className="flex flex-1 items-center justify-center">
          <div className="w-full max-w-xs">{children}</div>
        </div>
        <Footer />
      </div>
    </div>
  )
}
