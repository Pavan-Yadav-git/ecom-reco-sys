import { describe, expect, it } from "vitest";
import { formatPrice } from "@/lib/utils";

describe("formatPrice", () => {
  it("formats USD currency cleanly", () => {
    expect(formatPrice(149)).toBe("$149.00");
    expect(formatPrice(29.5)).toBe("$29.50");
  });
});
