// @vitest-environment jsdom
/** A single-cell dataset's gene links: the "Genome browser" link names the dataset, so the
 * browser's panel shows it. */

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { GeneLinks, useDatasetGeneLinks } from "@/components/gene-links";

vi.mock("@/lib/supabase/client", () => ({ createClientSupabaseClient: () => ({}) }));
vi.mock("@/lib/jbrowse/gene-links", async (actual) => ({
  ...(await actual<typeof import("@/lib/jbrowse/gene-links")>()),
  datasetGenome: vi.fn(async () => 9),
  readyBuild: vi.fn(async () => ({ buildId: 4, assembly: "a.v1", label: "a v1" })),
}));

const BUILD = { buildId: 4, assembly: "a.v1", label: "a v1" };
const browserHref = () => screen.getByRole("link", { name: "Genome browser" }).getAttribute("href");

function DatasetGene({ datasetId, gene }: { datasetId: number; gene: string }) {
  return <>{useDatasetGeneLinks(datasetId)(gene)}</>;
}

afterEach(cleanup);

describe("gene links", () => {
  it("names the dataset in the Genome browser link only when the gene is on a dataset", () => {
    render(<GeneLinks gene="G1" build={BUILD} datasetId={15} />);
    expect(browserHref()).toBe("/app/jbrowse?genome=a.v1&loc=G1&datasets=15");
    cleanup();
    render(<GeneLinks gene="G1" build={BUILD} />);
    expect(browserHref()).toBe("/app/jbrowse?genome=a.v1&loc=G1");
  });

  it("gives a dataset page's genes a Genome browser link naming that dataset", async () => {
    render(<DatasetGene datasetId={15} gene="AT1G01010" />);
    expect(await screen.findByRole("link", { name: "Genome browser" })).toBeTruthy();
    expect(browserHref()).toBe("/app/jbrowse?genome=a.v1&loc=AT1G01010&datasets=15");
  });
});
