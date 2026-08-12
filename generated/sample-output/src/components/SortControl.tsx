import { FormControl, InputLabel, NativeSelect } from "@mui/material";

export type SortOption = "year" | "make";

interface Props {
  value: SortOption;
  onChange: (value: SortOption) => void;
}

export default function SortControl({ value, onChange }: Props) {
  return (
    <FormControl fullWidth>
      <InputLabel shrink htmlFor="sort-cars">Sort by</InputLabel>
      <NativeSelect
        id="sort-cars"
        value={value}
        onChange={(event) => onChange(event.target.value as SortOption)}
        inputProps={{ "aria-label": "Sort cars" }}
      >
        <option value="year">Year (newest first)</option>
        <option value="make">Make (A–Z)</option>
      </NativeSelect>
    </FormControl>
  );
}
