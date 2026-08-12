import { useMemo, useState } from "react";
import { Container, Divider, Stack, Typography } from "@mui/material";
import AddCarForm from "@/components/AddCarForm";
import CarList from "@/components/CarList";
import SearchBar from "@/components/SearchBar";
import SortControl, { type SortOption } from "@/components/SortControl";
import useCars from "@/hooks/useCars";

export default function App() {
  const { cars, loading, error } = useCars();
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<SortOption>("year");

  const visibleCars = useMemo(() => {
    const term = search.trim().toLocaleLowerCase();
    return cars
      .filter((car) => car.model.toLocaleLowerCase().includes(term))
      .sort((a, b) =>
        sort === "make"
          ? a.make.localeCompare(b.make) || a.model.localeCompare(b.model)
          : b.year - a.year || a.make.localeCompare(b.make)
      );
  }, [cars, search, sort]);

  return (
    <Container maxWidth="lg" sx={{ py: 4 }}>
      <Typography variant="h3" component="h1" gutterBottom>
        Car Inventory Manager
      </Typography>
      <Stack spacing={3}>
        <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
          <SearchBar value={search} onChange={setSearch} />
          <SortControl value={sort} onChange={setSort} />
        </Stack>
        <CarList cars={visibleCars} loading={loading} error={error} />
        <Divider />
        <AddCarForm />
      </Stack>
    </Container>
  );
}
