import { Link } from "@tanstack/react-router"
import { cn } from "@/lib/utils"

interface LogoProps {
  variant?: "full" | "icon" | "responsive"
  className?: string
  asLink?: boolean
}

export function Logo({ variant = "full", className, asLink = true }: LogoProps) {
  const content = (
    <span className={cn("inline-flex items-center gap-2.5 whitespace-nowrap", className)}>
      <svg aria-hidden="true" viewBox="0 0 32 32" className="size-7 shrink-0 text-primary">
        <path fill="currentColor" d="M4 25 15 5h6L10 25Zm10 0L25 5h3L17 25Z" />
      </svg>
      {variant !== "icon" && <span className={cn("text-xl font-bold tracking-tight", variant === "responsive" && "group-data-[collapsible=icon]:hidden")}>Tax Agent</span>}
    </span>
  )
  return asLink ? <Link to="/" aria-label="Tax Agent 首页">{content}</Link> : content
}
