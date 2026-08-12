import type { Car } from "../types";
import { placeholderImageSet } from "./images";

interface CarSeed {
  id: string;
  make: string;
  model: string;
  year: number;
  color: string;
}

const seeds: CarSeed[] = [
  { id: "1", make: "Toyota", model: "Camry", year: 2024, color: "Silver" },
  { id: "2", make: "Honda", model: "Civic", year: 2023, color: "Blue" },
  { id: "3", make: "Ford", model: "Mustang", year: 2025, color: "Red" },
  { id: "4", make: "Tesla", model: "Model 3", year: 2024, color: "White" },
  { id: "5", make: "BMW", model: "X5", year: 2023, color: "Black" },
];

export const seedCars: Car[] = seeds.map((seed) => ({
  ...seed,
  ...placeholderImageSet(`${seed.make} ${seed.model}`),
}));
