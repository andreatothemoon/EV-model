import { useEffect, useMemo, useState } from "react";
import {
  Box,
  Button,
  Container,
  Drawer,
  FormControl,
  InputLabel,
  MenuItem,
  Select,
  Stack,
  Typography,
  Alert,
  Paper,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
} from "@mui/material";
import { useReactTable, ColumnDef, getCoreRowModel } from "@tanstack/react-table";

const API_BASE = "http://localhost:8000";

type Score = {
  id: number;
  parameter_key: string;
  value: number;
};

type Feature = {
  id: number;
  title: string;
  description?: string | null;
  external_id?: string | null;
  effort: number;
  scores: Score[];
  ev: number | null;
};

type Model = {
  id: number;
  name: string;
  weights: Record<string, number>;
  is_active: boolean;
};

type EVBreakdown = {
  feature_id: number;
  effort: number;
  ev: number;
  numerator: number;
  components: {
    parameter_key: string;
    score: number;
    weight: number;
    weighted_log: number;
  }[];
};

type CSVPreviewRow = {
  row_number: number;
  data: Record<string, string>;
  errors: string[];
};

type CSVPreviewResponse = {
  rows: CSVPreviewRow[];
  has_errors: boolean;
};

const scoreOptions = [1, 2, 3, 4, 5];

