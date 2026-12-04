import React from "react";
import { Cpu, Gauge, Thermometer } from "lucide-react";
import { Badge } from "@/components/ui/Primitives";

interface BatteryIllustrationProps {
  batteryCode: string;
  socPercent: number | null;
  voltageV: number | null;
  currentA: number | null;
  temperatureC: number | null;
  motorStatus: string;
  dataSource?: string;
}

export function BatteryIllustration({
  batteryCode,
  socPercent,
  voltageV,
  currentA,
  temperatureC,
  motorStatus,
  dataSource,
}: BatteryIllustrationProps) {
  const soc = Math.max(0, Math.min(100, socPercent ?? 0));
  const fillColor = soc <= 15 ? "#EF4444" : soc <= 35 ? "#F59E0B" : "#22C55E";
  const fillHeight = (soc / 100) * 112;
  const fillY = 148 - fillHeight;
  const isCharging = currentA !== null && currentA < -0.02;

  return (
    <div className="flex flex-col sm:flex-row items-center gap-6 rounded-lg border bg-surface/60 p-4">
      <svg
        viewBox="0 0 140 175"
        className="h-40 w-32 shrink-0"
        aria-label={`Battery pack ${batteryCode} SOC ${socPercent ?? "unknown"} percent`}
      >
        {/* Terminal cap */}
        <rect x="46" y="10" width="48" height="12" rx="4" fill="#38BDF8" opacity="0.85" />
        {/* Outer pack casing */}
        <rect x="24" y="24" width="92" height="136" rx="12" fill="#0B1120" stroke="#334155" strokeWidth="3" />
        {/* 2S internal cell divider */}
        <line x1="28" y1="92" x2="112" y2="92" stroke="#1E293B" strokeWidth="2" strokeDasharray="4 4" />
        {/* SOC level */}
        <rect x="32" y="36" width="76" height="112" rx="6" fill="#111827" />
        {socPercent !== null && (
          <rect x="32" y={fillY} width="76" height={fillHeight} rx="6" fill={fillColor} opacity="0.9" />
        )}
        {/* Percentage readout */}
        <text
          x="70"
          y="96"
          textAnchor="middle"
          fill="#F8FAFC"
          fontSize="18"
          fontWeight="700"
          fontFamily="JetBrains Mono, monospace"
        >
          {socPercent !== null ? `${socPercent.toFixed(0)}%` : "N/A"}
        </text>
        <text x="70" y="114" textAnchor="middle" fill="#94A3B8" fontSize="9" fontFamily="Inter, sans-serif">
          {isCharging ? "CHARGING" : "2S 7.4V PACK"}
        </text>
      </svg>

      <div className="flex-1 space-y-2.5 w-full">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="text-xs uppercase tracking-wider text-muted-foreground">Active Pack</p>
            <p className="text-base font-semibold font-mono">{batteryCode}</p>
          </div>
          {dataSource && (
            <Badge variant={dataSource === "hardware" ? "success" : "info"}>
              {dataSource === "hardware" ? "Physical Hardware" : dataSource === "replay" ? "Historical Replay" : "Simulator"}
            </Badge>
          )}
        </div>

        <div className="grid grid-cols-3 gap-2 pt-1">
          <div className="rounded-md border bg-card p-2.5">
            <div className="flex items-center gap-1 text-[11px] text-muted-foreground">
              <Gauge className="h-3.5 w-3.5 text-secondary" /> Voltage
            </div>
            <p className="mt-1 text-sm font-semibold tabular-nums font-mono">
              {voltageV !== null ? `${voltageV.toFixed(2)} V` : "N/A"}
            </p>
          </div>
          <div className="rounded-md border bg-card p-2.5">
            <div className="flex items-center gap-1 text-[11px] text-muted-foreground">
              <Thermometer className="h-3.5 w-3.5 text-warning" /> Temp
            </div>
            <p className="mt-1 text-sm font-semibold tabular-nums font-mono">
              {temperatureC !== null ? `${temperatureC.toFixed(1)} °C` : "N/A"}
            </p>
          </div>
          <div className="rounded-md border bg-card p-2.5">
            <div className="flex items-center gap-1 text-[11px] text-muted-foreground">
              <Cpu className="h-3.5 w-3.5 text-primary" /> DC Motor
            </div>
            <p className="mt-1 text-sm font-semibold capitalize">{motorStatus}</p>
          </div>
        </div>
      </div>
    </div>
  );
}
