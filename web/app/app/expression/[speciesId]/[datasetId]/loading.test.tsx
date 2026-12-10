// @vitest-environment jsdom
import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import Loading from "./loading";

afterEach(cleanup);

describe("the dataset page's loading state", () => {
  it("tells the user the dataset is loading", () => {
    render(<Loading />);
    expect(screen.getByRole("status").textContent).toBe("Loading dataset…");
  });
});