export default function App() {
  const [features, setFeatures] = useState<Feature[]>([]);
  const [model, setModel] = useState<Model | null>(null);
  const [selectedFeature, setSelectedFeature] = useState<Feature | null>(null);
  const [breakdown, setBreakdown] = useState<EVBreakdown | null>(null);
  const [preview, setPreview] = useState<CSVPreviewResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadData = async () => {
    try {
      const modelsResponse = await fetch(`${API_BASE}/models`);
      const modelsData: Model[] = await modelsResponse.json();
      const active = modelsData.find((item) => item.is_active) ?? null;
      setModel(active);
      const featureResponse = await fetch(`${API_BASE}/features`);
      const featureData = await featureResponse.json();
      setFeatures(featureData.items);
    } catch (err) {
      setError("Failed to load data. Is the backend running?");
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const parameterKeys = useMemo(() => Object.keys(model?.weights ?? {}), [model]);

  const handleScoreChange = async (featureId: number, key: string, value: number) => {
    await fetch(`${API_BASE}/scores/bulk`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ items: [{ feature_id: featureId, parameter_key: key, value }] }),
    });
    await loadData();
  };

  const handleEffortChange = async (featureId: number, value: number) => {
    await fetch(`${API_BASE}/features/${featureId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ effort: value }),
    });
    await loadData();
  };

  const handleExplain = async (feature: Feature) => {
    setSelectedFeature(feature);
    const response = await fetch(`${API_BASE}/features/${feature.id}/ev`);
    const data = await response.json();
    setBreakdown(data);
  };

  const handleCSVPreview = async (file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    const response = await fetch(`${API_BASE}/csv/import/preview`, {
      method: "POST",
      body: formData,
    });
    const data = await response.json();
    setPreview(data);
  };

  const handleCSVCommit = async (file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    await fetch(`${API_BASE}/csv/import/commit`, {
      method: "POST",
      body: formData,
    });
    setPreview(null);
    await loadData();
  };

  const handleExport = async () => {
    const response = await fetch(`${API_BASE}/csv/export`);
    const csv = await response.text();
    const blob = new Blob([csv], { type: "text/csv" });
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "ev-backlog.csv";
    link.click();
    window.URL.revokeObjectURL(url);
  };

  const columns = useMemo<ColumnDef<Feature>[]>(() => {
    return [
      {
        header: "Feature",
        accessorKey: "title",
      },
      {
        header: "External ID",
        accessorKey: "external_id",
      },
      {
        header: "Effort",
        cell: ({ row }) => (
          <FormControl size="small" fullWidth>
            <Select
              value={row.original.effort}
              onChange={(event) => handleEffortChange(row.original.id, Number(event.target.value))}
            >
              {scoreOptions.map((option) => (
                <MenuItem key={option} value={option}>
                  {option}
                </MenuItem>
              ))}
            </Select>
          </FormControl>
        ),
      },
      ...parameterKeys.map((key) => ({
        header: key,
        cell: ({ row }: { row: { original: Feature } }) => {
          const existing = row.original.scores.find((score) => score.parameter_key === key);
          return (
            <FormControl size="small" fullWidth>
              <Select
                value={existing?.value ?? ""}
                displayEmpty
                onChange={(event) =>
                  handleScoreChange(row.original.id, key, Number(event.target.value))
                }
              >
                <MenuItem value="" disabled>
                  Select
                </MenuItem>
                {scoreOptions.map((option) => (
                  <MenuItem key={option} value={option}>
                    {option}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
          );
        },
      })),
      {
        header: "EV",
        accessorKey: "ev",
        cell: ({ row }) => row.original.ev?.toFixed(3) ?? "-",
      },
      {
        header: "Explain",
        cell: ({ row }) => (
          <Button variant="outlined" size="small" onClick={() => handleExplain(row.original)}>
            Explain
          </Button>
        ),
      },
    ];
  }, [parameterKeys]);

  const table = useReactTable({ data: features, columns, getCoreRowModel: getCoreRowModel() });

  return (
    <Container sx={{ py: 4 }} maxWidth="xl">
      <Stack spacing={3}>
        <Box>
          <Typography variant="h4">EV Backlog</Typography>
          <Typography color="text.secondary">
            Weighted multiplicative EV model · Server-side scoring
          </Typography>
        </Box>

        {error && <Alert severity="error">{error}</Alert>}

        <Stack direction={{ xs: "column", md: "row" }} spacing={2} alignItems="center">
          <Button variant="contained" component="label">
            CSV Import Preview
            <input
              type="file"
              hidden
              accept=".csv"
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) {
                  handleCSVPreview(file);
                }
              }}
            />
          </Button>
          <Button variant="outlined" onClick={handleExport}>
            CSV Export
          </Button>
          {model && (
            <Typography color="text.secondary">
              Active model: {model.name} · Weights {JSON.stringify(model.weights)}
            </Typography>
          )}
        </Stack>

        {preview && (
          <Paper sx={{ p: 2 }}>
            <Stack spacing={2}>
              <Typography variant="h6">CSV Preview</Typography>
              {preview.has_errors ? (
                <Alert severity="warning">Resolve errors before committing.</Alert>
              ) : (
                <Alert severity="success">Ready to commit.</Alert>
              )}
              <Stack spacing={1}>
                {preview.rows.map((row) => (
                  <Box key={row.row_number}>
                    <Typography variant="body2">
                      Row {row.row_number}: {row.errors.length ? row.errors.join(", ") : "OK"}
                    </Typography>
                  </Box>
                ))}
              </Stack>
              <Button
                variant="contained"
                disabled={preview.has_errors}
                component="label"
              >
                Commit CSV
                <input
                  type="file"
                  hidden
                  accept=".csv"
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    if (file) {
                      handleCSVCommit(file);
                    }
                  }}
                />
              </Button>
            </Stack>
          </Paper>
        )}

        <TableContainer component={Paper}>
          <Table>
            <TableHead>
              {table.getHeaderGroups().map((headerGroup) => (
                <TableRow key={headerGroup.id}>
                  {headerGroup.headers.map((header) => (
                    <TableCell key={header.id}>
                      {header.isPlaceholder
                        ? null
                        : header.column.columnDef.header?.toString()}
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            </TableHead>
            <TableBody>
              {table.getRowModel().rows.map((row) => (
                <TableRow key={row.id}>
                  {row.getVisibleCells().map((cell) => (
                    <TableCell key={cell.id}>
                      {cell.column.columnDef.cell
                        ? cell.column.columnDef.cell(cell.getContext())
                        : cell.getValue()?.toString()}
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      </Stack>

      <Drawer
        anchor="right"
        open={Boolean(selectedFeature)}
        onClose={() => setSelectedFeature(null)}
      >
        <Box sx={{ width: 360, p: 3 }}>
          <Typography variant="h6">Explain EV</Typography>
          {breakdown ? (
            <Stack spacing={2} sx={{ mt: 2 }}>
              <Typography>EV: {breakdown.ev.toFixed(3)}</Typography>
              <Typography>Numerator: {breakdown.numerator.toFixed(3)}</Typography>
              <Typography>Effort: {breakdown.effort}</Typography>
              {breakdown.components.map((component) => (
                <Box key={component.parameter_key}>
                  <Typography variant="subtitle2">{component.parameter_key}</Typography>
                  <Typography variant="body2">
                    Score {component.score} · Weight {component.weight} · Weighted log {component.weighted_log}
                  </Typography>
                </Box>
              ))}
            </Stack>
          ) : (
            <Typography sx={{ mt: 2 }}>No data.</Typography>
          )}
        </Box>
      </Drawer>
    </Container>
  );
}
