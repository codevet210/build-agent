import { useMemo, useState } from "react";
import { Box, Container, Divider, Stack, Typography } from "@mui/material";
import useCars from "@/hooks/useCars";
import SearchBar from "@/components/SearchBar";
import SortControl, { type SortOption } from "@/components/SortControl";
import CarList from "@/components/CarList";
import AddCarForm from "@/components/AddCarForm";

export default function App() {
  const { cars, loading, error, addCar, adding, addError } = useCars();
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<SortOption>("year");

  const visibleCars = useMemo(() => {
    const term = search.trim().toLowerCase();
    return cars
      .filter((car) => car.model.toLowerCase().includes(term))
      .sort((a, b) =>
        sort === "make"
          ? a.make.localeCompare(b.make)
          : b.year - a.year
      );
  }, [cars, search, sort]);

  return (
    <Container maxWidth="lg" sx={{ py: { xs: 3, sm: 4 } }}>
      <Stack spacing={4}>
        <Box>
          <Typography variant="h3" component="h1" gutterBottom>
            Car Inventory Manager
          </Typography>
          <Typography color="text.secondary">
            Browse and manage your vehicle inventory.
          </Typography>
        </Box>

        <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
          <SearchBar value={search} onChange={setSearch} />
          <Box sx={{ minWidth: { sm: 250 } }}>
            <SortControl value={sort} onChange={setSort} />
          </Box>
        </Stack>

        <CarList cars={visibleCars} loading={loading} error={error} />

        <Divider />
        <AddCarForm onAddCar={addCar} loading={adding} error={addError} />
      </Stack>
    </Container>
  );
}
