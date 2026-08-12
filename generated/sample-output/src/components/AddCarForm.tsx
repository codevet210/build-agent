import { useState, type FormEvent } from "react";
import { Alert, Button, Stack, TextField, Typography } from "@mui/material";
import useCars from "@/hooks/useCars";

interface Props {
  onAdded?: () => void;
}

interface Values {
  make: string;
  model: string;
  year: string;
  color: string;
}

type Field = keyof Values;
type Errors = Partial<Record<Field, string>>;

const fields: readonly Field[] = ["make", "model", "year", "color"];

export default function AddCarForm({ onAdded }: Props) {
  const { addCar, adding } = useCars();
  const [values, setValues] = useState<Values>({ make: "", model: "", year: "", color: "" });
  const [errors, setErrors] = useState<Errors>({});
  const [message, setMessage] = useState<string>();
  const [requestError, setRequestError] = useState<string>();

  const update = (field: Field, value: string) => {
    setValues((current) => ({ ...current, [field]: value }));
    setErrors((current) => ({ ...current, [field]: undefined }));
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const nextErrors: Errors = {};
    fields.forEach((field) => {
      const value = values[field] ?? "";
      if (!value.trim()) nextErrors[field] = "This field is required.";
    });
    const yearValue = values.year ?? "";
    const year = Number(yearValue);
    if (yearValue && (!Number.isInteger(year) || year < 1886 || year > 2100)) {
      nextErrors.year = "Enter a valid year.";
    }
    setErrors(nextErrors);
    setMessage(undefined);
    setRequestError(undefined);
    if (Object.keys(nextErrors).length) return;
    try {
      await addCar({ make: values.make.trim(), model: values.model.trim(), year, color: values.color.trim() });
      setValues({ make: "", model: "", year: "", color: "" });
      setMessage("Car added successfully.");
      onAdded?.();
    } catch (error) {
      setRequestError(error instanceof Error ? error.message : "Unable to add car.");
    }
  };

  return (
    <Stack component="form" onSubmit={submit} spacing={2} noValidate>
      <Typography variant="h5" component="h2">Add Car</Typography>
      {message && <Alert severity="success" role="status">{message}</Alert>}
      {requestError && <Alert severity="error" role="alert">{requestError}</Alert>}
      {fields.map((field) => (
        <TextField
          key={field}
          required
          label={field[0]?.toUpperCase() + field.slice(1)}
          type={field === "year" ? "number" : "text"}
          value={values[field] ?? ""}
          onChange={(event) => update(field, event.target.value)}
          error={Boolean(errors[field])}
          helperText={errors[field]}
          inputProps={field === "year" ? { min: 1886, max: 2100 } : undefined}
        />
      ))}
      <Button type="submit" variant="contained" disabled={adding}>
        {adding ? "Adding…" : "Add Car"}
      </Button>
    </Stack>
  );
}
