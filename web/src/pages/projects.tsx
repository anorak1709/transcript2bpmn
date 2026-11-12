import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { ArrowRight, Check } from "lucide-react"
import { useState } from "react"
import { Link, useNavigate } from "react-router"
import { toast } from "sonner"

import { Page } from "@/components/app-shell"
import { PageHeader } from "@/components/dossier"
import { ArrowBubble, Reveal } from "@/components/motion"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { api } from "@/lib/api"
import { countOf, formatDay } from "@/lib/format"
import { cn } from "@/lib/utils"

function NewProjectDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (v: boolean) => void }) {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const [name, setName] = useState("")
  const [retention, setRetention] = useState("")
  const create = useMutation({
    mutationFn: () => api.createProject(name.trim(), retention ? Number(retention) : null),
    onSuccess: (p) => {
      qc.invalidateQueries({ queryKey: ["projects"] })
      onOpenChange(false)
      setName("")
      setRetention("")
      navigate(`/projects/${p.id}`)
    },
    onError: (e) => toast.error(String(e.message)),
  })
  const retentionInvalid = retention !== "" && !(Number.isInteger(Number(retention)) && Number(retention) >= 1)

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button>New process</Button>
      </DialogTrigger>
      <DialogContent className="bg-surface">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (name.trim() && !retentionInvalid) create.mutate()
          }}
          className="space-y-6"
        >
          <DialogHeader>
            <DialogTitle className="text-2xl">Open a new process file</DialogTitle>
            <DialogDescription className="text-fg-muted">
              One file per process. Every meeting about it is merged into a single map.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            <label htmlFor="project-name" className="label block">
              Process name
            </label>
            <Input
              id="project-name"
              placeholder="e.g. Supplier invoice approval"
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={255}
              required
              autoFocus
            />
          </div>
          <div className="space-y-2">
            <label htmlFor="project-retention" className="label block">
              Delete meeting content after
            </label>
            <div className="flex items-center gap-2">
              <Input
                id="project-retention"
                inputMode="numeric"
                placeholder="Keep"
                className="tabular w-28"
                value={retention}
                onChange={(e) => setRetention(e.target.value.replace(/[^\d]/g, ""))}
                aria-invalid={retentionInvalid}
                aria-describedby="retention-help"
              />
              <span className="text-sm text-fg-muted">days</span>
            </div>
            <p id="retention-help" className="text-sm text-fg-muted">
              Recordings and transcript text are deleted after this many days. Maps are kept.
            </p>
          </div>
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={!name.trim() || retentionInvalid || create.isPending}>
              {create.isPending ? "Opening…" : "Open file"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

/** The index of processes: a table of contents, not a grid of cards. */
export function Projects() {
  const [creating, setCreating] = useState(false)
  const { data, isPending, error } = useQuery({ queryKey: ["projects"], queryFn: api.projects })

  return (
    <Page>
      <PageHeader
        title="Processes"
        revision={data ? countOf(data.length, "process", "processes") : undefined}
        actions={<NewProjectDialog open={creating} onOpenChange={setCreating} />}
      />
      {isPending ? (
        <div className="space-y-3" aria-busy>
          {Array.from({ length: 3 }, (_, i) => (
            <Skeleton key={i} className="h-24 rounded-3xl bg-surface" />
          ))}
        </div>
      ) : error ? (
        <p role="alert" className="text-signal">
          Couldn't load the index: {error.message}
        </p>
      ) : data.length === 0 ? (
        <Reveal className="bezel max-w-xl">
          <div className="bezel-core p-7 sm:p-9">
            <h2 className="text-[2rem]">No processes yet</h2>
            <p className="mt-3 text-fg-muted">
              Create a process, then add a meeting transcript or recording. The map is drafted from what was said, and
              every step keeps a link to the words behind it.
            </p>
            <Button className="mt-7" onClick={() => setCreating(true)}>
              Create the first process
              <ArrowBubble />
            </Button>
          </div>
        </Reveal>
      ) : (
        <ul className="space-y-3">
          {data.map((p, i) => {
            const needs = p.open_conflicts + p.open_policy_differences + p.open_gaps
            return (
              <Reveal as="li" key={p.id} delay={Math.min(i, 6) * 60}>
                <Link
                  to={`/projects/${p.id}`}
                  className="group/button transition-quiet flex items-center gap-4 rounded-3xl bg-raised px-5 py-5 shadow-soft ring-1 ring-fg/[0.05] hover:-translate-y-0.5 hover:shadow-float sm:gap-6 sm:px-7"
                >
                  <span className="min-w-0 flex-1">
                    <span className="block text-[1.35rem] leading-tight font-semibold tracking-tight break-words">
                      {p.name}
                    </span>
                    <span className="tabular mt-1.5 block text-fg-muted">
                      {countOf(p.transcripts.filter((t) => t.purpose === "meeting").length, "meeting")}
                      {p.revised_at ? ` · revised ${formatDay(p.revised_at)}` : " · no map yet"}
                      {p.map_version ? ` · map v${p.map_version}` : ""}
                    </span>
                  </span>
                  {needs > 0 ? (
                    <span className="hidden items-center gap-2 rounded-full bg-signal-tint px-3 py-1.5 text-sm font-medium whitespace-nowrap text-signal sm:inline-flex">
                      <span className="inline-block size-2 rounded-full bg-signal" aria-hidden />
                      {needs} need{needs === 1 ? "s" : ""} you
                    </span>
                  ) : p.merged_map_id ? (
                    <span className="hidden items-center gap-1.5 rounded-full bg-sage-tint px-3 py-1.5 text-sm font-medium whitespace-nowrap text-sage sm:inline-flex">
                      <Check className="size-4" strokeWidth={2} aria-hidden />
                      All settled
                    </span>
                  ) : null}
                  <span
                    className={cn(
                      "relative inline-flex size-10 shrink-0 items-center justify-center rounded-full transition-transform duration-500 ease-spring group-hover/button:translate-x-0.5 group-hover/button:scale-105",
                      needs > 0 ? "bg-signal text-white" : "bg-fg/[0.05] text-fg",
                    )}
                    aria-hidden
                  >
                    <ArrowRight className="size-4" />
                  </span>
                  {needs > 0 && (
                    <span className="sr-only">
                      {needs} need{needs === 1 ? "s" : ""} you
                    </span>
                  )}
                </Link>
              </Reveal>
            )
          })}
        </ul>
      )}
    </Page>
  )
}
