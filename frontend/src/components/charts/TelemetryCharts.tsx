import React from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { TelemetryPoint } from "@/types/api";

function fmtTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export function VoltageCurrentChart({ data }: { data: TelemetryPoint[] }) {
  const chartData = data.map((p) => ({
    time: fmtTime(p.timestamp),
    voltage: p.voltage_v,
    current: p.current_a,
  }));

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={chartData}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" />
          <XAxis dataKey="time" tick={{ fontSize: 11 }} minTickGap={24} />
          <YAxis yAxisId="v" tick={{ fontSize: 11 }} domain={["auto", "auto"]} unit="V" />
          <YAxis yAxisId="i" orientation="right" tick={{ fontSize: 11 }} domain={["auto", "auto"]} unit="A" />
          <Tooltip
            contentStyle={{
              backgroundColor: "#111827",
              border: "1px solid #334155",
              borderRadius: "0.5rem",
              fontSize: "12px",
              color: "#F8FAFC",
            }}
          />
          <Legend wrapperStyle={{ fontSize: "12px" }} />
          <Line yAxisId="v" type="monotone" dataKey="voltage" name="Voltage (V)" stroke="#22C55E" strokeWidth={2} dot={false} />
          <Line yAxisId="i" type="monotone" dataKey="current" name="Current (A)" stroke="#38BDF8" strokeWidth={2} dot={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function TemperatureSocChart({ data }: { data: TelemetryPoint[] }) {
  const chartData = data.map((p) => ({
    time: fmtTime(p.timestamp),
    battTemp: p.battery_temperature_c,
    ambientTemp: p.ambient_temperature_c,
    soc: p.soc_percent,
  }));

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={chartData}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" />
          <XAxis dataKey="time" tick={{ fontSize: 11 }} minTickGap={24} />
          <YAxis yAxisId="t" tick={{ fontSize: 11 }} unit="°C" />
          <YAxis yAxisId="s" orientation="right" domain={[0, 100]} tick={{ fontSize: 11 }} unit="%" />
          <Tooltip
            contentStyle={{
              backgroundColor: "#111827",
              border: "1px solid #334155",
              borderRadius: "0.5rem",
              fontSize: "12px",
              color: "#F8FAFC",
            }}
          />
          <Legend wrapperStyle={{ fontSize: "12px" }} />
          <Area yAxisId="s" type="monotone" dataKey="soc" name="SOC (%)" stroke="#22C55E" fill="#22C55E" fillOpacity={0.14} strokeWidth={2} />
          <Line yAxisId="t" type="monotone" dataKey="battTemp" name="Battery Temp (°C)" stroke="#F59E0B" strokeWidth={2} dot={false} />
          <Line yAxisId="t" type="monotone" dataKey="ambientTemp" name="Ambient Temp (°C)" stroke="#94A3B8" strokeWidth={1.5} dot={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

export function PowerChart({ data }: { data: TelemetryPoint[] }) {
  const chartData = data.map((p) => ({
    time: fmtTime(p.timestamp),
    power: p.power_w,
  }));

  return (
    <div className="h-56 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={chartData}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" />
          <XAxis dataKey="time" tick={{ fontSize: 11 }} minTickGap={24} />
          <YAxis tick={{ fontSize: 11 }} unit="W" />
          <Tooltip
            contentStyle={{
              backgroundColor: "#111827",
              border: "1px solid #334155",
              borderRadius: "0.5rem",
              fontSize: "12px",
              color: "#F8FAFC",
            }}
          />
          <Area type="monotone" dataKey="power" name="Power (W)" stroke="#38BDF8" fill="#38BDF8" fillOpacity={0.18} strokeWidth={2} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
