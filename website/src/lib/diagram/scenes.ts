export interface Scene {
  id: string
  kicker: string
  headline: string
  duration: number
  /** The original thread post, verbatim, shown next to the diagram. */
  post: string[]
}

export const REPO_URL =
  'https://github.com/mojtaba-arvin/github-repository-bootstrap'

export const scenes: Scene[] = [
  {
    id: 'control-plane',
    kicker: 'the usual path',
    headline: 'Every new control plane trades away repository ownership.',
    duration: 5.5,
    post: [
      'Most solutions for managing agent work create a new control plane.',
      'Agent Manager. State Server. External queue.',
      'All of them trade away the same thing: repository ownership.',
    ],
  },
  {
    id: 'in-repo',
    kicker: 'bootstrap',
    headline: 'State lives inside the repository itself.',
    duration: 6,
    post: [
      'Bootstrap rejects that path.',
      'State lives inside the repository itself. No manager. No database. No external service.',
      'One open Issue with a strict contract. One event-driven workflow that owns the write path.',
    ],
  },
  {
    id: 'one-writer',
    kicker: 'the write path',
    headline: 'One canonical writer. The agent only reads.',
    duration: 6,
    post: [
      'The agent does not build the snapshot.',
      'Agents are unreliable. They crash. They lose context. They run concurrently.',
      'So the only writer is the destination workflow. The agent only reads.',
      'One canonical writer. Zero competing writers.',
    ],
  },
  {
    id: 'concurrency',
    kicker: 'concurrency',
    headline: 'Concurrency without extra infrastructure.',
    duration: 7,
    post: [
      'The same model solves concurrency without extra infrastructure:',
      '• a single queue for the writer\n• every refresh rebuilds state from scratch\n• claims use GitHub’s atomic create-ref\n• ambiguous and unknown fail closed instead of guessing',
      'Absence is never proof.',
    ],
  },
  {
    id: 'result',
    kicker: 'result',
    headline: 'A real recovery contract, without a new control plane.',
    duration: 6.5,
    post: [
      'The agent is no longer amnesiac. The repository never loses control.',
      'A real recovery contract — without a new control plane.',
    ],
  },
]

export const totalDuration = scenes.reduce((s, x) => s + x.duration, 0)
