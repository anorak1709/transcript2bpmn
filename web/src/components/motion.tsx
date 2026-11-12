// Motion pieces (MASTER: spring curve, scroll reveals, button-in-button arrows).
import { ArrowRight } from "lucide-react"
import { createElement, useCallback, useState } from "react"

import { cn } from "@/lib/utils"

const REDUCED = () => typeof matchMedia !== "undefined" && matchMedia("(prefers-reduced-motion: reduce)").matches

/** Fades a block up (and un-blurs it) once it scrolls into view. `delay` (ms) staggers siblings. */
export function Reveal({
  as = "div",
  delay = 0,
  className,
  children,
  ...rest
}: {
  as?: "div" | "section" | "li" | "header" | "article" | "nav" | "ul" | "ol"
  delay?: number
  className?: string
  children?: React.ReactNode
} & Omit<React.HTMLAttributes<HTMLElement>, "children" | "className">) {
  const [shown, setShown] = useState(false)
  // A callback ref: the observer is wired when the element mounts and torn down when it leaves.
  const attach = useCallback((el: HTMLElement | null) => {
    if (!el) return
    if (REDUCED() || typeof IntersectionObserver === "undefined") {
      setShown(true)
      return
    }
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setShown(true)
          io.disconnect()
        }
      },
      { threshold: 0.08, rootMargin: "0px 0px -6% 0px" },
    )
    io.observe(el)
    return () => io.disconnect()
  }, [])
  return createElement(
    as,
    {
      ref: attach,
      className: cn("reveal", shown && "is-in", className),
      style: delay ? ({ "--reveal-delay": `${delay}ms` } as React.CSSProperties) : undefined,
      ...rest,
    },
    children,
  )
}

/** The trailing arrow of a pill button, in its own little disc. Needs a `group/button` ancestor. */
export function ArrowBubble({ className }: { className?: string }) {
  return (
    <span
      aria-hidden
      className={cn(
        "ml-1.5 -mr-2 inline-flex size-7 shrink-0 items-center justify-center rounded-full bg-current/10 transition-transform duration-500 ease-spring group-hover/button:translate-x-0.5 group-hover/button:-translate-y-px group-hover/button:scale-105",
        className,
      )}
    >
      <ArrowRight className="size-3.5" />
    </span>
  )
}
