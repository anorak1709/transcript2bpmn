import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Check, KeyRound, LogOut } from "lucide-react"
import { useEffect, useState } from "react"
import { NavLink, Outlet } from "react-router"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { api, setApiKey } from "@/lib/api"
import { cn } from "@/lib/utils"

const NAV = [
  { to: "/projects", label: "Processes" },
  { to: "/settings", label: "Settings" },
]

function signOut() {
  // End the session on the server too (an integration key stays valid).
  void api
    .logout()
    .catch(() => undefined)
    .finally(() => setApiKey(null))
}

/** Floating pill navigation (MASTER: the "island"). On phones it folds into a menu button that
 *  morphs into a cross and opens a full-screen, staggered menu. */
export function AppShell() {
  const qc = useQueryClient()
  const me = useQuery({ queryKey: ["me"], queryFn: api.me, staleTime: 60_000 })
  const [menu, setMenu] = useState(false)

  // Close the phone menu on Escape; keep the page from scrolling behind it. Links close it on click.
  useEffect(() => {
    if (!menu) return
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setMenu(false)
    document.addEventListener("keydown", onKey)
    const prev = document.body.style.overflow
    document.body.style.overflow = "hidden"
    return () => {
      document.removeEventListener("keydown", onKey)
      document.body.style.overflow = prev
    }
  }, [menu])

  const linkClass = ({ isActive }: { isActive: boolean }) =>
    cn(
      "transition-quiet inline-flex h-9 items-center rounded-full px-4 text-[0.95rem] font-medium",
      isActive ? "bg-fg text-bg" : "text-fg-muted hover:bg-fg/[0.06] hover:text-fg",
    )

  return (
    <div className="flex min-h-svh flex-col bg-bg">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-4 focus:z-50 focus:rounded-full focus:bg-raised focus:px-4 focus:py-2 focus:shadow-float"
      >
        Skip to content
      </a>

      <header className="pointer-events-none sticky top-0 z-30 px-4 pt-4">
        <div className="pointer-events-auto mx-auto flex h-12 w-max max-w-full items-center gap-1 rounded-full border border-fg/[0.08] bg-raised/75 p-1.5 pl-4 shadow-float backdrop-blur-xl">
          <NavLink
            to="/projects"
            className="mr-2 inline-flex min-h-9 shrink-0 items-center text-[1.05rem] font-semibold tracking-[-0.02em]"
          >
            <span className="sm:hidden" aria-hidden>
              T2B
            </span>
            <span className="sr-only sm:hidden">Transcript to BPMN</span>
            <span className="hidden sm:inline">
              Transcript <span className="text-fg-subtle">to</span> BPMN
            </span>
          </NavLink>

          <nav aria-label="Main" className="hidden items-center gap-1 sm:flex">
            {NAV.map(({ to, label }) => (
              <NavLink key={to} to={to} className={linkClass}>
                {label}
              </NavLink>
            ))}
          </nav>

          {me.data?.sandbox && (
            <span
              role="status"
              className="ml-1 hidden rounded-full bg-sage-tint px-2.5 py-1 text-xs font-medium whitespace-nowrap text-sage sm:inline"
              title="A demo copy: AI is switched off and it's deleted within a day."
            >
              Demo
            </span>
          )}

          <div className="ml-1 hidden sm:block">
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="ghost" size="sm" className="text-fg-muted" aria-label="Signed in: account menu">
                  <KeyRound aria-hidden />
                  <span className="max-w-44 truncate">{me.data?.email ?? "Account"}</span>
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="min-w-64">
                <DropdownMenuLabel className="font-normal text-fg-muted">
                  {me.data?.email ? `Signed in as ${me.data.email}` : "Signed in with an API key"}
                  {me.data && <span className="block text-fg">{me.data.workspace.name}</span>}
                  {me.data?.sandbox && (
                    <span className="mt-1 block text-xs">
                      Demo sandbox: explore, settle points, edit and export. AI is off; this copy is deleted within a
                      day.
                    </span>
                  )}
                </DropdownMenuLabel>
                {(me.data?.workspaces.length ?? 0) > 1 && (
                  <>
                    <DropdownMenuSeparator />
                    <DropdownMenuLabel className="label font-normal">Switch workspace</DropdownMenuLabel>
                    {me.data!.workspaces.map((w) => (
                      <DropdownMenuItem
                        key={w.id}
                        disabled={w.id === me.data!.workspace.id}
                        onSelect={() =>
                          api.switchWorkspace(w.id).then(
                            (s) => {
                              qc.clear()
                              setApiKey(s.key)
                            },
                            (e: Error) => toast.error(e.message),
                          )
                        }
                      >
                        {w.id === me.data!.workspace.id ? <Check aria-hidden /> : <span className="size-4" />} {w.name}
                      </DropdownMenuItem>
                    ))}
                  </>
                )}
                <DropdownMenuSeparator />
                <DropdownMenuItem onSelect={signOut}>
                  <LogOut aria-hidden /> Sign out of this browser
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>

          {/* Phones: the menu button. Two bars that rotate into a cross. */}
          <button
            type="button"
            className="relative ml-1 inline-flex size-9 items-center justify-center rounded-full hover:bg-fg/[0.06] sm:hidden"
            aria-expanded={menu}
            aria-controls="phone-menu"
            aria-label={menu ? "Close menu" : "Open menu"}
            onClick={() => setMenu((m) => !m)}
          >
            <span
              aria-hidden
              className={cn(
                "absolute h-[1.5px] w-5 rounded-full bg-fg transition-transform duration-500 ease-spring",
                menu ? "rotate-45" : "-translate-y-[3.5px]",
              )}
            />
            <span
              aria-hidden
              className={cn(
                "absolute h-[1.5px] w-5 rounded-full bg-fg transition-transform duration-500 ease-spring",
                menu ? "-rotate-45" : "translate-y-[3.5px]",
              )}
            />
          </button>
        </div>
      </header>

      {/* Phone menu: a full-screen glass overlay; links slide up one after another. */}
      <div
        id="phone-menu"
        aria-hidden={!menu}
        className={cn(
          "fixed inset-0 z-20 flex flex-col justify-end bg-bg/85 px-6 pt-24 pb-10 backdrop-blur-3xl transition-opacity duration-500 ease-spring sm:hidden",
          menu ? "opacity-100" : "pointer-events-none opacity-0",
        )}
      >
        <nav aria-label="Main" className="flex flex-col gap-2">
          {NAV.map(({ to, label }, i) => (
            <NavLink
              key={to}
              to={to}
              tabIndex={menu ? 0 : -1}
              onClick={() => setMenu(false)}
              style={{ transitionDelay: menu ? `${100 + i * 60}ms` : "0ms" }}
              className={({ isActive }) =>
                cn(
                  "text-[2.5rem] leading-tight font-semibold tracking-[-0.03em] transition-[transform,opacity] duration-700 ease-spring",
                  menu ? "translate-y-0 opacity-100" : "translate-y-12 opacity-0",
                  isActive ? "text-fg" : "text-fg-muted",
                )
              }
            >
              {label}
            </NavLink>
          ))}
        </nav>
        <div
          style={{ transitionDelay: menu ? "260ms" : "0ms" }}
          className={cn(
            "mt-10 border-t border-line pt-5 text-sm text-fg-muted transition-[transform,opacity] duration-700 ease-spring",
            menu ? "translate-y-0 opacity-100" : "translate-y-12 opacity-0",
          )}
        >
          <p className="truncate">{me.data?.email ?? "Signed in with an API key"}</p>
          {me.data && <p className="text-fg">{me.data.workspace.name}</p>}
          {me.data?.sandbox && <p className="mt-1 text-sage">Demo sandbox · AI is off · deleted within a day</p>}
          <Button variant="outline" size="sm" className="mt-4" tabIndex={menu ? 0 : -1} onClick={signOut}>
            <LogOut aria-hidden /> Sign out
          </Button>
        </div>
      </div>

      <main id="main" className="flex-1">
        <Outlet />
      </main>
    </div>
  )
}

export function Page({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <div className={cn("mx-auto w-full max-w-[1120px] px-4 pt-12 pb-28 sm:px-8 sm:pt-16", className)}>{children}</div>
  )
}
