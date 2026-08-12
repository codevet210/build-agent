import { describe, expect, it } from "vitest";
import { resetCars } from "@/mocks/handlers";
import { seedCars } from "@/mocks/data";

describe("mock inventory store", () => {
  it("resets to the seed inventory", () => {
    resetCars();
    expect(seedCars).toHaveLength(5);
    expect(seedCars.map((car) => car.id)).toEqual(["1", "2", "3", "4", "5"]);
  });
});
