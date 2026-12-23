// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { PlateList } from "./PlateList";
import { groupByWave, type ScanRow } from "./plateGrouping";

vi.mock("@/components/recent-phenotypes-by-plate-scanner/PlateImage", () => ({
  PlateImage: () => null,
}));
afterEach(cleanup);

let id = 0;
const scan = (plate_id: string, scan_mode: string, day = 1): ScanRow => ({
  id: ++id,
  plate_id,
  plate_index: null,
  wave_number: 1,
  cycle_number: day,
  capture_date: `2026-05-0${day}T18:00:00Z`,
  gravi_images: null,
  gravi_scan_sessions: { scan_mode },
  gravi_scan_metadata_accession: null,
});

function show(scans: ScanRow[]) {
  render(
    <PlateList
      plates={groupByWave(scans)[0].plates}
      speciesId="2"
      experimentId="12"
      waveParam="1"
    />,
  );
}
const hrefs = () =>
  screen.getAllByRole("link").map((a) => a.getAttribute("href"));

describe("PlateList", () => {
  it("shows single scans without time-series wording, at the same plate URL", () => {
    show([scan("Plate 1#a", "single"), scan("P2", "single", 1), scan("P2", "single", 3)]);
    expect(screen.queryByText(/time (series|point)/i)).toBeNull();
    expect(screen.getByText("Scanned May 1, 2026")).toBeTruthy();
    expect(screen.getByText("2 scans · latest May 3, 2026")).toBeTruthy();
    expect(hrefs().sort()).toEqual([
      "/app/plate-phenotypes/2/12/wave/1/P2",
      "/app/plate-phenotypes/2/12/wave/1/Plate%201%23a",
    ]);
  });

  it("shows each medium once on a single-scan card", () => {
    const section = (plate_section_id: string, medium: string | null) => ({
      plate_section_id,
      medium,
      gravi_scan_metadata_section_plants: [],
    });
    show([
      {
        ...scan("P1", "single"),
        gravi_scan_metadata_accession: {
          plate_id: "P1",
          accession_name: "Col-0",
          wave_number: 1,
          gravi_scan_metadata_sections: [
            section("A", "1/2 MS"),
            section("B", "1/2 MS"),
            section("C", "MS"),
            section("D", null),
          ],
        },
      },
      scan("P2", "single"),
    ]);
    expect(screen.getAllByText(/^Medium/).map((e) => e.textContent)).toEqual(["Medium 1/2 MS, MS"]);
  });

  it("keeps rows for a continuous run, with no group headings", () => {
    show([scan("P1", "continuous", 1), scan("P1", "continuous", 2)]);
    expect(screen.getByText(/2 time points/)).toBeTruthy();
    expect(screen.queryByRole("heading")).toBeNull();
    expect(new Set(hrefs())).toEqual(
      new Set(["/app/plate-phenotypes/2/12/wave/1/P1"]),
    );
  });

  it("heads each group when the wave has both", () => {
    show([scan("P1", "continuous"), scan("P2", "single")]);
    expect(screen.getAllByRole("heading").map((h) => h.textContent)).toEqual([
      "Time series",
      "Single scans",
    ]);
  });
});
