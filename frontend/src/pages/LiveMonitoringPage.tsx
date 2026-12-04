import React, { useCallback, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/services/api";
import { useBatterySocket } from "@/hooks/useBatterySocket";
import type { Battery, TelemetryPoint } from "@/types/api";
import { Badge, Card, CardBody, CardHeader, EmptyState, Skeleton } from "@/components/ui/Primitives";
import { PowerChart, TemperatureSocChart, VoltageCurrentChart } from "@/components/charts/TelemetryCharts";
import { formatUtc } from "@/utils/cn";

export function LiveMonitoringPage() {
  const qc = useQueryClient();
  const [source, setSource] = useState<"all" | "hardware" | "simulator">("all");
  const { data: batteries, isLoading } = useQuery<Battery[]>({
    queryKey: ["batteries"],
    queryFn: async () => (await api.get("/api/v1/batteries")).data,
  });
  const battery = batteries?.[0];

  const { data: history } = useQuery<TelemetryPoint[]>({
    queryKey: ["live-history", battery?.id, source],
    queryFn: async () =>
      (await api.get(`/api/v1/telemetry/${battery?.id}/history?range_preset=15m&data_source=${source}&limit=100`)).data,
    enabled: Boolean(battery?.id),
    refetchInterval: 4000,
  });

  const { data: summary } = useQuery<Record<string, unknown>>({
    queryKey: ["telemetry-summary", battery?.id, source],
    queryFn: async () =>
      (await api.get(`/api/v1/telemetry/${battery?.id}/summary?data_source=${source}`)).data,
    enabled: Boolean(battery?.id),
    refetchInterval: 6000,
  });

  const onWs = useCallback(() => {
    qc.invalidateQueries({ queryKey: ["live-history", battery?.id] });
    qc.invalidateQueries({ queryKey: ["telemetry-summary", battery?.id] });
  }, [battery?.id, qc]);

  const { wsState } = useBatterySocket(battery?.id, onWs);

  if (isLoading) return <Skeleton className="h-80 w-full" />;
  if (!battery) return <EmptyState title="No battery found" description="Register a battery first." />;

  const points = history ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Live Battery Monitoring</h1>
          <p className="text-xs text-muted-foreground">
            Pack {battery.battery_code} • {battery.nominal_voltage}V / {battery.rated_capacity_ah}Ah
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={source}
            onChange={(e) => setSource(e.target.value as typeof source)}
            className="h-8 rounded-md border bg-card px-2.5 text-xs"
          >
            <option value="all">All Live Sources</option>
            <option value="hardware">Hardware (ESP32)</option>
            <option value="simulator">Simulator</option>
          </select>
          <Badge variant={wsState === "connected" ? "success" : "warning"}>WebSocket: {wsState}</Badge>
        </div>
      </div>

      {summary && (
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3">
          {[
            ["Avg Voltage", summary.average_voltage_v != null ? `${summary.average_voltage_v} V` : "N/A"],
            ["Min Voltage", summary.minimum_voltage_v != null ? `${summary.minimum_voltage_v} V` : "N/A"],
            ["Peak Current", summary.peak_current_a != null ? `${summary.peak_current_a} A` : "N/A"],
            ["Max Temp", summary.maximum_temperature_c != null ? `${summary.maximum_temperature_c} °C` : "N/A"],
            ["Voltage Sag", summary.voltage_sag_v != null ? `${summary.voltage_sag_v} V` : "N/A"],
            ["Motor Run", `${summary.motor_running_duration_sec ?? 0} s`],
          ].map(([k, v]) => (
            <Card key={String(k)}>
              <CardBody className="p-3">
                <p className="text-[11px] text-muted-foreground">{k}</p>
                <p className="mt-1 text-sm font-bold font-mono">{String(v)}</p>
              </CardBody>
            </Card>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card>
          <CardHeader title="Voltage & Current Stream" />
          <CardBody>
            {points.length ? <VoltageCurrentChart data={points} /> : <EmptyState title="No live points" description="Stream telemetry via simulator or ESP32." />}
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Thermal & SOC Stream" />
          <CardBody>
            {points.length ? <TemperatureSocChart data={points} /> : <EmptyState title="No live points" description="Waiting for samples." />}
          </CardBody>
        </Card>
      </div>

      <Card>
        <CardHeader title="Power Profile (W)" />
        <CardBody>
          {points.length ? <PowerChart data={points} /> : <EmptyState title="No power data" description="Waiting for samples." />}
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="Latest Telemetry Frames" subtitle="Most recent 15 samples (UTC)" />
        <CardBody className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b text-muted-foreground">
                <th className="py-2 pr-3">Timestamp</th>
                <th className="py-2 pr-3">Voltage</th>
                <th className="py-2 pr-3">Current</th>
                <th className="py-2 pr-3">Power</th>
                <th className="py-2 pr-3">Batt Temp</th>
                <th className="py-2 pr-3">SOC</th>
                <th className="py-2 pr-3">Motor</th>
                <th className="py-2 pr-3">Sensor</th>
                <th className="py-2">Source</th>
              </tr>
            </thead>
            <tbody>
              {[...points].reverse().slice(0, 15).map((p) => (
                <tr key={p.id} className="border-b last:border-0 font-mono">
                  <td className="py-2 pr-3 font-sans">{formatUtc(p.timestamp)}</td>
                  <td className="py-2 pr-3">{p.voltage_v?.toFixed(3) ?? "N/A"} V</td>
                  <td className="py-2 pr-3">{p.current_a?.toFixed(3) ?? "N/A"} A</td>
                  <td className="py-2 pr-3">{p.power_w?.toFixed(2) ?? "N/A"} W</td>
                  <td className="py-2 pr-3">{p.battery_temperature_c?.toFixed(1) ?? "N/A"} °C</td>
                  <td className="py-2 pr-3">{p.soc_percent?.toFixed(1) ?? "N/A"}%</td>
                  <td className="py-2 pr-3 font-sans capitalize">{p.motor_status}</td>
                  <td className="py-2 pr-3 font-sans">{p.sensor_status}</td>
                  <td className="py-2 font-sans">
                    <Badge variant={p.data_source === "hardware" ? "success" : "info"}>{p.data_source}</Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardBody>
      </Card>
    </div>
  );
}
