/**
 * Unit tests for the wave/plate grouping on the plate-phenotypes experiment
 * page. The React rendering (tabs, plate cards) is exercised separately; these
 * lock the pure grouping/sorting — most importantly that plates which reuse a
 * plate_id across waves are NOT merged.
 */

import { describe, it, expect } from "vitest";
import {
  groupByWave,
  scanWave,
  plateSortKey,
  waveLabel,
  waveKey,
  parseWaveKey,
  waveScanDateRange,
  splitByMode,
  scansByPlate,
  latestMetadata,
  modeSummary,
  type ScanRow,
} from "./plateGrouping";

function scan(overrides: Partial<ScanRow> & { plate_id: string }): ScanRow {
  return {
    id: Math.floor(Math.random() * 1e9),
    plate_index: null,
    wave_number: null,
    cycle_number: null,
    gravi_scan_sessions: null,
    capture_date: "2026-05-01T00:00:00Z",
    gravi_images: null,
    gravi_scan_metadata_accession: null,
    ...overrides,
  };
}

describe("groupByWave", () => {
  it("splits plates by wave instead of mixing them into one list", () => {
    const waves = groupByWave([
      scan({ plate_id: "Plate_1", wave_number: 1 }),
      scan({ plate_id: "Plate_2", wave_number: 1 }),
      scan({ plate_id: "Plate_3", wave_number: 2 }),
    ]);

    expect(waves.map((w) => w.waveNumber)).toEqual([1, 2]);
    expect(waves[0].plates.map((p) => p.plate_id)).toEqual([
      "Plate_1",
      "Plate_2",
    ]);
    expect(waves[1].plates.map((p) => p.plate_id)).toEqual(["Plate_3"]);
  });

  it("does NOT collapse the same plate_id across different waves (the bug)", () => {
    const waves = groupByWave([
      scan({ plate_id: "Plate_1", wave_number: 1, capture_date: "2026-05-01T00:00:00Z" }),
      scan({ plate_id: "Plate_1", wave_number: 2, capture_date: "2026-05-08T00:00:00Z" }),
    ]);

    expect(waves).toHaveLength(2);
    const wave1 = waves.find((w) => w.waveNumber === 1)!;
    const wave2 = waves.find((w) => w.waveNumber === 2)!;
    expect(wave1.plates).toHaveLength(1);
    expect(wave2.plates).toHaveLength(1);
    // Each wave keeps its own Plate_1 — neither is lost to the other.
    expect(wave1.plates[0].plate_id).toBe("Plate_1");
    expect(wave2.plates[0].plate_id).toBe("Plate_1");
  });

  it("collects all timepoints of one plate and picks the latest scan", () => {
    const waves = groupByWave([
      scan({ plate_id: "Plate_1", wave_number: 1, capture_date: "2026-05-01T00:00:00Z" }),
      scan({ plate_id: "Plate_1", wave_number: 1, capture_date: "2026-05-05T00:00:00Z" }),
      scan({ plate_id: "Plate_1", wave_number: 1, capture_date: "2026-05-03T00:00:00Z" }),
    ]);

    const plate = waves[0].plates[0];
    expect(plate.scans).toHaveLength(3);
    expect(plate.latestScan.capture_date).toBe("2026-05-05T00:00:00Z");
  });

  it("natural-sorts plates within a wave (Plate_2 before Plate_10)", () => {
    const waves = groupByWave([
      scan({ plate_id: "Plate_10", wave_number: 1 }),
      scan({ plate_id: "Plate_2", wave_number: 1 }),
      scan({ plate_id: "Plate_1", wave_number: 1 }),
    ]);
    expect(waves[0].plates.map((p) => p.plate_id)).toEqual([
      "Plate_1",
      "Plate_2",
      "Plate_10",
    ]);
  });

  it("sorts waves ascending and puts 'no wave' (null) last", () => {
    const waves = groupByWave([
      scan({ plate_id: "Plate_1", wave_number: null }),
      scan({ plate_id: "Plate_2", wave_number: 2 }),
      scan({ plate_id: "Plate_3", wave_number: 1 }),
    ]);
    expect(waves.map((w) => w.waveNumber)).toEqual([1, 2, null]);
  });

  it("ignores scans with no plate_id", () => {
    const waves = groupByWave([
      scan({ plate_id: "Plate_1", wave_number: 1 }),
      { ...scan({ plate_id: "x" }), plate_id: null },
    ]);
    expect(waves).toHaveLength(1);
    expect(waves[0].plates).toHaveLength(1);
  });
});

describe("plate metadata", () => {
  const linked = (day: number, accession: string | null) =>
    scan({
      plate_id: "Plate_1",
      wave_number: 1,
      capture_date: `2026-05-0${day}T00:00:00Z`,
      gravi_scan_metadata_accession: accession
        ? {
            plate_id: "Plate_1",
            accession_name: accession,
            wave_number: 1,
            gravi_scan_metadata_sections: [
              { plate_section_id: "S1", medium: null, gravi_scan_metadata_section_plants: [] },
            ],
          }
        : null,
    });

  it("comes from the newest scan that has any, when the newest scan has none", () => {
    const [plate] = groupByWave([linked(1, "old"), linked(2, "Col-0"), linked(3, null)])[0].plates;
    expect(plate.latestScan.capture_date).toBe("2026-05-03T00:00:00Z");
    expect(plate.accessionName).toBe("Col-0");
    expect(plate.sections.map((s) => s.plate_section_id)).toEqual(["S1"]);
  });

  it("does not depend on the order of the scans", () => {
    const scans = [linked(2, "Col-0"), linked(3, null), linked(1, "old")];
    expect(latestMetadata(scans)?.accession_name).toBe("Col-0");
    expect(latestMetadata([...scans].reverse())?.accession_name).toBe("Col-0");
  });

  it("is null when no scan has any", () => {
    expect(latestMetadata([linked(1, null)])).toBeNull();
  });
});

