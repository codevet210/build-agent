import { graphql, HttpResponse } from "msw";
import { seedCars } from "@/mocks/data";
import { placeholderImageSet } from "@/mocks/images";
import type { Car } from "@/types";

// In-memory store so mutations persist during the session
let cars: Car[] = [...seedCars];
let nextId = cars.length + 1;

/** Restore the mutable API state to its original seed data. */
export function resetMockCars(): void {
  cars = [...seedCars];
  nextId = cars.length + 1;
}

export const handlers = [
  // GetCars query — returns all cars
  graphql.query("GetCars", () => {
    return HttpResponse.json({
      data: { cars },
    });
  }),

  // GetCar query — fetch a single car by ID
  graphql.query("GetCar", ({ variables }) => {
    const car = cars.find((c) => c.id === variables["id"]);
    if (!car) {
      return HttpResponse.json({
        data: { car: null },
        errors: [{ message: `Car with id ${variables["id"]} not found` }],
      });
    }
    return HttpResponse.json({
      data: { car },
    });
  }),

  // AddCar mutation — adds a car and returns it
  graphql.mutation("AddCar", ({ variables }) => {
    const make = variables["make"] as string;
    const model = variables["model"] as string;
    // The API supplies imagery, so the form never needs an upload field.
    const newCar: Car = {
      id: String(nextId++),
      make,
      model,
      year: variables["year"] as number,
      color: variables["color"] as string,
      ...placeholderImageSet(`${make} ${model}`),
    };
    cars = [...cars, newCar];

    return HttpResponse.json({
      data: { addCar: newCar },
    });
  }),
];
