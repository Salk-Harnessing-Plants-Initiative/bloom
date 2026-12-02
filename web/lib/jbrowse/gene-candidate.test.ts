import { describe, expect, it } from "vitest";

import { called, fakeSupabase } from "./__fixtures__/fake-supabase";
import { genesPageLink, linkedCandidate, readCandidate } from "./gene-candidate";

const BY_SHORT_ID = { gene: "AT1G01010.TAIR10", status: "Validated", category: "Root depth" };
const BY_GENE = { gene: "AT1G01010", status: "Proposed", category: null };
const viaShortId = (calls: unknown[][]) => called(calls, "eq", "genes.short_id", "AT1G01010");

describe("readCandidate", () => {
  it("finds the candidate whose gene's short ID is the selected gene, not deleted", async () => {
    const { supabase, queries } = fakeSupabase((_t, calls) => ({ data: viaShortId(calls) ? [BY_SHORT_ID] : [BY_GENE] }));
    expect(await readCandidate(supabase, "AT1G01010")).toEqual(BY_SHORT_ID);
    expect(queries.map((q) => q.target)).toEqual(["gene_candidates", "gene_candidates"]);
    for (const q of queries) expect(called(q.calls, "is", "deleted_at", null)).toBe(true);
    // An inner join, so only candidates whose gene has this short ID come back, not every candidate.
    const shortIdQuery = queries.find((q) => viaShortId(q.calls))!;
    expect(called(shortIdQuery.calls, "select", "gene, status, category, genes!inner(short_id)")).toBe(true);
  });

  it("else the candidate whose own gene key is the selected gene, as the Genes page links them", async () => {
    const { supabase, queries } = fakeSupabase((_t, calls) => ({ data: viaShortId(calls) ? [] : [BY_GENE] }));
    expect(await readCandidate(supabase, "AT1G01010")).toEqual(BY_GENE);
    expect(called(queries[1].calls, "eq", "gene", "AT1G01010")).toBe(true);
  });

  it("gives null for a gene that is not a candidate", async () => {
    expect(await readCandidate(fakeSupabase(() => ({ data: [] })).supabase, "AT1G01010")).toBeNull();
  });

  it("names a failed read, by either key", async () => {
    for (const failing of [true, false]) {
      const { supabase } = fakeSupabase((_t, calls) =>
        viaShortId(calls) === failing ? { error: { message: "timeout" } } : { data: [] },
      );
      await expect(readCandidate(supabase, "AT1G01010")).rejects.toThrow("The candidate status could not be read.");
    }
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
