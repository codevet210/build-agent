import { useState, type FormEvent } from "react";
import { Alert, Box, Button, Stack, TextField, Typography } from "@mui/material";
import type { AddCarInput } from "@/hooks/useCars";

export interface AddCarFormProps {
  onAddCar: (input: AddCarInput) => Promise<unknown>;
  loading?: boolean;
  error?: Error;
}

type Values = { make: string; model: string; year: string; color: string };
const initialValues: Values = { make: "", model: "", year: "", color: "" };
const labels: Record<keyof Values, string> = {
  make: "Make",
  model: "Model",
  year: "Year",
  color: "Color",
};

export default function AddCarForm({ onAddCar, loading = false, error }: AddCarFormProps) {
  const [values, setValues] = useState(initialValues);
  const [errors, setErrors] = useState<Partial<Record<keyof Values, string>>>({});
  const [success, setSuccess] = useState(false);

  const update = (field: keyof Values, value: string) => {
    setValues((current) => ({ ...current, [field]: value }));
    setErrors((current) => ({ ...current, [field]: undefined }));
    setSuccess(false);
  };

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const next: Partial<Record<keyof Values, string>> = {};
    if (!values.make.trim()) next.make = "Make is required";
    if (!values.model.trim()) next.model = "Model is required";
    if (!values.year.trim()) next.year = "Year is required";
    else if (!Number.isInteger(Number(values.year))) next.year = "Year must be a whole number";
    if (!values.color.trim()) next.color = "Color is required";
    if (Object.keys(next).length) {
      setErrors(next);
      return;
    }
    try {
      await onAddCar({
        make: values.make.trim(),
        model: values.model.trim(),
        year: Number(values.year),
        color: values.color.trim(),
      });
      setValues(initialValues);
      setErrors({});
      setSuccess(true);
    } catch {
      setSuccess(false);
    }
  };

  return (
    <Box component="section" aria-labelledby="add-car-heading">
      <Typography id="add-car-heading" variant="h5" component="h2" gutterBottom>
        Add Car
      </Typography>
      <Box component="form" onSubmit={submit} noValidate>
        <Stack spacing={2}>
          {(["make", "model", "year", "color"] as const).map((field) => (
            <TextField
              key={field}
              required
              label={labels[field]}
              type={field === "year" ? "number" : "text"}
              value={values[field]}
              onChange={(event) => update(field, event.target.value)}
              error={Boolean(errors[field])}
              helperText={errors[field]}
              disabled={loading}
            />
          ))}
          <Button type="submit" variant="contained" disabled={loading}>
            {loading ? "Adding car…" : "Add Car"}
          </Button>
          {success && <Alert severity="success">Car added successfully.</Alert>}
          {error && <Alert severity="error">{error.message}</Alert>}
        </Stack>
      </Box>
    </Box>
  );
}
