import { useCallback } from "react";
import { useMutation, useQuery } from "@apollo/client";
import { ADD_CAR, GET_CARS } from "@/graphql/queries";
import type { Car } from "@/types";

interface GetCarsData { cars: Car[]; }
interface AddCarData { addCar: Car; }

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
  adding: boolean;
  addError?: Error;
  addedCar?: Car;
  addCar: (input: AddCarInput) => Promise<Car>;
  refresh: () => Promise<void>;
}

export default function useCars(): UseCarsResult {
  const { data, loading, error, refetch } = useQuery<GetCarsData>(GET_CARS);
  const [executeAddCar, { loading: adding, error: addError, data: addedData }] =
    useMutation<AddCarData>(ADD_CAR, { refetchQueries: [{ query: GET_CARS }] });

  const addCar = useCallback(async (input: AddCarInput): Promise<Car> => {
    const result = await executeAddCar({ variables: input });
    if (!result.data?.addCar) throw new Error("The server did not return the added car.");
    return result.data.addCar;
  }, [executeAddCar]);

  const refresh = useCallback(async () => { await refetch(); }, [refetch]);

  return {
    cars: data?.cars ?? [], loading, error, adding, addError,
    addedCar: addedData?.addCar, addCar, refresh,
  };
}
