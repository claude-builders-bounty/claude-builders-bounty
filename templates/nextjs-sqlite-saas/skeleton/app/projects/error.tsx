'use client';

// Next requires an error boundary to be a client component (CLAUDE.md C1).
export default function ProjectsError({ error, reset }: { error: Error; reset: () => void }) {
  return (
    <div className="space-y-3">
      <h1 className="text-lg font-semibold">Projects failed to load</h1>
      <p className="text-sm text-neutral-400">{error.message}</p>
      <button className="underline" onClick={reset} type="button">
        Try again
      </button>
    </div>
  );
}
