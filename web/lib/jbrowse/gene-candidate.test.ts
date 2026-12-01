import { describe, expect, it, vi } from "vitest";

import { genesPageLink, linkedCandidate, readCandidate } from "./gene-candidate";

function client(result: { data: unknown; error: { message: string } | null }) {
  const calls: unknown[][] = [];
  const chain: Record<string, (...args: unknown[]) => unknown> = {};
  for (const step of ["select", "eq", "is", "order"]) {
    chain[step] = (...args: unknown[]) => {
      calls.push([step, ...args]);
      return chain;
    };
  }
  chain.limit = vi.fn(async (...args: unknown[]) => {
    calls.push(["limit", ...args]);
    return result;
  });
  const supabase = { from: (table: string) => (calls.push(["from", table]), chain) };
  return { supabase: supabase as never, calls };
}

describe("readCandidate", () => {
  it("finds the candidate whose gene's short ID is the selected gene", async () => {
    const { supabase, calls } = client({
      data: [{ gene: "AT1G01010.TAIR10", status: "Validated", category: "Root depth" }],
      error: null,
    });
    expect(await readCandidate(supabase, "AT1G01010")).toEqual({
      gene: "AT1G01010.TAIR10",
      status: "Validated",
      category: "Root depth",
    });
    expect(calls).toContainEqual(["from", "gene_candidates"]);
    expect(calls).toContainEqual(["eq", "genes.short_id", "AT1G01010"]);
    expect(calls).toContainEqual(["is", "deleted_at", null]);
  });

  it("gives null for a gene that is not a candidate", async () => {
    expect(await readCandidate(client({ data: [], error: null }).supabase, "AT1G01010")).toBeNull();
  });

  it("names a failed read", async () => {
    await expect(readCandidate(client({ data: null, error: { message: "timeout" } }).supabase, "G")).rejects.toThrow(
      "The candidate status could not be read.",
    );
  });
});

describe("genesPageLink", () => {
  it("opens the Genes page searching the candidate", () => {
    expect(genesPageLink("AT1G01010.TAIR10")).toBe("/app/genes?gene=AT1G01010.TAIR10");
    expect(genesPageLink("a b&c")).toBe("/app/genes?gene=a%20b%26c");
  });

  it("is read back by the Genes page as its search", () => {
    expect(linkedCandidate(new URL(genesPageLink("a b&c"), "http://x").search)).toBe("a b&c");
    expect(linkedCandidate("?gene=%20AT1G01010%20")).toBe("AT1G01010");
    expect(linkedCandidate("")).toBe("");
    expect(linkedCandidate(`?gene=${"x".repeat(201)}`)).toBe("");
  });
});
