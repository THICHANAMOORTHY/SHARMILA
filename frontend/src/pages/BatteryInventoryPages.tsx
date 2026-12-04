import React, { useEffect, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { QRCodeSVG } from "qrcode.react";
import { Html5Qrcode } from "html5-qrcode";
import { toast } from "sonner";
import { Camera, Download, Plus, QrCode, Radio, ShieldAlert, ShieldCheck } from "lucide-react";
import { api, API_BASE_URL, getStoredToken } from "@/services/api";
import { useAuth } from "@/contexts/AuthContext";
import type { Battery } from "@/types/api";
import {
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
  EmptyState,
  ErrorState,
  Skeleton,
} from "@/components/ui/Primitives";
import { formatUtc } from "@/utils/cn";

export function BatteriesPage() {
  const { hasRole } = useAuth();
  const qc = useQueryClient();
  const [searchParams] = useSearchParams();
  const [search, setSearch] = useState(searchParams.get("search") || "");
  const [showForm, setShowForm] = useState(false);

  const [batteryCode, setBatteryCode] = useState("BAT-2026-0002");
  const [serialNumber, setSerialNumber] = useState("SN-2S2200-2026-0002");
  const [rfidUid, setRfidUid] = useState("");
  const [chemistry, setChemistry] = useState("Li-ion 2S (Protected)");
  const [nominalVoltage, setNominalVoltage] = useState("7.4");
  const [ratedCap, setRatedCap] = useState("2.2");
  const [mfgDate, setMfgDate] = useState("2026-12-01");

  const { data, isLoading, error, refetch } = useQuery<Battery[]>({
    queryKey: ["batteries", search],
    queryFn: async () =>
      (await api.get(`/api/v1/batteries${search ? `?search=${encodeURIComponent(search)}` : ""}`)).data,
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/api/v1/batteries", {
        battery_code: batteryCode,
        serial_number: serialNumber,
        rfid_uid: rfidUid.trim() || null,
        chemistry,
        nominal_voltage: parseFloat(nominalVoltage),
        rated_capacity_ah: parseFloat(ratedCap),
        series_cell_count: 2,
        manufacturing_date: mfgDate,
        lifecycle_stage: "Manufactured",
      });
      toast.success(`Registered ${batteryCode}`);
      setShowForm(false);
      qc.invalidateQueries({ queryKey: ["batteries"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to register battery");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Battery Registration & Inventory</h1>
          <p className="text-xs text-muted-foreground">Manage registered EV battery packs and specifications</p>
        </div>
        <div className="flex items-center gap-2">
          <input
            type="search"
            placeholder="Filter by code, serial, RFID..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="h-9 rounded-md border bg-card px-3 text-xs"
          />
          {hasRole("administrator", "manufacturer") && (
            <Button size="sm" onClick={() => setShowForm((s) => !s)}>
              <Plus className="h-4 w-4" /> Register Battery
            </Button>
          )}
        </div>
      </div>

      {showForm && (
        <Card>
          <CardHeader title="Register New Battery Pack" subtitle="All duplicate IDs, serials, and RFID UIDs are rejected server-side" />
          <CardBody>
            <form onSubmit={handleCreate} className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
              <div>
                <label className="font-medium">Battery Code</label>
                <input required value={batteryCode} onChange={(e) => setBatteryCode(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
              </div>
              <div>
                <label className="font-medium">Serial Number</label>
                <input required value={serialNumber} onChange={(e) => setSerialNumber(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
              </div>
              <div>
                <label className="font-medium">RFID UID (optional)</label>
                <input value={rfidUid} onChange={(e) => setRfidUid(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" placeholder="RFID-XXXX" />
              </div>
              <div>
                <label className="font-medium">Chemistry</label>
                <input required value={chemistry} onChange={(e) => setChemistry(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
              </div>
              <div>
                <label className="font-medium">Nominal Voltage (V)</label>
                <input required type="number" step="0.1" value={nominalVoltage} onChange={(e) => setNominalVoltage(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
              </div>
              <div>
                <label className="font-medium">Rated Capacity (Ah)</label>
                <input required type="number" step="0.1" value={ratedCap} onChange={(e) => setRatedCap(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
              </div>
              <div>
                <label className="font-medium">Manufacturing Date</label>
                <input required type="date" value={mfgDate} onChange={(e) => setMfgDate(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
              </div>
              <div className="md:col-span-2 flex items-end justify-end gap-2">
                <Button type="button" variant="outline" size="sm" onClick={() => setShowForm(false)}>Cancel</Button>
                <Button type="submit" size="sm">Create Battery Record</Button>
              </div>
            </form>
          </CardBody>
        </Card>
      )}

      {isLoading && <Skeleton className="h-48 w-full" />}
      {error && <ErrorState message={(error as Error).message} onRetry={() => refetch()} />}
      {data && data.length === 0 && (
        <EmptyState title="No batteries found" description="Try clearing the search filter or register a battery." />
      )}
      {data && data.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {data.map((b) => (
            <Card key={b.id}>
              <CardHeader
                title={b.battery_code}
                subtitle={`Serial: ${b.serial_number} • RFID: ${b.rfid_uid || "Unassigned"}`}
                action={<Badge variant="info">{b.lifecycle_stage}</Badge>}
              />
              <CardBody className="space-y-3 text-xs">
                <div className="grid grid-cols-3 gap-2">
                  <div>
                    <p className="text-muted-foreground">Chemistry</p>
                    <p className="font-medium">{b.chemistry}</p>
                  </div>
                  <div>
                    <p className="text-muted-foreground">Rating</p>
                    <p className="font-medium font-mono">{b.nominal_voltage}V / {b.rated_capacity_ah}Ah</p>
                  </div>
                  <div>
                    <p className="text-muted-foreground">Status</p>
                    <p className="font-medium capitalize">{b.operational_status}</p>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2 pt-1">
                  <Link to={`/batteries/${b.id}`} className="text-secondary hover:underline font-medium">Details</Link>
                  <span>•</span>
                  <Link to={`/passport?battery=${b.id}`} className="text-secondary hover:underline font-medium">Digital Passport</Link>
                  <span>•</span>
                  <Link to={`/passport/public/${b.qr_public_token}`} className="text-primary hover:underline font-medium">Public QR View</Link>
                </div>
              </CardBody>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

export function BatteryDetailPage() {
  const { batteryId } = useParams<{ batteryId: string }>();
  const { data: battery, isLoading, error, refetch } = useQuery<Battery>({
    queryKey: ["battery-detail", batteryId],
    queryFn: async () => (await api.get(`/api/v1/batteries/${batteryId}`)).data,
    enabled: Boolean(batteryId),
  });

  if (isLoading) return <Skeleton className="h-64 w-full" />;
  if (error) return <ErrorState message={(error as Error).message} onRetry={() => refetch()} />;
  if (!battery) return <EmptyState title="Battery not found" description="Check the battery identifier." />;

  const spec = battery.specifications;

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold font-mono">{battery.battery_code}</h1>
          <p className="text-xs text-muted-foreground">Serial {battery.serial_number} • Manufactured {battery.manufacturing_date}</p>
        </div>
        <Badge variant="info">{battery.lifecycle_stage}</Badge>
      </div>

      <Card>
        <CardHeader title="Electrical Specifications & Operating Limits" subtitle={spec?.specification_source || "No specification document source recorded"} />
        <CardBody className="grid grid-cols-2 sm:grid-cols-3 gap-4 text-xs">
          <div><p className="text-muted-foreground">Nominal Voltage</p><p className="font-mono font-semibold">{battery.nominal_voltage} V ({battery.series_cell_count}S)</p></div>
          <div><p className="text-muted-foreground">Rated Capacity</p><p className="font-mono font-semibold">{battery.rated_capacity_ah} Ah</p></div>
          <div><p className="text-muted-foreground">Max Charge Voltage</p><p className="font-mono font-semibold">{spec?.maximum_charge_voltage ?? "Unspecified"} V</p></div>
          <div><p className="text-muted-foreground">Min Operating Voltage</p><p className="font-mono font-semibold">{spec?.minimum_operating_voltage ?? "Unspecified"} V</p></div>
          <div><p className="text-muted-foreground">Max Charge / Discharge Current</p><p className="font-mono font-semibold">{spec?.maximum_charge_current ?? "?"} A / {spec?.maximum_discharge_current ?? "?"} A</p></div>
          <div><p className="text-muted-foreground">Temperature Envelope</p><p className="font-mono font-semibold">{spec?.operating_temperature_min ?? "?"}°C to {spec?.operating_temperature_max ?? "?"}°C</p></div>
        </CardBody>
      </Card>
    </div>
  );
}

export function DigitalPassportPage() {
  const [searchParams] = useSearchParams();
  const { data: batteries } = useQuery<Battery[]>({
    queryKey: ["batteries"],
    queryFn: async () => (await api.get("/api/v1/batteries")).data,
  });
  const targetId = searchParams.get("battery") || batteries?.[0]?.id;

  const { data: passport, isLoading, error } = useQuery<Record<string, unknown>>({
    queryKey: ["private-passport", targetId],
    queryFn: async () => (await api.get(`/api/v1/passport/${targetId}`)).data,
    enabled: Boolean(targetId),
  });

  if (isLoading) return <Skeleton className="h-72 w-full" />;
  if (error) return <ErrorState message={(error as Error).message} />;
  if (!passport) return <EmptyState title="No passport available" description="Register a battery to generate a Digital Battery Passport." />;

  const qrToken = String(passport.qr_public_token || "");
  const publicUrl = `${window.location.origin}/passport/public/${qrToken}`;

  const downloadQr = async () => {
    try {
      const resp = await fetch(
        `${API_BASE_URL}/api/v1/passport/${targetId}/qr?frontend_origin=${encodeURIComponent(window.location.origin)}`,
        { headers: { Authorization: `Bearer ${getStoredToken()}` } }
      );
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${passport.battery_code}_passport_qr.png`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      toast.error("Failed to download QR PNG");
    }
  };

  const integrity = (passport.integrity || {}) as Record<string, unknown>;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-primary" /> Digital Battery Passport (Private)
          </h1>
          <p className="text-xs text-muted-foreground">Authorized full lifecycle, ownership, service, and integrity dossier</p>
        </div>
        <Button size="sm" variant="outline" onClick={downloadQr}>
          <Download className="h-4 w-4" /> Download QR PNG
        </Button>
      </div>

      <div className="flex items-center gap-2 rounded-lg border border-warning/40 bg-warning/10 px-4 py-2.5 text-xs text-warning">
        <ShieldAlert className="h-4 w-4 shrink-0" />
        <span>{String(integrity.verification_banner || "Blockchain verification not enabled.")} — Off-chain SHA-256 hash tracking active ({String(integrity.total_hashed_events ?? 0)} events).</span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="lg:col-span-2">
          <CardHeader title={`Identity: ${passport.battery_code}`} subtitle={`Serial: ${passport.serial_number} • RFID: ${passport.rfid_uid || "None"}`} />
          <CardBody className="grid grid-cols-2 gap-4 text-xs">
            <div><p className="text-muted-foreground">Chemistry</p><p className="font-medium">{String(passport.chemistry)}</p></div>
            <div><p className="text-muted-foreground">Rating</p><p className="font-mono font-medium">{String(passport.nominal_voltage)}V / {String(passport.rated_capacity_ah)}Ah</p></div>
            <div><p className="text-muted-foreground">Lifecycle Stage</p><Badge variant="info">{String(passport.lifecycle_stage)}</Badge></div>
            <div><p className="text-muted-foreground">Measured / Predicted SOH</p><p className="font-mono">{String(passport.latest_measured_soh ?? "N/A")}% / {String(passport.latest_predicted_soh ?? "N/A")}%</p></div>
            <div><p className="text-muted-foreground">Estimated RUL</p><p className="font-mono">{String(passport.estimated_rul_cycles ?? "N/A")} cycles</p></div>
            <div><p className="text-muted-foreground">Last Updated</p><p>{formatUtc(String(passport.last_updated))}</p></div>
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Public Passport QR" subtitle="Scannable without login" />
          <CardBody className="flex flex-col items-center gap-3">
            <div className="rounded-lg bg-white p-3">
              <QRCodeSVG value={publicUrl} size={156} />
            </div>
            <Link to={`/passport/public/${qrToken}`} className="text-xs text-secondary hover:underline break-all text-center">
              {publicUrl}
            </Link>
          </CardBody>
        </Card>
      </div>
    </div>
  );
}

export function QrRfidPage() {
  const [manualId, setManualId] = useState("BAT-2026-0001");
  const [rfidInput, setRfidInput] = useState("RFID-7A4F-2201");
  const [rfidResult, setRfidResult] = useState<Record<string, unknown> | null>(null);
  const [scanResult, setScanResult] = useState<string | null>(null);
  const [scanning, setScanning] = useState(false);
  const scannerRef = useRef<Html5Qrcode | null>(null);

  useEffect(() => {
    return () => {
      scannerRef.current?.stop().catch(() => {});
    };
  }, []);

  const startCameraScan = async () => {
    try {
      setScanning(true);
      const html5Qr = new Html5Qrcode("qr-reader-region");
      scannerRef.current = html5Qr;
      await html5Qr.start(
        { facingMode: "environment" },
        { fps: 10, qrbox: { width: 220, height: 220 } },
        (decodedText) => {
          setScanResult(decodedText);
          toast.success("QR code scanned");
          html5Qr.stop().catch(() => {});
          setScanning(false);
        },
        () => {}
      );
    } catch (err) {
      setScanning(false);
      toast.error(err instanceof Error ? err.message : "Camera unavailable. Use manual lookup below.");
    }
  };

  const handleRfidScan = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const { data } = await api.post("/api/v1/iot/rfid/scan", { rfid_uid: rfidInput });
      setRfidResult(data);
      toast.success(data.matched ? `Matched ${data.battery_code}` : "Unassigned RFID tag");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "RFID scan failed");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold">QR & RFID Identification Manager</h1>
        <p className="text-xs text-muted-foreground">Browser QR camera scanner, manual passport lookup, and 125 kHz EM-18 RFID tag verification</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card>
          <CardHeader title="Browser Camera QR Scanner" subtitle="Falls back to manual battery ID entry if no camera is attached" />
          <CardBody className="space-y-3">
            <div id="qr-reader-region" className="min-h-[180px] rounded-md border bg-background flex items-center justify-center text-xs text-muted-foreground">
              {!scanning && !scanResult && "Camera preview appears here when started"}
            </div>
            <div className="flex gap-2">
              <Button size="sm" onClick={startCameraScan} disabled={scanning}>
                <Camera className="h-4 w-4" /> {scanning ? "Scanning..." : "Start Camera Scan"}
              </Button>
              {scanning && (
                <Button size="sm" variant="outline" onClick={() => { scannerRef.current?.stop().catch(() => {}); setScanning(false); }}>
                  Stop
                </Button>
              )}
            </div>
            {scanResult && (
              <div className="rounded-md border bg-primary/10 p-2.5 text-xs">
                <p className="font-semibold">Scanned Payload:</p>
                <p className="font-mono break-all">{scanResult}</p>
              </div>
            )}
            <div className="border-t pt-3 space-y-2 text-xs">
              <label className="font-medium">Manual Battery ID / Code Lookup</label>
              <div className="flex gap-2">
                <input value={manualId} onChange={(e) => setManualId(e.target.value)} className="h-9 flex-1 rounded-md border bg-background px-3 font-mono" />
                <Link to={`/batteries/${encodeURIComponent(manualId)}`} className="inline-flex h-9 items-center rounded-md bg-secondary px-3 font-medium text-secondary-foreground">
                  Open Battery
                </Link>
              </div>
            </div>
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="125 kHz RFID Tag Lookup" subtitle="Identifies existing battery or initiates registration workflow" />
          <CardBody className="space-y-3">
            <form onSubmit={handleRfidScan} className="flex gap-2">
              <input
                value={rfidInput}
                onChange={(e) => setRfidInput(e.target.value)}
                placeholder="Enter RFID UID (e.g. RFID-7A4F-2201)"
                className="h-9 flex-1 rounded-md border bg-background px-3 text-xs font-mono"
              />
              <Button size="sm" type="submit">
                <Radio className="h-4 w-4" /> Scan RFID
              </Button>
            </form>
            {rfidResult && (
              <div className="rounded-md border p-3 text-xs space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">Result</span>
                  <Badge variant={rfidResult.matched ? "success" : "warning"}>
                    {rfidResult.matched ? "Matched" : "Unregistered"}
                  </Badge>
                </div>
                {Boolean(rfidResult.matched) && (
                  <p>Battery: <span className="font-mono font-semibold">{String(rfidResult.battery_code)}</span> ({String(rfidResult.lifecycle_stage)})</p>
                )}
                <p className="text-[11px] text-warning">{String(rfidResult.security_notice)}</p>
              </div>
            )}
          </CardBody>
        </Card>
      </div>
    </div>
  );
}
