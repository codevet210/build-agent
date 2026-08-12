import { Card, CardContent, CardMedia, Typography } from "@mui/material";
import type { Car } from "@/types";

export interface CarCardProps {
  car: Car;
}

export default function CarCard({ car }: CarCardProps) {
  return (
    <Card
      data-testid={`car-card-${car.id}`}
      sx={{ height: "100%", display: "flex", flexDirection: "column" }}
    >
      <picture>
        <source media="(max-width: 640px)" srcSet={car.mobile} />
        <source media="(max-width: 1023px)" srcSet={car.tablet} />
        <CardMedia
          component="img"
          height="200"
          image={car.desktop}
          alt={`${car.year} ${car.make} ${car.model}`}
          sx={{ objectFit: "cover" }}
        />
      </picture>
      <CardContent>
        <Typography variant="h6" component="h2">
          {car.make} {car.model}
        </Typography>
        <Typography color="text.secondary">{car.year}</Typography>
        <Typography color="text.secondary">{car.color}</Typography>
      </CardContent>
    </Card>
  );
}
