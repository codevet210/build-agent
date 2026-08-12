import { graphql, HttpResponse } from "msw";
import { seedCars } from "@/mocks/data";
import { placeholderImageSet } from "@/mocks/images";
import type { Car } from "@/types";

// In-memory store so mutations persist during the session.
let cars: Car[] = [...seedCars];
let nextId = cars.length + 1;

/** Restore the mock API to its deterministic seed state between tests. */
export function resetMockCars(): void {
  cars = seedCars.map((car) => ({ ...car }));
  nextId = cars.length + 1;
}

export const handlers = [
  graphql.query("GetCars", () =>
    HttpResponse.json({ data: { cars } })
  ),

  graphql.query("GetCar", ({ variables }) => {
    const id = String(variables["id"]);
    const car = cars.find((candidate) => candidate.id === id);

    if (!car) {
      return HttpResponse.json({
        data: { car: null },
        errors: [{ message: `Car with id ${id} not found` }],
      });
    }

    return HttpResponse.json({ data: { car } });
  }),

  graphql.mutation("AddCar", ({ variables }) => {
    const make = String(variables["make"]);
    const model = String(variables["model"]);
    const newCar: Car = {
      id: String(nextId++),
      make,
      model,
      year: Number(variables["year"]),
      color: String(variables["color"]),
      ...placeholderImageSet(`${make} ${model}`),
    };

    cars = [...cars, newCar];
    return HttpResponse.json({ data: { addCar: newCar } });
  }),
];
