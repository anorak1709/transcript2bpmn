// Shared page pieces in the editorial style (design-system/transcript-to-bpmn/MASTER.md):
// eyebrow pill, large calm heading, sections that float in as you scroll, clay only for "needs you".
import { Check, Circle, Contrast, X } from "lucide-react"

import { Reveal } from "@/components/motion"
import { STATUS_LABEL } from "@/lib/format"
import type { Job } from "@/lib/types"
import { cn } from "@/lib/utils"

/** Page head: eyebrow (a back link or a word), the big heading, one line of facts, actions on the right. */
export function PageHeader({
  eyebrow,
  title,
  revision,
  actions,
  code,
}: {
  eyebrow?: React.ReactNode
  title: React.ReactNode
  revision?: React.ReactNode
  actions?: React.ReactNode
  code?: React.ReactNode // a second, quieter eyebrow: e.g. "Map v2"
}) {
  return (
    <Reveal as="header" className="mb-12">
      {(eyebrow || code) && (
        <div className="mb-6 flex flex-wrap items-center gap-2">
          {eyebrow && <span className="eyebrow [&_a]:inline-flex [&_a]:min-h-5 [&_a]:items-center">{eyebrow}</span>}
          {code && <span className="eyebrow tabular bg-transparent text-fg-subtle">{code}</span>}
        </div>
      )}
      <div className="flex flex-wrap items-end justify-between gap-x-10 gap-y-6">
        <h1 className="min-w-0 text-[clamp(2.25rem,5.5vw,4.25rem)] break-words">{title}</h1>
        {actions && <div className="flex flex-wrap items-center gap-2 pb-1.5">{actions}</div>}
      </div>
      {revision && <p className="tabular mt-4 text-fg-muted">{revision}</p>}
    </Reveal>
  )
}

/** A section: calm heading with an optional note on the right, grouped by space. Floats in on scroll. */
export function Section({
  title,
  aside,
  children,
  className,
  id,
}: {
  title: React.ReactNode
  aside?: React.ReactNode
  children: React.ReactNode
  className?: string
  id?: string
}) {
  return (
    <Reveal as="section" className={className} aria-labelledby={id}>
      <div className="mb-5 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 id={id} className="text-[1.4rem]">
          {title}
        </h2>
        {aside && <div className="text-sm text-fg-muted">{aside}</div>}
      </div>
      {children}
    </Reveal>
  )
}

/** Job status as a glyph + words (never colour alone). */
export function StatusMark({ job, expired }: { job: Job | null; expired?: boolean }) {
  const [Icon, text, extra] = expired
    ? [Circle, "Content expired", "text-fg-subtle"]
    : !job
      ? [Circle, "Not processed", "text-fg-subtle"]
      : job.status === "done"
        ? [Check, "Done", "text-sage"]
        : job.status === "failed"
          ? [X, "Failed", "text-signal"]
          : [Contrast, `${STATUS_LABEL[job.status]}…`, "text-fg"]
  return (
    <span className={cn("inline-flex items-center gap-1.5 text-sm font-medium whitespace-nowrap", extra)}>
      <Icon className="size-4 shrink-0" strokeWidth={2} aria-hidden />
      {text}
    </span>
  )
}

/** A source quote: the words, then who said it and when. */
export function SourceQuote({
  index,
  speaker,
  when,
  text,
}: {
  index: number
  speaker: string
  when?: string
  text: string
}) {
  return (
    <figure className="grid grid-cols-[1.75rem_1fr] gap-x-1">
      <span className="tabular pt-0.5 text-sm text-fg-subtle" aria-hidden>
        {index}
      </span>
      <div className="border-l-2 border-line-strong pl-3">
        <blockquote className="leading-relaxed">“{text}”</blockquote>
        <figcaption className="mt-1 text-sm text-fg-muted">
          {speaker}
          {when ? ` · ${when}` : ""}
        </figcaption>
      </div>
    </figure>
  )
}
