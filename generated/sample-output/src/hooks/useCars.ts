import { useMutation, useQuery } from "@apollo/client";
import { ADD_CAR, GET_CARS } from "@/graphql/queries";
import type { Car } from "@/types";

interface CarsQueryData {
  cars: Car[];
}

interface AddCarMutationData {
  addCar: Car;
}

export interface AddCarInput {
  make: string;
  model: string;
  year: number;
  color: string;
}

export interface UseCarsResult {
  cars: Car[];
  loading: boolean;
  error?: Error;
  addCar: (input: AddCarInput) => Promise<Car>;
  adding: boolean;
  addError?: Error;
}

/** Fetches the inventory and provides a mutation helper for adding cars. */
export default function useCars(): UseCarsResult {
  const { data, loading, error } = useQuery<CarsQueryData>(GET_CARS);
  const [executeAddCar, { loading: adding, error: addError }] =
    useMutation<AddCarMutationData>(ADD_CAR, {
      update(cache, { data: mutationData }) {
        const addedCar = mutationData?.addCar;
        if (!addedCar) return;

        const existing = cache.readQuery<CarsQueryData>({ query: GET_CARS });
        cache.writeQuery<CarsQueryData>({
          query: GET_CARS,
          data: {
            cars: existing?.cars.some((car) => car.id === addedCar.id)
              ? existing.cars
              : [...(existing?.cars ?? []), addedCar],
          },
        });
      },
      refetchQueries: [{ query: GET_CARS }],
      awaitRefetchQueries: true,
    });

  const addCar = async (input: AddCarInput): Promise<Car> => {
    const result = await executeAddCar({ variables: input });
    if (!result.data?.addCar) {
      throw new Error("The car could not be added.");
    }
    return result.data.addCar;
  };

  return {
    cars: data?.cars ?? [],
    loading,
    error,
    addCar,
    adding,
    addError,
  };
}
