import { Alert, CircularProgress, Grid, Typography } from "@mui/material";
import type { Car } from "@/types";
import CarCard from "@/components/CarCard";
import type { SortOption } from "@/components/SortControl";

interface Props {
  cars: Car[];
  search: string;
  sortBy: SortOption;
  loading?: boolean;
  error?: Error;
}

export default function CarList({ cars, search, sortBy, loading = false, error }: Props) {
  if (loading) return <CircularProgress aria-label="Loading cars" />;
  if (error) return <Alert severity="error">{error.message}</Alert>;

  const normalizedSearch = search.trim().toLocaleLowerCase();
  const visibleCars = cars
    .filter((car) => car.model.toLocaleLowerCase().includes(normalizedSearch))
    .sort((a, b) => sortBy === "make"
      ? a.make.localeCompare(b.make) || a.model.localeCompare(b.model)
      : b.year - a.year || a.make.localeCompare(b.make));

  if (visibleCars.length === 0) {
    return <Typography role="status" color="text.secondary">No cars match your search.</Typography>;
  }

  return (
    <Grid container spacing={3}>
      {visibleCars.map((car) => (
        <Grid item key={car.id} xs={12} sm={6} md={4}>
          <CarCard car={car} />
        </Grid>
      ))}
    </Grid>
  );
}
