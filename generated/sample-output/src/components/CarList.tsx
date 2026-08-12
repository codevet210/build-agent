import { Alert, CircularProgress, Typography } from "@mui/material";
import Grid from "@mui/material/Grid2";
import type { Car } from "@/types";
import CarCard from "@/components/CarCard";

export interface CarListProps {
  cars: Car[];
  loading?: boolean;
  error?: Error;
}

export default function CarList({ cars, loading = false, error }: CarListProps) {
  if (loading) return <CircularProgress aria-label="Loading cars" />;
  if (error) return <Alert severity="error">{error.message}</Alert>;
  if (cars.length === 0)
    return <Typography color="text.secondary">No cars match your search.</Typography>;

  return (
    <Grid container spacing={3} aria-label="Car inventory">
      {cars.map((car) => (
        <Grid key={car.id} size={{ xs: 12, sm: 6, md: 4 }}>
          <CarCard car={car} />
        </Grid>
      ))}
    </Grid>
  );
}
