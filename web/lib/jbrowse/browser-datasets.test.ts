import { describe, expect, it } from "vitest";

import {
  MAX_SHOWN_DATASETS,
  addDataset,
  chooseDatasets,
  datasetsAddress,
  parseDatasetsParam,
  withShownDatasets,
  type BrowserDataset,
} from "./browser-datasets";

const ds = (id: number): BrowserDataset => ({
  id,
  name: `Dataset ${id}`,
  speciesId: 1,
  versionId: 9,
  cells: 1000,
  units: "log1p normalized",
});
// Newest first, as they are read.
const AVAILABLE = [ds(16), ds(15), ds(12), ds(11), ds(10)];

describe("parseDatasetsParam", () => {
  it("reads positive whole numbers in order, each once", () => {
    expect(parseDatasetsParam("15,12,15")).toEqual([15, 12]);
    expect(parseDatasetsParam(" 3 , 4 ")).toEqual([3, 4]);
  });

  it("skips anything else", () => {
    expect(parseDatasetsParam("0,-1,1.5,x,,7,1e2,0x10")).toEqual([7]);
    expect(parseDatasetsParam(null)).toEqual([]);
    expect(parseDatasetsParam("99999999999999999999")).toEqual([]);
  });
});

describe("chooseDatasets", () => {
  it("shows only the most recently loaded dataset when none is named", () => {
    expect(chooseDatasets(AVAILABLE, [])).toEqual({ chosen: [ds(16)], notes: [] });
  });

  it("shows the named datasets in the order named", () => {
    expect(chooseDatasets(AVAILABLE, [12, 15]).chosen.map((d) => d.id)).toEqual([12, 15]);
  });

  it("leaves out a dataset not on the version, saying so, and falls back to the default", () => {
    expect(chooseDatasets(AVAILABLE, [40])).toEqual({
      chosen: [ds(16)],
      notes: ["Dataset 40 is not on this genome version, or you cannot see it, so it is not shown."],
    });
    expect(chooseDatasets(AVAILABLE, [12, 40]).chosen.map((d) => d.id)).toEqual([12]);
  });

  it(`shows at most ${MAX_SHOWN_DATASETS}`, () => {
    expect(MAX_SHOWN_DATASETS).toBe(4);
    expect(chooseDatasets(AVAILABLE, [10, 11, 12, 15, 16]).chosen.map((d) => d.id)).toEqual([10, 11, 12, 15]);
  });

  it("shows nothing when the version has no datasets", () => {
    expect(chooseDatasets([], [])).toEqual({ chosen: [], notes: [] });
  });
});

describe("addDataset", () => {
  it("adds to the end, once", () => {
    expect(addDataset([16], 12)).toEqual({ ids: [16, 12], refused: null });
    expect(addDataset([16, 12], 12)).toEqual({ ids: [16, 12], refused: null });
  });

  it("refuses a fifth", () => {
    expect(addDataset([1, 2, 3, 4], 5)).toEqual({
      ids: [1, 2, 3, 4],
      refused: "At most 4 datasets can be shown at once.",
    });
  });
});

describe("datasetsAddress", () => {
  it("sets the datasets in the page's address and keeps the rest", () => {
    expect(datasetsAddress("/app/jbrowse?genome=a.v1&loc=Chr1%3A1..5", [15, 12])).toBe(
      "/app/jbrowse?genome=a.v1&loc=Chr1%3A1..5&datasets=15%2C12",
    );
    expect(datasetsAddress("/app/jbrowse?datasets=3&genome=a.v1", [4])).toBe("/app/jbrowse?datasets=4&genome=a.v1");
  });

  it("drops the parameter when no dataset is named", () => {
    expect(datasetsAddress("/app/jbrowse?genome=a.v1&datasets=3", [])).toBe("/app/jbrowse?genome=a.v1");
  });
});

describe("withShownDatasets", () => {
  it("carries the current address's datasets onto a new address", () => {
    expect(withShownDatasets("/app/jbrowse?genome=a.v1&loc=x", "?genome=a.v1&datasets=15,x,12")).toBe(
      "/app/jbrowse?genome=a.v1&loc=x&datasets=15%2C12",
    );
    expect(withShownDatasets("/app/jbrowse?genome=a.v1", "?genome=b.v1")).toBe("/app/jbrowse?genome=a.v1");
  });
});
