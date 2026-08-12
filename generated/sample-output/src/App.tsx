import { useMemo, useState } from "react";
import { Box, Container, Divider, Stack, Typography } from "@mui/material";
import useCars from "@/hooks/useCars";
import AddCarForm from "@/components/AddCarForm";
import CarList from "@/components/CarList";
import SearchBar from "@/components/SearchBar";
import SortControl, { type SortOption } from "@/components/SortControl";

export default function App() {
  const { cars, loading, error, addCar, adding, addError } = useCars();
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState<SortOption>("year");

  const visibleCars = useMemo(() => {
    const term = search.trim().toLocaleLowerCase();
    return cars
      .filter((car) => car.model.toLocaleLowerCase().includes(term))
      .sort((a, b) =>
        sortBy === "make"
          ? a.make.localeCompare(b.make) || a.model.localeCompare(b.model)
          : b.year - a.year || a.make.localeCompare(b.make),
      );
  }, [cars, search, sortBy]);

  return (
    <Container maxWidth="lg" sx={{ py: 4 }}>
      <Typography variant="h3" component="h1" gutterBottom>
        Car Inventory Manager
      </Typography>
      <Stack spacing={3}>
        <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
          <SearchBar value={search} onChange={setSearch} />
          <Box sx={{ minWidth: { sm: 240 } }}>
            <SortControl value={sortBy} onChange={setSortBy} />
          </Box>
        </Stack>
        <CarList cars={visibleCars} search={search} sortBy={sortBy} loading={loading} error={error} />
        <Divider />
        <AddCarForm addCar={addCar} adding={adding} error={addError} />
      </Stack>
    </Container>
  );
}
