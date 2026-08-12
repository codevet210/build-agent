import { useMutation, useQuery } from "@apollo/client";
import { ADD_CAR, GET_CARS } from "@/graphql/queries";
import type { Car } from "@/types";

interface GetCarsData {
  cars: Car[];
}

interface AddCarData {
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
  refetch: () => Promise<unknown>;
  addCar: (input: AddCarInput) => Promise<Car | undefined>;
  adding: boolean;
  addError?: Error;
}

/** Encapsulates inventory querying and creation through Apollo GraphQL. */
export default function useCars(): UseCarsResult {
  const { data, loading, error, refetch } = useQuery<GetCarsData>(GET_CARS);
  const [executeAddCar, { loading: adding, error: addError }] =
    useMutation<AddCarData>(ADD_CAR, {
      update(cache, { data: mutationData }) {
        const addedCar = mutationData?.addCar;
        if (!addedCar) return;

        const existing = cache.readQuery<GetCarsData>({ query: GET_CARS });
        if (!existing) return;

        cache.writeQuery<GetCarsData>({
          query: GET_CARS,
          data: { cars: [...existing.cars, addedCar] },
        });
      },
    });

  const addCar = async (input: AddCarInput): Promise<Car | undefined> => {
    const result = await executeAddCar({ variables: input });
    return result.data?.addCar;
  };

  return {
    cars: data?.cars ?? [],
    loading,
    error,
    refetch: async () => refetch(),
    addCar,
    adding,
    addError,
  };
}
