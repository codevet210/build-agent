import { Alert, CircularProgress, Typography } from "@mui/material";
import Grid from "@mui/material/Grid2";
import type { Car } from "@/types";
import CarCard from "@/components/CarCard";

export interface CarListProps {
  cars: Car[];
  loading?: boolean;
  error?: Error;
  search?: string;
  sortBy?: "year" | "make";
}

export default function CarList({ cars, loading = false, error, search = "", sortBy = "year" }: CarListProps) {
  if (loading) return <CircularProgress aria-label="Loading cars" />;
  if (error) return <Alert severity="error" role="alert">Unable to load cars: {error.message}</Alert>;
  if (cars.length === 0) return <Typography role="status">No cars are currently available.</Typography>;

  const query = search.trim().toLowerCase();
  const visibleCars = cars
    .filter((car) => car.model.toLowerCase().includes(query))
    .sort((a, b) => sortBy === "make"
      ? a.make.localeCompare(b.make) || a.model.localeCompare(b.model)
      : b.year - a.year || a.make.localeCompare(b.make));

  if (visibleCars.length === 0) return <Typography role="status">No cars match your search.</Typography>;

  return (
    <Grid container spacing={2}>
      {visibleCars.map((car) => (
        <Grid key={car.id} size={{ xs: 12, sm: 6, md: 4 }} data-testid={`car-item-${car.id}`}>
          <CarCard car={car} />
        </Grid>
      ))}
    </Grid>
  );
}
