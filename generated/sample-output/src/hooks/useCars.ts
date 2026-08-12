import { useMutation, useQuery } from "@apollo/client";
import { ADD_CAR, GET_CARS } from "@/graphql/queries";
import type { Car } from "@/types";

interface GetCarsData {
  cars: Car[];
}

interface AddCarData {
  addCar: Car;
}

interface AddCarVariables {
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
  addCar: (variables: AddCarVariables) => Promise<Car>;
  adding: boolean;
  addError?: Error;
}

/** Fetches inventory through Apollo and exposes mutation/cache helpers for forms. */
export default function useCars(): UseCarsResult {
  const { data, loading, error, refetch } = useQuery<GetCarsData>(GET_CARS);
  const [executeAddCar, { loading: adding, error: addError }] =
    useMutation<AddCarData, AddCarVariables>(ADD_CAR, {
      update(cache, { data: mutationData }) {
        const addedCar = mutationData?.addCar;
        if (!addedCar) return;

        cache.updateQuery<GetCarsData>({ query: GET_CARS }, (current) => ({
          cars: [...(current?.cars ?? []), addedCar],
        }));
      },
    });

  const addCar = async (variables: AddCarVariables): Promise<Car> => {
    const result = await executeAddCar({ variables });
    if (!result.data?.addCar) {
      throw new Error("The server did not return the added car.");
    }
    return result.data.addCar;
  };

  return {
    cars: data?.cars ?? [],
    loading,
    error,
    refetch,
    addCar,
    adding,
    addError,
  };
}
