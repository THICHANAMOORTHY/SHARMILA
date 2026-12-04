import React, { useCallback, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Activity, AlertTriangle, BatteryCharging, Cpu, Flame, Gauge, Zap } from "lucide-react";
import { api } from "@/services/api";
import { useBatterySocket, type WsEventMessage } from "@/hooks/useBatterySocket";
import type { AlertItem, Battery, BatteryMetric, LifecycleEvent, TelemetryPoint } from "@/types/api";
import {
  Badge,
  Card,
  CardBody,
  CardHeader,
  EmptyState,
  ErrorState,
  ProvenanceTag,
  Skeleton,
} from "@/components/ui/Primitives";
import { BatteryIllustration } from "@/components/battery/BatteryIllustration";
import { PowerChart, TemperatureSocChart, VoltageCurrentChart } from "@/components/charts/TelemetryCharts";
import { formatUtc } from "@/utils/cn";

export function OverviewDashboardPage() {
  const qc = useQueryClient();
  const [rangePreset, setRangePreset] = useState<"15m" | "1h" | "24h" | "7d">("1h");
  const [sourceFilter, setSourceFilter] = useState<"all" | "hardware" | "simulator" | "replay">("all");
  const [selectedBatteryId, setSelectedBatteryId] = useState<string>("");

  const { data: batteries, isLoading: loadingBatteries, error: batteriesErr, refetch } = useQuery<Battery[]>({
    queryKey: ["batteries"],
    queryFn: async () => (await api.get("/api/v1/batteries")).data,
  });

  const activeBattery =
    batteries?.find((b) => b.id === selectedBatteryId) ?? batteries?.[0];

  const { data: latestRes } = useQuery<{
    telemetry: TelemetryPoint | null;
    metrics: BatteryMetric | null;
    stale: boolean;
  }>({
    queryKey: ["telemetry-latest", activeBattery?.id, sourceFilter],
    queryFn: async () =>
      (await api.get(`/api/v1/telemetry/${activeBattery?.id}/latest?data_source=${sourceFilter}`)).data,
    enabled: Boolean(activeBattery?.id),
    refetchInterval: 8000,
  });

  const { data: history } = useQuery<TelemetryPoint[]>({
    queryKey: ["telemetry-history", activeBattery?.id, rangePreset, sourceFilter],
    queryFn: async () =>
      (
        await api.get(
          `/api/v1/telemetry/${activeBattery?.id}/history?range_preset=${rangePreset}&data_source=${sourceFilter}&limit=200`
        )
      ).data,
    enabled: Boolean(activeBattery?.id),
    refetchInterval: 10000,
  });

  const { data: advisory } = useQuery<{ advisory_status: string; reasons: string[] }>({
    queryKey: ["maint-advisory", activeBattery?.id],
    queryFn: async () => (await api.get(`/api/v1/maintenance/recommendations/${activeBattery?.id}`)).data,
    enabled: Boolean(activeBattery?.id),
  });

  const { data: lifecycle } = useQuery<LifecycleEvent[]>({
    queryKey: ["lifecycle", activeBattery?.id],
    queryFn: async () => (await api.get(`/api/v1/lifecycle/${activeBattery?.id}`)).data,
    enabled: Boolean(activeBattery?.id),
  });

  const { data: alerts } = useQuery<AlertItem[]>({
    queryKey: ["alerts", activeBattery?.id],
    queryFn: async () => (await api.get(`/api/v1/alerts?battery_id=${activeBattery?.id}&limit=5`)).data,
    enabled: Boolean(activeBattery?.id),
  });

  const handleWsEvent = useCallback(
    (_msg: WsEventMessage) => {
      qc.invalidateQueries({ queryKey: ["telemetry-latest", activeBattery?.id] });
      qc.invalidateQueries({ queryKey: ["telemetry-history", activeBattery?.id] });
      qc.invalidateQueries({ queryKey: ["alerts", activeBattery?.id] });
    },
    [activeBattery?.id, qc]
  );

  const { wsState } = useBatterySocket(activeBattery?.id, handleWsEvent);

  if (loadingBatteries) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-10 w-64" />
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <Skeleton className="h-28" />
          <Skeleton className="h-28" />
          <Skeleton className="h-28" />
          <Skeleton className="h-28" />
        </div>
        <Skeleton className="h-72" />
      </div>
    );
  }

  if (batteriesErr) {
    return <ErrorState message={(batteriesErr as Error).message} onRetry={() => refetch()} />;
  }

  if (!activeBattery) {
    return (
      <EmptyState
        title="No battery registered yet"
        description="Register a battery pack or sign in as Administrator/Manufacturer to begin monitoring."
        action={
          <Link to="/batteries" className="text-sm font-medium text-primary hover:underline">
            Go to Battery Inventory →
          </Link>
        }
      />
    );
  }

  const tel = latestRes?.telemetry ?? null;
  const met = latestRes?.metrics ?? null;
  const stale = latestRes?.stale ?? true;
  const points = history ?? [];

  return (
    <div className="space-y-6">
      {/* Header & Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Battery Operations Overview</h1>
          <p className="text-xs text-muted-foreground">
            Real-time lifecycle monitoring, analytics, and predictive health summary
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {batteries && batteries.length > 1 && (
            <select
              value={activeBattery.id}
              onChange={(e) => setSelectedBatteryId(e.target.value)}
              className="h-8 rounded-md border bg-card px-2.5 text-xs"
            >
              {batteries.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.battery_code} ({b.lifecycle_stage})
                </option>
              ))}
            </select>
          )}
          <select
            value={sourceFilter}
            onChange={(e) => setSourceFilter(e.target.value as typeof sourceFilter)}
            className="h-8 rounded-md border bg-card px-2.5 text-xs"
            aria-label="Data source filter"
          >
            <option value="all">All Sources</option>
            <option value="hardware">Hardware Only</option>
            <option value="simulator">Simulator Only</option>
            <option value="replay">Replay Only</option>
          </select>
          <div className="flex rounded-md border bg-card p-0.5 text-xs">
            {(["15m", "1h", "24h", "7d"] as const).map((r) => (
              <button
                key={r}
                type="button"
                onClick={() => setRangePreset(r)}
                className={`rounded px-2 py-1 ${rangePreset === r ? "bg-primary text-primary-foreground font-medium" : "text-muted-foreground hover:text-foreground"}`}
              >
                {r}
              </button>
            ))}
          </div>
          <Badge variant={wsState === "connected" ? "success" : "outline"}>
            WS: {wsState}
          </Badge>
          <Badge variant={!stale ? "success" : "warning"}>
            {!stale ? "Telemetry Live" : tel ? "Telemetry Stale" : "No Telemetry"}
          </Badge>
        </div>
      </div>

      {/* Battery Illustration + Primary KPIs */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-1">
          <BatteryIllustration
            batteryCode={activeBattery.battery_code}
            socPercent={met?.estimated_soc ?? tel?.soc_percent ?? null}
            voltageV={tel?.voltage_v ?? null}
            currentA={tel?.current_a ?? null}
            temperatureC={tel?.battery_temperature_c ?? null}
            motorStatus={tel?.motor_status ?? "unknown"}
            dataSource={tel?.data_source}
          />
        </div>

        <div className="lg:col-span-2 grid grid-cols-2 sm:grid-cols-3 gap-3">
          <Card>
            <CardBody className="p-4">
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>Current / Power</span>
                <Zap className="h-3.5 w-3.5 text-secondary" />
              </div>
              <p className="mt-1.5 text-lg font-bold font-mono tabular-nums">
                {tel?.current_a !== null && tel?.current_a !== undefined ? `${tel.current_a.toFixed(2)} A` : "N/A"}
              </p>
              <div className="mt-1 flex items-center justify-between text-[11px] text-muted-foreground">
                <span>{tel?.power_w !== null && tel?.power_w !== undefined ? `${tel.power_w.toFixed(2)} W` : "N/A"}</span>
                <ProvenanceTag kind="calculated" />
              </div>
            </CardBody>
          </Card>

          <Card>
            <CardBody className="p-4">
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>State of Health</span>
                <BatteryCharging className="h-3.5 w-3.5 text-primary" />
              </div>
              <p className="mt-1.5 text-lg font-bold font-mono tabular-nums">
                {met?.measured_soh !== null && met?.measured_soh !== undefined
                  ? `${met.measured_soh.toFixed(1)}%`
                  : met?.predicted_soh !== null && met?.predicted_soh !== undefined
                  ? `${met.predicted_soh.toFixed(1)}%`
                  : "Unmeasured"}
              </p>
              <div className="mt-1 flex items-center justify-between text-[11px] text-muted-foreground">
                <span>{met?.measured_soh !== null && met?.measured_soh !== undefined ? "Lab/Service" : "ML Est."}</span>
                <ProvenanceTag kind={met?.measured_soh != null ? "measured" : "predicted"} />
              </div>
            </CardBody>
          </Card>

          <Card>
            <CardBody className="p-4">
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>Energy Consumed</span>
                <Gauge className="h-3.5 w-3.5 text-primary" />
              </div>
              <p className="mt-1.5 text-lg font-bold font-mono tabular-nums">
                {met ? `${met.energy_consumed_wh.toFixed(3)} Wh` : "0.000 Wh"}
              </p>
              <div className="mt-1 flex items-center justify-between text-[11px] text-muted-foreground">
                <span>EFC: {met ? met.equivalent_full_cycles.toFixed(3) : "0.000"}</span>
                <ProvenanceTag kind="calculated" />
              </div>
            </CardBody>
          </Card>

          <Card>
            <CardBody className="p-4">
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>Ambient / Humidity</span>
                <Flame className="h-3.5 w-3.5 text-warning" />
              </div>
              <p className="mt-1.5 text-lg font-bold font-mono tabular-nums">
                {tel?.ambient_temperature_c != null ? `${tel.ambient_temperature_c.toFixed(1)} °C` : "N/A"}
              </p>
              <div className="mt-1 flex items-center justify-between text-[11px] text-muted-foreground">
                <span>RH: {tel?.humidity_percent != null ? `${tel.humidity_percent.toFixed(0)}%` : "N/A"}</span>
                <ProvenanceTag kind={tel?.data_source === "simulator" ? "simulated" : "measured"} />
              </div>
            </CardBody>
          </Card>

          <Card>
            <CardBody className="p-4">
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>Lifecycle Stage</span>
                <Activity className="h-3.5 w-3.5 text-secondary" />
              </div>
              <p className="mt-1.5 text-sm font-semibold">{activeBattery.lifecycle_stage}</p>
              <p className="mt-1 text-[11px] text-muted-foreground capitalize">
                Status: {activeBattery.operational_status}
              </p>
            </CardBody>
          </Card>

          <Card>
            <CardBody className="p-4">
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>Maintenance Advisory</span>
                <Cpu className="h-3.5 w-3.5 text-warning" />
              </div>
              <p className="mt-1.5 text-sm font-semibold">{advisory?.advisory_status ?? "Evaluating..."}</p>
              <Link to="/predictive-maintenance" className="mt-1 inline-block text-[11px] text-secondary hover:underline">
                View diagnostics →
              </Link>
            </CardBody>
          </Card>
        </div>
      </div>

      {/* Telemetry Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card>
          <CardHeader title="Voltage & Current vs Time" subtitle={`Showing ${points.length} samples (${rangePreset})`} />
          <CardBody>
            {points.length === 0 ? (
              <EmptyState
                title="No telemetry in selected window"
                description="Start the Battery Simulator or connect the ESP32 node to view live charts."
              />
            ) : (
              <VoltageCurrentChart data={points} />
            )}
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Temperature & SOC vs Time" subtitle="Coulomb counting SOC with uncertainty tracking" />
          <CardBody>
            {points.length === 0 ? (
              <EmptyState title="No telemetry in selected window" description="Waiting for incoming samples." />
            ) : (
              <TemperatureSocChart data={points} />
            )}
          </CardBody>
        </Card>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="lg:col-span-1">
          <CardHeader title="Instantaneous Power (W)" subtitle="P = V × I" />
          <CardBody>
            {points.length === 0 ? (
              <EmptyState title="No power samples" description="Start simulator to stream power draw." />
            ) : (
              <PowerChart data={points} />
            )}
          </CardBody>
        </Card>

        <Card className="lg:col-span-1">
          <CardHeader
            title="Recent Alerts"
            action={<Link to="/alerts" className="text-xs text-secondary hover:underline">Manage</Link>}
          />
          <CardBody className="space-y-2">
            {(alerts ?? []).length === 0 ? (
              <p className="text-xs text-muted-foreground">No alerts recorded for this battery.</p>
            ) : (
              (alerts ?? []).map((a) => (
                <div key={a.id} className="rounded-md border p-2.5 text-xs space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold flex items-center gap-1">
                      <AlertTriangle className="h-3.5 w-3.5 text-warning" /> {a.alert_type}
                    </span>
                    <Badge variant={a.severity === "critical" ? "critical" : a.severity === "warning" ? "warning" : "info"}>
                      {a.severity}
                    </Badge>
                  </div>
                  <p className="text-muted-foreground">{a.message}</p>
                </div>
              ))
            )}
          </CardBody>
        </Card>

        <Card className="lg:col-span-1">
          <CardHeader
            title="Latest Lifecycle Event"
            action={<Link to="/lifecycle" className="text-xs text-secondary hover:underline">Timeline</Link>}
          />
          <CardBody className="space-y-2 text-xs">
            {(lifecycle ?? []).length === 0 ? (
              <p className="text-muted-foreground">No lifecycle events recorded.</p>
            ) : (
              (lifecycle ?? []).slice(0, 3).map((ev) => (
                <div key={ev.id} className="rounded-md border p-2.5 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold">{ev.event_type}</span>
                    <Badge variant="outline">{ev.new_stage || "-"}</Badge>
                  </div>
                  <p className="text-muted-foreground font-mono truncate">SHA-256: {ev.record_hash}</p>
                  <p className="text-muted-foreground">{formatUtc(ev.event_timestamp)}</p>
                </div>
              ))
            )}
            <p className="pt-1 text-[11px] text-muted-foreground">Blockchain verification not enabled.</p>
          </CardBody>
        </Card>
      </div>
    </div>
  );
}
