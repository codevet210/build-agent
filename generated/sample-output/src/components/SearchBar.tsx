import { TextField } from "@mui/material";

interface Props {
  value: string;
  onChange: (value: string) => void;
}

export default function SearchBar({ value, onChange }: Props) {
  return (
    <TextField
      fullWidth
      label="Search by model"
      value={value}
      onChange={(event) => onChange(event.target.value)}
      inputProps={{ "aria-label": "Search by model" }}
      placeholder="e.g. Camry"
    />
  );
}
