import { Card, CardContent, Typography } from "@mui/material";
import type { Car } from "@/types";

interface Props {
  car: Car;
}

export default function CarCard({ car }: Props) {
  return (
    <Card sx={{ height: "100%", display: "flex", flexDirection: "column" }}>
      <picture>
        <source media="(max-width: 640px)" srcSet={car.mobile} />
        <source media="(max-width: 1023px)" srcSet={car.tablet} />
        <img
          src={car.desktop}
          alt={`${car.make} ${car.model}`}
          style={{ width: "100%", aspectRatio: "16 / 9", objectFit: "cover", display: "block" }}
        />
      </picture>
      <CardContent>
        <Typography variant="h6" component="h3">
          {car.year} {car.make} {car.model}
        </Typography>
        <Typography color="text.secondary">Color: {car.color}</Typography>
      </CardContent>
    </Card>
  );
}
