import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Bot, Database, Sparkles, TrendingDown, Wrench } from "lucide-react";
import { api } from "@/services/api";
import type { Battery } from "@/types/api";
import {
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
  EmptyState,
  ProvenanceTag,
  Skeleton,
} from "@/components/ui/Primitives";
import { formatUtc } from "@/utils/cn";

export function AiAnalyticsPage() {
  const qc = useQueryClient();
  const [busyType, setBusyType] = useState<string | null>(null);

  const { data: batteries } = useQuery<Battery[]>({
    queryKey: ["batteries"],
    queryFn: async () => (await api.get("/api/v1/batteries")).data,
  });
  const battery = batteries?.[0];

  const { data: modelsRes } = useQuery<{ models: Array<Record<string, unknown>> }>({
    queryKey: ["ml-models"],
    queryFn: async () => (await api.get("/api/v1/ml/models")).data,
  });

  const { data: predictions } = useQuery<Array<Record<string, unknown>>>({
    queryKey: ["ml-predictions", battery?.id],
    queryFn: async () => (await api.get(`/api/v1/ml/predictions/${battery?.id}`)).data,
    enabled: Boolean(battery?.id),
  });

  const { data: comparison } = useQuery<Record<string, unknown>>({
    queryKey: ["ml-comparison"],
    queryFn: async () => (await api.get("/api/v1/ml/model-comparison")).data,
  });

  const runPrediction = async (kind: "anomaly" | "soh" | "rul") => {
    if (!battery) return;
    setBusyType(kind);
    try {
      const { data } = await api.post(`/api/v1/ml/predict/${kind}`, { battery_id: battery.id });
      if (data.status === "unavailable") {
        toast.warning(`${kind.toUpperCase()} unavailable: ${data.reason}`);
      } else {
        toast.success(`${kind.toUpperCase()} prediction generated (${data.applicability_status})`);
      }
      qc.invalidateQueries({ queryKey: ["ml-predictions", battery.id] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Prediction failed");
    } finally {
      setBusyType(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-secondary" /> AI Analytics Dashboard
          </h1>
          <p className="text-xs text-muted-foreground">
            Genuine ML model outputs, applicability checks, and evaluation metrics (no fabricated confidence scores)
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" disabled={!battery || busyType !== null} onClick={() => runPrediction("anomaly")}>
            {busyType === "anomaly" ? "Running..." : "Run Anomaly Check"}
          </Button>
          <Button size="sm" variant="secondary" disabled={!battery || busyType !== null} onClick={() => runPrediction("soh")}>
            {busyType === "soh" ? "Running..." : "Predict SOH"}
          </Button>
          <Button size="sm" variant="outline" disabled={!battery || busyType !== null} onClick={() => runPrediction("rul")}>
            {busyType === "rul" ? "Running..." : "Predict RUL"}
          </Button>
        </div>
      </div>

      {/* Model Status Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {(modelsRes?.models ?? []).map((m) => (
          <Card key={String(m.model_key)}>
            <CardBody className="p-4 space-y-1.5 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold uppercase">{String(m.model_key)}</span>
                <Badge variant={m.status === "active" ? "success" : "warning"}>{String(m.status)}</Badge>
              </div>
              {m.status === "active" ? (
                <>
                  <p className="font-medium">{String(m.algorithm || m.model_name)}</p>
                  <p className="text-muted-foreground font-mono">v{String(m.model_version)}</p>
                </>
              ) : (
                <p className="text-muted-foreground">{String(m.reason || "Not trained yet")}</p>
              )}
            </CardBody>
          </Card>
        ))}
      </div>

      {/* Prediction History */}
      <Card>
        <CardHeader title="Prediction History" subtitle="Experimental 2S pack scaling is explicitly tagged when trained on 1S NASA cells" />
        <CardBody>
          {(predictions ?? []).length === 0 ? (
            <EmptyState
              title="No ML predictions recorded yet"
              description="Train ML models and stream telemetry, then run Anomaly, SOH, or RUL inference above."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b text-muted-foreground">
                    <th className="py-2 pr-3">Timestamp</th>
                    <th className="py-2 pr-3">Type</th>
                    <th className="py-2 pr-3">Value</th>
                    <th className="py-2 pr-3">Anomaly Score</th>
                    <th className="py-2 pr-3">Applicability</th>
                    <th className="py-2">Notes</th>
                  </tr>
                </thead>
                <tbody>
                  {(predictions ?? []).map((p) => (
                    <tr key={String(p.id)} className="border-b last:border-0">
                      <td className="py-2 pr-3">{formatUtc(String(p.prediction_timestamp))}</td>
                      <td className="py-2 pr-3 uppercase font-semibold">{String(p.prediction_type)}</td>
                      <td className="py-2 pr-3 font-mono">{String(p.prediction_value ?? "N/A")}</td>
                      <td className="py-2 pr-3 font-mono">{String(p.anomaly_score ?? "-")}</td>
                      <td className="py-2 pr-3">
                        <Badge variant={p.applicability_status === "applicable" ? "success" : "warning"}>
                          {String(p.applicability_status)}
                        </Badge>
                      </td>
                      <td className="py-2 text-muted-foreground">{String(p.confidence_or_uncertainty || "")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardBody>
      </Card>

      {/* Model Comparison Metrics */}
      <Card>
        <CardHeader title="Evaluated Model Comparison" subtitle="Metrics populated directly from metrics.json after training" />
        <CardBody>
          <pre className="overflow-x-auto rounded-md bg-background p-3 text-xs font-mono">
            {JSON.stringify(comparison ?? { status: "unavailable" }, null, 2)}
          </pre>
        </CardBody>
      </Card>
    </div>
  );
}

export function HealthAnalysisPage() {
  const { data: batteries } = useQuery<Battery[]>({
    queryKey: ["batteries"],
    queryFn: async () => (await api.get("/api/v1/batteries")).data,
  });
  const battery = batteries?.[0];
  const { data: metricsRes, isLoading } = useQuery<{ history: Array<Record<string, unknown>> }>({
    queryKey: ["battery-metrics", battery?.id],
    queryFn: async () => (await api.get(`/api/v1/batteries/${battery?.id}/metrics`)).data,
    enabled: Boolean(battery?.id),
  });

  if (isLoading) return <Skeleton className="h-64 w-full" />;
  const hist = metricsRes?.history ?? [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold">Battery Health Analysis (SOC & SOH)</h1>
        <p className="text-xs text-muted-foreground">Distinguishes measured service-test SOH from ML-predicted SOH and Coulomb-counted SOC</p>
      </div>
      <Card>
        <CardHeader title="Throughput & Equivalent Full Cycles History" action={<ProvenanceTag kind="calculated" />} />
        <CardBody>
          {hist.length === 0 ? (
            <EmptyState title="No calculated metrics yet" description="Ingest telemetry to compute energy throughput and EFC." />
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={hist}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" />
                  <XAxis dataKey="timestamp" tick={false} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Line type="monotone" dataKey="energy_consumed_wh" name="Discharge Wh" stroke="#22C55E" dot={false} />
                  <Line type="monotone" dataKey="energy_charged_wh" name="Charge Wh" stroke="#38BDF8" dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </CardBody>
      </Card>
    </div>
  );
}

export function DegradationForecastPage() {
  const { data: batteries } = useQuery<Battery[]>({
    queryKey: ["batteries"],
    queryFn: async () => (await api.get("/api/v1/batteries")).data,
  });
  const battery = batteries?.[0];

  const { data: forecast, isLoading } = useQuery<Record<string, unknown>>({
    queryKey: ["degradation-forecast", battery?.id],
    queryFn: async () => (await api.get(`/api/v1/ml/degradation/${battery?.id}?horizon_cycles=60`)).data,
    enabled: Boolean(battery?.id),
  });

  if (isLoading) return <Skeleton className="h-64 w-full" />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold flex items-center gap-2">
          <TrendingDown className="h-5 w-5 text-warning" /> Battery Degradation Forecasting
        </h1>
        <p className="text-xs text-muted-foreground">Forecasts SOH trajectory only when sufficient measured ageing history exists</p>
      </div>
      <Card>
        <CardHeader title="SOH Trajectory & EOL Projection" />
        <CardBody>
          {forecast?.status === "insufficient_data" ? (
            <EmptyState
              title={String(forecast.message || "Insufficient historical data")}
              description={String(forecast.reason || "Record at least 3 measured capacity inspections to enable pack-specific degradation extrapolation.")}
            />
          ) : (
            <div className="space-y-3 text-xs">
              <p>Slope: <span className="font-mono font-semibold">{String(forecast?.slope_per_cycle)} %/cycle</span> | Estimated 80% Crossing Cycle: <span className="font-mono font-semibold">{String(forecast?.estimated_80pct_threshold_cycle ?? "N/A")}</span></p>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={(forecast?.forecast_points as Array<Record<string, unknown>>) || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" />
                    <XAxis dataKey="cycle" />
                    <YAxis domain={[50, 105]} unit="%" />
                    <Tooltip />
                    <Line type="monotone" dataKey="predicted_soh" name="Forecast SOH (%)" stroke="#F59E0B" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <p className="text-muted-foreground">{String(forecast?.disclaimer || "")}</p>
            </div>
          )}
        </CardBody>
      </Card>
    </div>
  );
}

export function PredictiveMaintenancePage() {
  const { data: batteries } = useQuery<Battery[]>({
    queryKey: ["batteries"],
    queryFn: async () => (await api.get("/api/v1/batteries")).data,
  });
  const battery = batteries?.[0];

  const { data: adv, isLoading } = useQuery<{
    advisory_status: string;
    reasons: string[];
    measured_soh: number | null;
    predicted_soh: number | null;
    open_alert_count: number;
    safety_note: string;
  }>({
    queryKey: ["maint-advisory", battery?.id],
    queryFn: async () => (await api.get(`/api/v1/maintenance/recommendations/${battery?.id}`)).data,
    enabled: Boolean(battery?.id),
  });

  if (isLoading) return <Skeleton className="h-52 w-full" />;
  if (!adv) return <EmptyState title="No battery selected" description="Register a battery to view advisories." />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold flex items-center gap-2">
          <Wrench className="h-5 w-5 text-primary" /> AI Predictive Maintenance Engine
        </h1>
        <p className="text-xs text-muted-foreground">Combines rule-based limits, open alerts, measured capacity, and ML outputs</p>
      </div>
      <Card>
        <CardHeader
          title={adv.advisory_status}
          subtitle={`Open alerts: ${adv.open_alert_count} | Measured SOH: ${adv.measured_soh ?? "N/A"}% | Predicted SOH: ${adv.predicted_soh ?? "N/A"}%`}
          action={<Badge variant={adv.advisory_status === "Normal operation" ? "success" : "warning"}>{adv.advisory_status}</Badge>}
        />
        <CardBody className="space-y-3 text-sm">
          <ul className="list-disc pl-5 space-y-1 text-xs">
            {adv.reasons.map((r, i) => (
              <li key={i}>{r}</li>
            ))}
          </ul>
          <p className="rounded-md border bg-surface p-3 text-xs text-muted-foreground">{adv.safety_note}</p>
        </CardBody>
      </Card>
    </div>
  );
}

export function MlModelsPage() {
  const { data, isLoading } = useQuery<{ models: Array<Record<string, unknown>> }>({
    queryKey: ["ml-models"],
    queryFn: async () => (await api.get("/api/v1/ml/models")).data,
  });

  if (isLoading) return <Skeleton className="h-64 w-full" />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold flex items-center gap-2">
          <Bot className="h-5 w-5 text-secondary" /> ML Model Management & Registry
        </h1>
        <p className="text-xs text-muted-foreground">SHA-256 verified model artifacts, versions, feature schemas, and documented limitations</p>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {(data?.models ?? []).map((m) => (
          <Card key={String(m.model_key)}>
            <CardHeader
              title={`${String(m.model_key).toUpperCase()} Model`}
              subtitle={String(m.algorithm || m.reason || "")}
              action={<Badge variant={m.status === "active" ? "success" : "warning"}>{String(m.status)}</Badge>}
            />
            <CardBody className="space-y-2 text-xs">
              {m.status === "active" ? (
                <>
                  <p>Version: <span className="font-mono">{String(m.model_version)}</span></p>
                  <p>Dataset: <span className="font-mono">{String(m.dataset_name)}</span></p>
                  <p className="font-mono break-all text-muted-foreground">SHA-256: {String(m.artifact_checksum)}</p>
                  <p>Features: <span className="font-mono">{Array.isArray(m.feature_names) ? m.feature_names.join(", ") : ""}</span></p>
                  <pre className="rounded bg-background p-2 font-mono overflow-x-auto">
                    {JSON.stringify(m.evaluation_metrics, null, 2)}
                  </pre>
                </>
              ) : (
                <p className="text-muted-foreground">{String(m.reason)}</p>
              )}
            </CardBody>
          </Card>
        ))}
      </div>
    </div>
  );
}

export function DatasetInfoPage() {
  const { data, isLoading } = useQuery<Record<string, unknown>>({
    queryKey: ["ml-dataset-info"],
    queryFn: async () => (await api.get("/api/v1/ml/dataset/info")).data,
  });

  if (isLoading) return <Skeleton className="h-64 w-full" />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold flex items-center gap-2">
          <Database className="h-5 w-5 text-primary" /> Training Dataset Information
        </h1>
        <p className="text-xs text-muted-foreground">Primary dataset manifest, attribution, and file schema summary</p>
      </div>
      <Card>
        <CardHeader title="NASA Battery Dataset Manifest" subtitle="patrickfleith/nasa-battery-dataset" />
        <CardBody>
          <pre className="overflow-x-auto rounded-md bg-background p-4 text-xs font-mono">
            {JSON.stringify(data ?? {}, null, 2)}
          </pre>
        </CardBody>
      </Card>
    </div>
  );
}
