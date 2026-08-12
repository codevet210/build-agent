import { TextField } from "@mui/material";

export interface SearchBarProps {
  value: string;
  onChange: (value: string) => void;
}

export default function SearchBar({ value, onChange }: SearchBarProps) {
  return (
    <TextField
      fullWidth
      label="Search by model"
      value={value}
      onChange={(event) => onChange(event.target.value)}
      placeholder="e.g. Camry"
      inputProps={{ "aria-label": "Search cars by model" }}
    />
  );
}