describe("scanWave", () => {
  it("uses the scan's own wave_number, as the plate page does, when the metadata differs", () => {
    const s = scan({
      plate_id: "Plate_1",
      wave_number: 9,
      gravi_scan_metadata_accession: {
        plate_id: "Plate_1",
        accession_name: "acc",
        wave_number: 3,
        gravi_scan_metadata_sections: [],
      },
    });
    expect(scanWave(s)).toBe(9);
  });

  it("is null when the scan has no wave_number", () => {
    expect(scanWave(scan({ plate_id: "Plate_1" }))).toBeNull();
  });
});

describe("plateSortKey / waveLabel", () => {
  it("extracts the trailing integer", () => {
    expect(plateSortKey("Plate_7")).toBe(7);
    expect(plateSortKey("no-digits")).toBe(Number.POSITIVE_INFINITY);
  });

  it("labels waves, with null as 'No wave'", () => {
    expect(waveLabel(2)).toBe("Wave 2");
    expect(waveLabel(null)).toBe("No wave");
  });
});

describe("waveKey / parseWaveKey", () => {
  it("round-trips a wave number and the null sentinel", () => {
    expect(waveKey(3)).toBe("3");
    expect(waveKey(null)).toBe("none");
    expect(parseWaveKey("3")).toBe(3);
    expect(parseWaveKey("none")).toBeNull();
  });
});

describe("waveScanDateRange", () => {
  it("returns earliest and latest capture_date across a wave's plates", () => {
    const waves = groupByWave([
      scan({ plate_id: "Plate_1", wave_number: 1, capture_date: "2026-05-05T00:00:00Z" }),
      scan({ plate_id: "Plate_1", wave_number: 1, capture_date: "2026-05-01T00:00:00Z" }),
      scan({ plate_id: "Plate_2", wave_number: 1, capture_date: "2026-05-08T00:00:00Z" }),
    ]);
    expect(waveScanDateRange(waves[0].plates)).toEqual({
      first: "2026-05-01T00:00:00Z",
      last: "2026-05-08T00:00:00Z",
    });
  });

  it("returns nulls when there are no plates", () => {
    expect(waveScanDateRange([])).toEqual({ first: null, last: null });
  });
});

const SINGLE = { scan_mode: "single" };
const CONTINUOUS = { scan_mode: "continuous" };

describe("splitByMode", () => {
  const counts = (scans: ScanRow[]) => {
    const { series, singles } = splitByMode(scans);
    return [series.length, singles.length];
  };
  const p = (o: Partial<Omit<ScanRow, "plate_id">>) => scan({ plate_id: "Plate_1", ...o });

  it("keeps repeat single scans out of the time series, whatever their cycles", () => {
    expect(
      counts([1, 2, 3].map((c) => p({ gravi_scan_sessions: SINGLE, cycle_number: c }))),
    ).toEqual([0, 3]);
  });

  it("treats a continuous run with one frame so far as a time series", () => {
    expect(counts([p({ gravi_scan_sessions: CONTINUOUS, cycle_number: 1 })])).toEqual([1, 0]);
  });

  it("separates both modes on one plate", () => {
    const { series, singles } = splitByMode([
      p({ id: 1, gravi_scan_sessions: CONTINUOUS, cycle_number: 1 }),
      p({ id: 2, gravi_scan_sessions: SINGLE, cycle_number: 1 }),
      p({ id: 3, gravi_scan_sessions: CONTINUOUS, cycle_number: 2 }),
    ]);
    expect(series.map((s) => s.id)).toEqual([1, 3]);
    expect(singles.map((s) => s.id)).toEqual([2]);
  });

  it("with no recorded mode, needs several distinct cycles to be a time series", () => {
    expect(counts([p({ cycle_number: 1 }), p({ cycle_number: 2 })])).toEqual([2, 0]);
    expect(counts([p({ cycle_number: 1 }), p({ cycle_number: 1 })])).toEqual([0, 2]);
    expect(counts([p({}), p({})])).toEqual([0, 2]);
  });
});

describe("modeSummary", () => {
  const summary = (scans: ScanRow[]) => modeSummary(scansByPlate(scans).map(splitByMode));

  it("counts a plate_id reused across waves as two plates, not two time points", () => {
    const scans = [1, 2].map((w) =>
      scan({ plate_id: "Plate_1", wave_number: w, gravi_scan_sessions: SINGLE }),
    );
    expect(scansByPlate(scans)).toHaveLength(2);
    expect(summary(scans)).toEqual({ label: "Single scans", timepoints: 0 });
  });

  it("reports the longest series and names both modes when mixed", () => {
    expect(
      summary([
        scan({ plate_id: "A", gravi_scan_sessions: CONTINUOUS, cycle_number: 1 }),
        scan({ plate_id: "A", gravi_scan_sessions: CONTINUOUS, cycle_number: 2 }),
        scan({ plate_id: "B", gravi_scan_sessions: SINGLE }),
      ]),
    ).toEqual({ label: "Time series + Single scans", timepoints: 2 });
  });

  it("has no label without plates", () => {
    expect(modeSummary([])).toEqual({ label: null, timepoints: 0 });
  });
});
