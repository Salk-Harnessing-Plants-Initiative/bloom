// @vitest-environment jsdom
/** The Genes page opened from the genome browser's panel (`?gene=`) searches that candidate. */

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const empty = { data: [], error: null };
const query: Record<string, unknown> = { then: (ok: (v: typeof empty) => unknown) => Promise.resolve(empty).then(ok) };
for (const step of ["select", "eq", "is", "in", "order", "limit"]) query[step] = () => query;

vi.mock("@/lib/supabase/server", () => ({ getUser: vi.fn() }));
vi.mock("@/lib/supabase/client", () => ({ createClientSupabaseClient: () => ({ from: () => query }) }));
vi.mock("@/components/gene-links", () => ({
  BloomGenomeLinks: () => null,
  useGenesEverywhere: () => new Map(),
}));

import Genes from "./page";

const searchBox = () => screen.getByLabelText("Search Genes") as HTMLInputElement;

afterEach(() => {
  cleanup();
  window.history.replaceState(null, "", "/");
});

describe("Genes page", () => {
  it("opens searching the candidate the address names", async () => {
    window.history.replaceState(null, "", "/app/genes?gene=AT1G01010.TAIR10");
    render(<Genes />);
    await vi.waitFor(() => expect(searchBox().value).toBe("AT1G01010.TAIR10"));
  });

  it("opens with an empty search otherwise", () => {
    render(<Genes />);
    expect(searchBox().value).toBe("");
  });
});
