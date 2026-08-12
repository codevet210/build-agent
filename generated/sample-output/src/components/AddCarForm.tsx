import { useState, type FormEvent } from "react";
import {
  Alert,
  Button,
  CircularProgress,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import type { AddCarInput } from "@/hooks/useCars";

interface Props {
  addCar: (input: AddCarInput) => Promise<unknown>;
  adding?: boolean;
  error?: Error;
}

interface FormValues {
  make: string;
  model: string;
  year: string;
  color: string;
}

type FieldName = keyof FormValues;

const initialValues: FormValues = {
  make: "",
  model: "",
  year: "",
  color: "",
};

export default function AddCarForm({ addCar, adding = false, error }: Props) {
  const [values, setValues] = useState<FormValues>(initialValues);
  const [validationError, setValidationError] = useState("");
  const [success, setSuccess] = useState(false);

  const updateField = (field: FieldName, value: string) => {
    setValues((current) => ({ ...current, [field]: value }));
    setValidationError("");
    setSuccess(false);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const make = values.make.trim();
    const model = values.model.trim();
    const color = values.color.trim();
    const year = Number(values.year);

    if (
      !make ||
      !model ||
      !color ||
      !values.year ||
      !Number.isInteger(year) ||
      year < 1886 ||
      year > 2100
    ) {
      setValidationError("Please enter a valid make, model, year, and color.");
      setSuccess(false);
      return;
    }

    try {
      await addCar({ make, model, year, color });
      setValues(initialValues);
      setValidationError("");
      setSuccess(true);
    } catch {
      setSuccess(false);
    }
  };

  return (
    <Stack
      component="form"
      onSubmit={handleSubmit}
      spacing={2}
      noValidate
      aria-labelledby="add-car-heading"
    >
      <Typography id="add-car-heading" variant="h5" component="h2">
        Add Car
      </Typography>
      <TextField
        required
        label="Make"
        value={values.make}
        onChange={(event) => updateField("make", event.target.value)}
        disabled={adding}
      />
      <TextField
        required
        label="Model"
        value={values.model}
        onChange={(event) => updateField("model", event.target.value)}
        disabled={adding}
      />
      <TextField
        required
        label="Year"
        type="number"
        value={values.year}
        onChange={(event) => updateField("year", event.target.value)}
        disabled={adding}
        inputProps={{ min: 1886, max: 2100, step: 1 }}
      />
      <TextField
        required
        label="Color"
        value={values.color}
        onChange={(event) => updateField("color", event.target.value)}
        disabled={adding}
      />
      {validationError && <Alert severity="error">{validationError}</Alert>}
      {error && !validationError && <Alert severity="error">{error.message}</Alert>}
      {success && <Alert severity="success">Car added successfully.</Alert>}
      <Button
        type="submit"
        variant="contained"
        disabled={adding}
        startIcon={
          adding ? <CircularProgress size={18} color="inherit" /> : undefined
        }
      >
        {adding ? "Adding car…" : "Add Car"}
      </Button>
    </Stack>
  );
}
