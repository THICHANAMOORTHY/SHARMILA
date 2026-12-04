import React, { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Cpu, History, Pause, Play, Plus, RotateCw, Square, Upload } from "lucide-react";
import { api } from "@/services/api";
import { useAuth } from "@/contexts/AuthContext";
import type { Battery, DeviceItem, TelemetryPoint } from "@/types/api";
import { Badge, Button, Card, CardBody, CardHeader, ConfirmDialog, EmptyState, Skeleton } from "@/components/ui/Primitives";
import { TemperatureSocChart, VoltageCurrentChart } from "@/components/charts/TelemetryCharts";
import { formatUtc } from "@/utils/cn";

export function SimulatorPage() {
  const qc = useQueryClient();
  const [scenario, setScenario] = useState("normal_operation");
  const [startingSoc, setStartingSoc] = useState("85");
  const [capacityAh, setCapacityAh] = useState("2.2");
  const [intervalSec, setIntervalSec] = useState("2");
  const [loadCurrent, setLoadCurrent] = useState("0.85");
  const [ambientTemp, setAmbientTemp] = useState("27.5");
  const [motorState, setMotorState] = useState("running");
  const [accelFactor, setAccelFactor] = useState("1");
  const [seed, setSeed] = useState("42");

  const { data: batteries } = useQuery<Battery[]>({
    queryKey: ["batteries"],
    queryFn: async () => (await api.get("/api/v1/batteries")).data,
  });
  const battery = batteries?.[0];

  const { data: scenariosRes } = useQuery<{ scenarios: Array<{ id: string; name: string; description: string }> }>({
    queryKey: ["sim-scenarios"],
    queryFn: async () => (await api.get("/api/v1/simulator/scenarios")).data,
  });

  const { data: statusRes } = useQuery<{ status: string; paused: boolean; step: number; session_id: string | null }>({
    queryKey: ["sim-status"],
    queryFn: async () => (await api.get("/api/v1/simulator/status")).data,
    refetchInterval: 2000,
  });

  const startSim = async () => {
    try {
      await api.post("/api/v1/simulator/start", {
        battery_id: battery?.id ?? null,
        scenario_name: scenario,
        starting_soc: parseFloat(startingSoc),
        battery_capacity_ah: parseFloat(capacityAh),
        sampling_interval_sec: parseFloat(intervalSec),
        load_current_a: parseFloat(loadCurrent),
        ambient_temperature_c: parseFloat(ambientTemp),
        motor_state: motorState,
        accelerated_factor: parseFloat(accelFactor),
        random_seed: parseInt(seed, 10),
      });
      toast.success(`Simulator started (${scenario})`);
      qc.invalidateQueries({ queryKey: ["sim-status"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to start simulator");
    }
  };

  const controlSim = async (action: "pause" | "resume" | "stop") => {
    try {
      await api.post(`/api/v1/simulator/${action}`);
      toast.info(`Simulator ${action}`);
      qc.invalidateQueries({ queryKey: ["sim-status"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Action failed");
    }
  };

  const active = statusRes?.status === "running";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">2S Battery & DC Motor Simulator</h1>
          <p className="text-xs text-muted-foreground">
            Streams physics-informed simulated telemetry through the authenticated REST ingestion pipeline
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant={active ? (statusRes?.paused ? "warning" : "success") : "outline"}>
            {active ? (statusRes?.paused ? "Paused" : `Running (step ${statusRes?.step})`) : "Stopped"}
          </Badge>
        </div>
      </div>

      <Card>
        <CardHeader title="Scenario & Physics Configuration" subtitle="All telemetry generated here is tagged data_source='simulator'" />
        <CardBody className="space-y-4 text-xs">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div className="md:col-span-2">
              <label className="font-medium">Scenario (16 Modes)</label>
              <select value={scenario} onChange={(e) => setScenario(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3">
                {(scenariosRes?.scenarios ?? []).map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} — {s.description}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="font-medium">DC Motor State</label>
              <select value={motorState} onChange={(e) => setMotorState(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3">
                <option value="running">Running</option>
                <option value="starting">Starting</option>
                <option value="idle">Idle</option>
                <option value="off">Off</option>
                <option value="stalled">Stalled</option>
              </select>
            </div>
            <div>
              <label className="font-medium">Starting SOC (%)</label>
              <input type="number" value={startingSoc} onChange={(e) => setStartingSoc(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
            </div>
            <div>
              <label className="font-medium">Capacity (Ah)</label>
              <input type="number" step="0.1" value={capacityAh} onChange={(e) => setCapacityAh(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
            </div>
            <div>
              <label className="font-medium">Load Current (A)</label>
              <input type="number" step="0.1" value={loadCurrent} onChange={(e) => setLoadCurrent(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
            </div>
            <div>
              <label className="font-medium">Ambient Temp (°C)</label>
              <input type="number" step="0.5" value={ambientTemp} onChange={(e) => setAmbientTemp(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
            </div>
            <div>
              <label className="font-medium">Interval (sec)</label>
              <input type="number" step="0.5" value={intervalSec} onChange={(e) => setIntervalSec(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
            </div>
            <div>
              <label className="font-medium">Time Acceleration & Seed</label>
              <div className="mt-1 flex gap-2">
                <input type="number" value={accelFactor} onChange={(e) => setAccelFactor(e.target.value)} className="h-9 w-1/2 rounded-md border bg-background px-2" title="Acceleration factor" />
                <input type="number" value={seed} onChange={(e) => setSeed(e.target.value)} className="h-9 w-1/2 rounded-md border bg-background px-2" title="Random seed" />
              </div>
            </div>
          </div>

          <div className="flex flex-wrap gap-2 pt-2">
            <Button size="sm" onClick={startSim}>
              <Play className="h-4 w-4" /> Start Simulation
            </Button>
            {active && !statusRes?.paused && (
              <Button size="sm" variant="outline" onClick={() => controlSim("pause")}>
                <Pause className="h-4 w-4" /> Pause
              </Button>
            )}
            {active && statusRes?.paused && (
              <Button size="sm" variant="secondary" onClick={() => controlSim("resume")}>
                <Play className="h-4 w-4" /> Resume
              </Button>
            )}
            {active && (
              <Button size="sm" variant="destructive" onClick={() => controlSim("stop")}>
                <Square className="h-4 w-4" /> Stop
              </Button>
            )}
          </div>
        </CardBody>
      </Card>
    </div>
  );
}

export function HistoricalReplayPage() {
  const { data: batteries } = useQuery<Battery[]>({
    queryKey: ["batteries"],
    queryFn: async () => (await api.get("/api/v1/batteries")).data,
  });
  const battery = batteries?.[0];

  const [points, setPoints] = useState<TelemetryPoint[]>([]);
  const [cursor, setCursor] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speedMs, setSpeedMs] = useState(500);

  useEffect(() => {
    if (!playing || points.length === 0) return;
    const t = window.setInterval(() => {
      setCursor((c) => {
        if (c + 1 >= points.length) {
          setPlaying(false);
          return c;
        }
        return c + 1;
      });
    }, speedMs);
    return () => window.clearInterval(t);
  }, [playing, points.length, speedMs]);

  const loadStoredReplay = async () => {
    if (!battery) return;
    try {
      const { data } = await api.post<{ points: TelemetryPoint[] }>("/api/v1/replay/start", {
        battery_id: battery.id,
        source_type: "stored",
      });
      setPoints(data.points || []);
      setCursor(Math.min(10, (data.points || []).length));
      toast.success(`Loaded ${data.points?.length ?? 0} historical points into isolated replay`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to load replay");
    }
  };

  const handleCsvUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !battery) return;
    try {
      const text = await file.text();
      const lines = text.trim().split(/\r?\n/);
      const headers = lines[0].split(",").map((h) => h.trim());
      const reqCols = ["timestamp", "voltage_v", "current_a", "battery_temperature_c"];
      if (!reqCols.every((c) => headers.includes(c))) {
        throw new Error(`CSV must contain headers: ${reqCols.join(", ")}`);
      }
      const parsed = lines.slice(1, 201).map((line) => {
        const cols = line.split(",");
        const obj: Record<string, string> = {};
        headers.forEach((h, i) => (obj[h] = (cols[i] || "").trim()));
        return {
          timestamp: obj.timestamp,
          voltage_v: parseFloat(obj.voltage_v),
          current_a: parseFloat(obj.current_a),
          battery_temperature_c: parseFloat(obj.battery_temperature_c),
        };
      });
      await api.post("/api/v1/replay/start", {
        battery_id: battery.id,
        source_type: "csv",
        points: parsed,
      });
      toast.success(`Imported ${parsed.length} CSV points into isolated replay`);
      await loadStoredReplay();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "CSV replay import failed");
    }
  };

  const visibleSlice = points.slice(0, Math.max(1, cursor));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold flex items-center gap-2">
            <History className="h-5 w-5 text-secondary" /> Historical Telemetry Replay
          </h1>
          <p className="text-xs text-muted-foreground">Isolated playback from stored history or validated CSV (does not trigger real emails)</p>
        </div>
        <Badge variant="warning">REPLAY MODE ISOLATED</Badge>
      </div>

      <Card>
        <CardBody className="flex flex-wrap items-center gap-3 text-xs">
          <Button size="sm" onClick={loadStoredReplay} disabled={!battery}>
            Load Stored History
          </Button>
          <label className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-md border px-3 hover:bg-accent">
            <Upload className="h-3.5 w-3.5" /> Import CSV
            <input type="file" accept=".csv" onChange={handleCsvUpload} className="hidden" />
          </label>
          <Button size="sm" variant="secondary" disabled={points.length === 0} onClick={() => setPlaying((p) => !p)}>
            {playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
            {playing ? "Pause" : "Play"}
          </Button>
          <select value={speedMs} onChange={(e) => setSpeedMs(Number(e.target.value))} className="h-8 rounded border bg-background px-2">
            <option value={1000}>1x Speed</option>
            <option value={400}>2.5x Speed</option>
            <option value={150}>6x Speed</option>
          </select>
          {points.length > 0 && (
            <input
              type="range"
              min={1}
              max={points.length}
              value={cursor}
              onChange={(e) => setCursor(Number(e.target.value))}
              className="flex-1 min-w-[160px]"
            />
          )}
        </CardBody>
      </Card>

      {points.length === 0 ? (
        <EmptyState title="No replay loaded" description="Load stored telemetry or import a CSV with timestamp, voltage_v, current_a, battery_temperature_c." />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Card>
            <CardHeader title={`Replay Voltage & Current (${cursor}/${points.length})`} />
            <CardBody><VoltageCurrentChart data={visibleSlice} /></CardBody>
          </Card>
          <Card>
            <CardHeader title="Replay Temperature & SOC" />
            <CardBody><TemperatureSocChart data={visibleSlice} /></CardBody>
          </Card>
        </div>
      )}
    </div>
  );
}

export function DevicesPage() {
  const { hasRole } = useAuth();
  const qc = useQueryClient();
  const [deviceCode, setDeviceCode] = useState("ESP32-002");
  const [issuedKey, setIssuedKey] = useState<string | null>(null);
  const [rotateTarget, setRotateTarget] = useState<string | null>(null);

  const { data: devices, isLoading } = useQuery<DeviceItem[]>({
    queryKey: ["iot-devices"],
    queryFn: async () => (await api.get("/api/v1/iot/devices")).data,
    refetchInterval: 10000,
  });

  const registerDevice = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const { data } = await api.post<{ device_api_key: string }>("/api/v1/iot/devices", {
        device_code: deviceCode,
        device_kind: "esp32",
        sampling_interval_sec: 5,
      });
      setIssuedKey(data.device_api_key);
      toast.success(`Registered ${deviceCode}`);
      qc.invalidateQueries({ queryKey: ["iot-devices"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed");
    }
  };

  const confirmRotate = async () => {
    if (!rotateTarget) return;
    try {
      const { data } = await api.post<{ device_api_key: string }>(`/api/v1/iot/devices/${rotateTarget}/rotate-key`);
      setIssuedKey(data.device_api_key);
      toast.success(`Rotated API key for ${rotateTarget}`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Key rotation failed");
    } finally {
      setRotateTarget(null);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold flex items-center gap-2">
          <Cpu className="h-5 w-5 text-primary" /> IoT Device Management
        </h1>
        <p className="text-xs text-muted-foreground">ESP32 WROOM-32 hardware nodes, simulator bindings, and API credential rotation</p>
      </div>

      {issuedKey && (
        <div className="rounded-lg border border-primary/40 bg-primary/10 p-4 text-xs space-y-1">
          <p className="font-semibold">One-Time Device API Key (store in ESP32 secrets.h — not retrievable again):</p>
          <code className="block font-mono break-all select-all">{issuedKey}</code>
        </div>
      )}

      {hasRole("administrator", "manufacturer") && (
        <Card>
          <CardHeader title="Register New IoT Node" />
          <CardBody>
            <form onSubmit={registerDevice} className="flex flex-wrap gap-2 text-xs">
              <input value={deviceCode} onChange={(e) => setDeviceCode(e.target.value)} className="h-9 rounded-md border bg-background px-3 font-mono" placeholder="ESP32-002" />
              <Button size="sm" type="submit"><Plus className="h-4 w-4" /> Register Device</Button>
            </form>
          </CardBody>
        </Card>
      )}

      <Card>
        <CardHeader title="Registered Devices" />
        <CardBody className="space-y-2.5">
          {isLoading && <Skeleton className="h-32 w-full" />}
          {(devices ?? []).map((d) => (
            <div key={d.id} className="flex flex-wrap items-center justify-between gap-3 rounded-md border p-3 text-xs">
              <div>
                <p className="font-mono font-semibold">{d.device_code} <Badge variant="outline">{d.device_kind}</Badge></p>
                <p className="text-muted-foreground">FW: {d.firmware_version} • Interval: {d.sampling_interval_sec}s • Last Seen: {formatUtc(d.last_seen)}</p>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant={d.connection_status === "online" ? "success" : "outline"}>{d.connection_status}</Badge>
                {hasRole("administrator") && (
                  <Button size="sm" variant="outline" onClick={() => setRotateTarget(d.device_code)}>
                    <RotateCw className="h-3.5 w-3.5" /> Rotate Key
                  </Button>
                )}
              </div>
            </div>
          ))}
        </CardBody>
      </Card>

      <ConfirmDialog
        open={Boolean(rotateTarget)}
        title="Rotate Device API Key?"
        description={`Existing credentials for ${rotateTarget} will stop working immediately until updated in firmware.`}
        confirmLabel="Rotate Key"
        destructive
        onConfirm={confirmRotate}
        onCancel={() => setRotateTarget(null)}
      />
    </div>
  );
}
