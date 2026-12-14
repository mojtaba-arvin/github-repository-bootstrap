import { createFileRoute } from '@tanstack/react-router'
import { ArrowUpRight, Moon, Sun } from 'lucide-react'

import { DiagramPlayer } from '@/components/diagram-player'
import { REPO_URL } from '@/lib/diagram/scenes'
import { useTheme } from '@/lib/theme'

export const Route = createFileRoute('/')({
  component: Home,
})

const principles = [
  {
    title: 'State in the repository',
    body: 'One open Issue with a strict contract holds the snapshot. No manager, no database, no external service.',
  },
  {
    title: 'One canonical writer',
    body: 'An event-driven workflow owns the write path. Agents crash, lose context and run concurrently — so they only read.',
  },
  {
    title: 'Concurrency for free',
    body: 'A single queue for the writer, full rebuilds on every refresh, atomic create-ref claims.',
  },
  {
    title: 'Fail closed',
    body: 'Ambiguous and unknown states stop instead of guessing. Absence is never proof.',
  },
]

function ThemeToggle() {
  const { theme, toggle } = useTheme()
  const label =
    theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'
  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={label}
      title={label}
      className="inline-flex size-9 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none motion-reduce:transition-none"
    >
      {theme === 'dark' ? (
        <Sun className="size-4" />
      ) : (
        <Moon className="size-4" />
      )}
    </button>
  )
}

function Home() {
  return (
    <div className="min-h-screen">
      <header className="mx-auto flex max-w-content items-center justify-between px-6 py-6">
        <a
          href={import.meta.env.BASE_URL}
          className="flex items-center gap-2.5 font-mono text-sm font-medium"
        >
          <span className="size-2.5 rounded-full bg-brand" aria-hidden />
          repository bootstrap
        </a>
        <div className="flex items-center gap-3">
          <a
            href={REPO_URL}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 font-mono text-sm text-muted-foreground transition-colors hover:text-foreground"
          >
            GitHub
            <ArrowUpRight className="size-4" />
          </a>
          <ThemeToggle />
        </div>
      </header>

      <main className="mx-auto max-w-content px-6">
        <section className="pt-10 pb-14 md:pt-20 md:pb-20">
          <p className="font-mono text-sm text-brand">
            — github-repository-bootstrap
          </p>
          <h1 className="mt-5 max-w-4xl text-4xl font-semibold tracking-tight text-balance md:text-6xl md:leading-[1.05]">
            A recovery contract for agents, without a new control plane.
          </h1>
          <p className="mt-6 max-w-2xl text-lg leading-relaxed text-muted-foreground text-pretty">
            Bootstrap keeps agent state inside the repository itself. One open
            Issue, one workflow that owns the write path, and agents that only
            read. The repository never loses control.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-3">
            <a
              href={REPO_URL}
              target="_blank"
              rel="noreferrer"
              className="inline-flex h-10 items-center gap-2 rounded-md bg-primary px-5 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90"
            >
              View on GitHub
              <ArrowUpRight className="size-4" />
            </a>
            <a
              href="#diagram"
              className="inline-flex h-10 items-center rounded-md border px-5 text-sm font-medium transition-colors hover:bg-muted"
            >
              Watch the diagram
            </a>
          </div>
        </section>

        <section id="diagram" className="scroll-mt-8 border-t pt-12 pb-20">
          <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
            <h2 className="text-2xl font-semibold tracking-tight">
              Pending Work lifecycle for agents
            </h2>
            <p className="max-w-sm text-sm text-muted-foreground">
              See how agents discover, claim, resume, and hand off repository-owned work.
              Click a step to inspect it or export the diagram as a GIF.
            </p>
          </div>
          <DiagramPlayer />
        </section>

        <section className="border-t py-16">
          <div className="grid gap-px overflow-hidden rounded-xl border bg-border sm:grid-cols-2 lg:grid-cols-4">
            {principles.map((p, i) => (
              <div key={p.title} className="bg-card p-6">
                <div className="font-mono text-xs text-brand">0{i + 1}</div>
                <h3 className="mt-3 font-semibold">{p.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
                  {p.body}
                </p>
              </div>
            ))}
          </div>
        </section>
      </main>

      <footer className="mx-auto flex max-w-content flex-wrap items-center justify-between gap-4 border-t px-6 py-8 font-mono text-xs text-muted-foreground">
        <span>The agent is no longer amnesiac.</span>
        <a
          href={REPO_URL}
          target="_blank"
          rel="noreferrer"
          className="hover:text-foreground"
        >
          github.com/mojtaba-arvin/github-repository-bootstrap
        </a>
      </footer>
    </div>
  )
}
