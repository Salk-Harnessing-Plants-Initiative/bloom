// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { PlateSingleScans } from "./PlateSingleScans";

vi.mock("./PlateImage", () => ({
  PlateImage: ({ path, interactive = true }: { path: string; interactive?: boolean }) =>
    interactive ? <div data-testid="large">{path}</div> : null,
}));
afterEach(cleanup);

const scan = (day: number) => ({
  scan_id: day,
  capture_date: `2026-05-0${day}T18:00:00Z`,
  cycle_number: 1,
  object_path: `day${day}.tif`,
});

describe("PlateSingleScans", () => {
  it("shows one scan with no thumbnails", () => {
    render(<PlateSingleScans scans={[scan(3)]} />);
    expect(screen.getByTestId("large").textContent).toBe("day3.tif");
    expect(screen.queryAllByRole("button")).toHaveLength(0);
  });

  it("opens on the latest scan and switches to the one picked", () => {
    render(<PlateSingleScans scans={[scan(3), scan(7), scan(5)]} />);
    expect(screen.getByTestId("large").textContent).toBe("day7.tif");
    expect(screen.getAllByRole("button")).toHaveLength(3);

    const day3 = screen.getByRole("button", { name: /May 3, 2026/ });
    fireEvent.click(day3);
    expect(screen.getByTestId("large").textContent).toBe("day3.tif");
    expect(day3.getAttribute("aria-pressed")).toBe("true");
  });
});
