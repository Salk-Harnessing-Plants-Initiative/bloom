// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { PlateMetadata } from "./PlateSections";
import { PlateSingleScans } from "./PlateSingleScans";

vi.mock("./PlateImage", () => ({
  PlateImage: ({ path, interactive = true }: { path: string; interactive?: boolean }) =>
    interactive ? <div data-testid="large">{path}</div> : null,
}));
afterEach(cleanup);

const planted = (id: number, accession: string, section: string) => ({
  id,
  accession_name: accession,
  custom_note: null,
  gravi_scan_metadata_sections: [
    { plate_section_id: section, medium: null, gravi_scan_metadata_section_plants: [] },
  ],
});

const scan = (day: number, metadata: PlateMetadata | null = null) => ({
  scan_id: day,
  capture_date: `2026-05-0${day}T18:00:00Z`,
  cycle_number: 1,
  object_path: `day${day}.tif`,
  metadata,
});

describe("PlateSingleScans", () => {
  it("shows one scan with no thumbnails", () => {
    render(<PlateSingleScans title="Scan" plateMetadata={null} scans={[scan(3)]} />);
    expect(screen.getByTestId("large").textContent).toBe("day3.tif");
    expect(screen.queryAllByRole("button")).toHaveLength(0);
  });

  it("opens on the latest scan and switches to the one picked", () => {
    render(<PlateSingleScans title="Single scans" plateMetadata={null} scans={[scan(3), scan(7), scan(5)]} />);
    expect(screen.getByTestId("large").textContent).toBe("day7.tif");
    expect(screen.getAllByRole("button")).toHaveLength(3);

    const day3 = screen.getByRole("button", { name: /May 3, 2026/ });
    fireEvent.click(day3);
    expect(screen.getByTestId("large").textContent).toBe("day3.tif");
    expect(day3.getAttribute("aria-pressed")).toBe("true");
  });

  it("shows the metadata of the scan picked, and says when it differs from the plate's", () => {
    const newest = planted(2, "Ler", "S-new");
    render(
      <PlateSingleScans
        title="Single scans"
        plateMetadata={newest}
        scans={[scan(3, planted(1, "Col-0", "S-old")), scan(7, newest)]}
      />,
    );
    expect(screen.getByText("S-new")).toBeTruthy();
    expect(screen.queryByText(/This scan/)).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: /May 3, 2026/ }));
    expect(screen.getByText("S-old")).toBeTruthy();
    expect(screen.queryByText("S-new")).toBeNull();
    expect(screen.getByText("This scan: Accession Col-0")).toBeTruthy();
  });

  it("falls back to the plate's metadata, and says so, for a scan with none", () => {
    render(
      <PlateSingleScans title="Scan" plateMetadata={planted(1, "Col-0", "S1")} scans={[scan(7)]} />,
    );
    expect(screen.getByText("S1")).toBeTruthy();
    expect(screen.getByText(/no metadata of its own/)).toBeTruthy();
  });
});
