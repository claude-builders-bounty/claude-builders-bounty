// Server Component by default; data fetched in the page, passed as props
// (CLAUDE.md §6 rules 1–2).
import { listNotes } from "@/features/notes/queries";
import { createNoteAction } from "@/features/notes/actions";

export default function HomePage() {
  const notes = listNotes(20, 0);
  return (
    <main>
      <h1>Notes</h1>
      <form action={createNoteAction}>
        <input name="title" placeholder="Title" required maxLength={200} />
        <br />
        <textarea name="body" placeholder="Body" required maxLength={5000} />
        <br />
        <button type="submit">Add note</button>
      </form>
      <ul>
        {notes.map((note) => (
          <li key={note.id}>
            <strong>{note.title}</strong> — {note.body}{" "}
            <small>({note.created_at})</small>
          </li>
        ))}
      </ul>
      {notes.length === 0 && <p>No notes yet.</p>}
    </main>
  );
}
