import { Alert, CircularProgress, Typography } from "@mui/material";
import Grid from "@mui/material/Grid2";
import CarCard from "@/components/CarCard";
import type { Car } from "@/types";

interface Props { cars: Car[]; loading?: boolean; error?: Error; }

export default function CarList({ cars, loading = false, error }: Props) {
  if (loading) return <CircularProgress role="progressbar" aria-label="Loading cars" />;
  if (error) {
    return (
      <Alert severity="error" role="alert">
        Inventory unavailable. Unable to load cars: {error.message}
      </Alert>
    );
  }
  if (cars.length === 0) return <Typography role="status" color="text.secondary">No cars match your search.</Typography>;
  return <Grid container spacing={2}>{cars.map((car) => <Grid key={car.id} size={{ xs: 12, sm: 6, md: 4 }} data-testid="car-card"><CarCard car={car} /></Grid>)}</Grid>;
}
