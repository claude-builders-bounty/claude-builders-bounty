import { revalidatePath } from "next/cache";
import { createOrganization, listOrganizations } from "@/lib/organizations";

// Server Component by default: it reads the database directly. No
// "use client" here — data fetching stays on the server (see CLAUDE.md).
export default async function Home() {
  const orgs = await listOrganizations();

  // Server Action: the ONLY mutation path from the browser. Input is
  // validated in src/lib/organizations.ts before any write.
  async function create(formData: FormData) {
    "use server";
    await createOrganization({
      name: String(formData.get("name") ?? ""),
      planPriceCents: Number(formData.get("planPriceCents") ?? 0),
    });
    revalidatePath("/");
  }

  return (
    <main>
      <h1>Organizations</h1>
      <ul>
        {orgs.map((o) => (
          <li key={o.id}>
            {o.name} — ${(o.planPriceCents / 100).toFixed(2)}
          </li>
        ))}
      </ul>
      <form action={create}>
        <input name="name" placeholder="Acme" required />
        <input name="planPriceCents" type="number" defaultValue={1999} required />
        <button type="submit">Create organization</button>
      </form>
    </main>
  );
}
