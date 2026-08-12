import { useState } from "react";
import { Alert, Button, Stack, TextField, Typography } from "@mui/material";
import useCars, { type AddCarInput } from "@/hooks/useCars";

export interface AddCarFormProps {
  onAdded?: (car: Awaited<ReturnType<AddCarInput["toString"]>>) => void;
}

type FormValues = AddCarInput;
type FieldErrors = Partial<Record<keyof FormValues, string>>;

export default function AddCarForm({ onAdded }: AddCarFormProps) {
  const { addCar, adding, addError } = useCars();
  const [values, setValues] = useState<FormValues>({
    make: "",
    model: "",
    year: 0,
    color: "",
  });
  const [errors, setErrors] = useState<FieldErrors>({});
  const [success, setSuccess] = useState(false);

  const update = (field: keyof FormValues, value: string) => {
    setSuccess(false);
    setErrors((current) => ({ ...current, [field]: undefined }));
    setValues((current) => ({
      ...current,
      [field]: field === "year" ? Number(value) : value,
    }));
  };

  const validate = (): FieldErrors => {
    const next: FieldErrors = {};
    if (!values.make.trim()) next.make = "Make is required.";
    if (!values.model.trim()) next.model = "Model is required.";
    if (!values.year || values.year < 1886) next.year = "Year is required and must be valid.";
    if (!values.color.trim()) next.color = "Color is required.";
    return next;
  };

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const nextErrors = validate();
    if (Object.keys(nextErrors).length > 0) {
      setErrors(nextErrors);
      setSuccess(false);
      return;
    }

    try {
      const car = await addCar({
        make: values.make.trim(),
        model: values.model.trim(),
        year: values.year,
        color: values.color.trim(),
      });
      setValues({ make: "", model: "", year: 0, color: "" });
      setErrors({});
      setSuccess(true);
      onAdded?.(car as never);
    } catch {
      setSuccess(false);
    }
  };

  return (
    <Stack component="form" onSubmit={submit} spacing={2} noValidate aria-labelledby="add-car-heading">
      <Typography id="add-car-heading" variant="h5" component="h2">Add Car</Typography>
      <TextField label="Make" required value={values.make} onChange={(e) => update("make", e.target.value)} error={Boolean(errors.make)} helperText={errors.make} />
      <TextField label="Model" required value={values.model} onChange={(e) => update("model", e.target.value)} error={Boolean(errors.model)} helperText={errors.model} />
      <TextField label="Year" required type="number" value={values.year || ""} onChange={(e) => update("year", e.target.value)} error={Boolean(errors.year)} helperText={errors.year} inputProps={{ min: 1886 }} />
      <TextField label="Color" required value={values.color} onChange={(e) => update("color", e.target.value)} error={Boolean(errors.color)} helperText={errors.color} />
      {addError && <Alert severity="error" role="alert">Unable to add car: {addError.message}</Alert>}
      {success && <Alert severity="success" role="status">Car added successfully.</Alert>}
      <Button type="submit" variant="contained" disabled={adding}>{adding ? "Adding…" : "Add Car"}</Button>
    </Stack>
  );
}
