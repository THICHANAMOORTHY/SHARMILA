import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { AlertTriangle, Bell, Check, Recycle, RefreshCw, Wrench } from "lucide-react";
import { api } from "@/services/api";
import { useAuth } from "@/contexts/AuthContext";
import type { AlertItem, Battery, MaintenanceRecord } from "@/types/api";
import { Badge, Button, Card, CardBody, CardHeader, EmptyState, Skeleton } from "@/components/ui/Primitives";
import { formatUtc } from "@/utils/cn";

export function MaintenanceRecordsPage() {
  const { hasRole } = useAuth();
  const qc = useQueryClient();
  const [issue, setIssue] = useState("");
  const [capAh, setCapAh] = useState("2.05");
  const [action, setAction] = useState("");
  const [rec, setRec] = useState("");

  const { data: batteries } = useQuery<Battery[]>({
    queryKey: ["batteries"],
    queryFn: async () => (await api.get("/api/v1/batteries")).data,
  });
  const battery = batteries?.[0];

  const { data: records, isLoading } = useQuery<MaintenanceRecord[]>({
    queryKey: ["maintenance-records", battery?.id],
    queryFn: async () => (await api.get(`/api/v1/maintenance/${battery?.id}`)).data,
    enabled: Boolean(battery?.id),
  });

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!battery) return;
    try {
      await api.post("/api/v1/maintenance/records", {
        battery_id: battery.id,
        issue_description: issue,
        measured_capacity_ah: capAh ? parseFloat(capAh) : null,
        action_taken: action,
        recommendation: rec || null,
      });
      toast.success("Maintenance inspection recorded");
      setIssue("");
      setAction("");
      setRec("");
      qc.invalidateQueries({ queryKey: ["maintenance-records", battery.id] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to save inspection");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold flex items-center gap-2">
          <Wrench className="h-5 w-5 text-secondary" /> Maintenance & Inspection Records
        </h1>
        <p className="text-xs text-muted-foreground">Authorized service centre capacity tests and measured SOH log</p>
      </div>

      {battery && hasRole("administrator", "service_centre") && (
        <Card>
          <CardHeader title={`Log Inspection for ${battery.battery_code}`} subtitle="Measured capacity updates measured SOH separately from ML SOH" />
          <CardBody>
            <form onSubmit={handleSubmit} className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
              <div>
                <label className="font-medium">Issue / Inspection Scope</label>
                <input required value={issue} onChange={(e) => setIssue(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
              </div>
              <div>
                <label className="font-medium">Measured Usable Capacity (Ah)</label>
                <input type="number" step="0.01" value={capAh} onChange={(e) => setCapAh(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
              </div>
              <div>
                <label className="font-medium">Action Taken</label>
                <input required value={action} onChange={(e) => setAction(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
              </div>
              <div>
                <label className="font-medium">Recommendation</label>
                <input value={rec} onChange={(e) => setRec(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
              </div>
              <div className="md:col-span-2 flex justify-end">
                <Button size="sm" type="submit">Save Inspection Record</Button>
              </div>
            </form>
          </CardBody>
        </Card>
      )}

      <Card>
        <CardHeader title="Service History" />
        <CardBody className="space-y-3">
          {isLoading && <Skeleton className="h-32 w-full" />}
          {!isLoading && (records ?? []).length === 0 && (
            <EmptyState title="No maintenance records" description="Logged inspections and capacity tests appear here." />
          )}
          {(records ?? []).map((r) => (
            <div key={r.id} className="rounded-md border p-3 text-xs space-y-1">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold">{r.issue_description}</span>
                <Badge variant="success">
                  Measured SOH: {r.measured_soh != null ? `${r.measured_soh}%` : "N/A"}
                </Badge>
              </div>
              <p className="text-muted-foreground">Action: {r.action_taken}</p>
              {r.recommendation && <p className="text-muted-foreground">Recommendation: {r.recommendation}</p>}
              <p className="font-mono text-[11px] text-muted-foreground">Date: {formatUtc(r.inspection_date)} • Hash: {r.record_hash.slice(0, 18)}...</p>
            </div>
          ))}
        </CardBody>
      </Card>
    </div>
  );
}

export function AlertsPage() {
  const qc = useQueryClient();
  const [statusFilter, setStatusFilter] = useState<string>("");
  const { data: alerts, isLoading } = useQuery<AlertItem[]>({
    queryKey: ["all-alerts", statusFilter],
    queryFn: async () =>
      (await api.get(`/api/v1/alerts${statusFilter ? `?alert_status=${statusFilter}` : ""}`)).data,
  });

  const act = async (id: string, kind: "acknowledge" | "resolve") => {
    try {
      await api.post(`/api/v1/alerts/${id}/${kind}`);
      toast.success(`Alert ${kind}d`);
      qc.invalidateQueries({ queryKey: ["all-alerts"] });
      qc.invalidateQueries({ queryKey: ["topbar-alerts"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold flex items-center gap-2">
            <Bell className="h-5 w-5 text-warning" /> Alerts & Notifications
          </h1>
          <p className="text-xs text-muted-foreground">Deduplicated threshold, sensor, ML anomaly, and lifecycle alerts</p>
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="h-8 rounded-md border bg-card px-2.5 text-xs"
        >
          <option value="">All Statuses</option>
          <option value="open">Open</option>
          <option value="acknowledged">Acknowledged</option>
          <option value="resolved">Resolved</option>
        </select>
      </div>

      <Card>
        <CardBody className="space-y-2.5">
          {isLoading && <Skeleton className="h-40 w-full" />}
          {!isLoading && (alerts ?? []).length === 0 && (
            <EmptyState title="No matching alerts" description="All systems nominal for the selected filter." />
          )}
          {(alerts ?? []).map((a) => (
            <div key={a.id} className="flex flex-wrap items-center justify-between gap-3 rounded-md border p-3 text-xs">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 text-warning" />
                  <span className="font-semibold">{a.alert_type}</span>
                  <Badge variant={a.severity === "critical" ? "critical" : a.severity === "warning" ? "warning" : "info"}>
                    {a.severity}
                  </Badge>
                  <Badge variant="outline">{a.source}</Badge>
                </div>
                <p>{a.message}</p>
                <p className="text-muted-foreground">{formatUtc(a.created_at)}</p>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant={a.alert_status === "resolved" ? "success" : "outline"}>{a.alert_status}</Badge>
                {a.alert_status === "open" && (
                  <Button size="sm" variant="outline" onClick={() => act(a.id, "acknowledge")}>
                    Acknowledge
                  </Button>
                )}
                {a.alert_status !== "resolved" && (
                  <Button size="sm" onClick={() => act(a.id, "resolve")}>
                    <Check className="h-3.5 w-3.5" /> Resolve
                  </Button>
                )}
              </div>
            </div>
          ))}
        </CardBody>
      </Card>
    </div>
  );
}

export function SecondLifePage() {
  const { hasRole } = useAuth();
  const qc = useQueryClient();
  const [inspectionResult, setInspectionResult] = useState("Visual & thermal check passed; minor capacity fade");
  const [measuredSoh, setMeasuredSoh] = useState("76.5");
  const [recommendedApp, setRecommendedApp] = useState("Candidate for low-power stationary application");
  const [notes, setNotes] = useState("");

  const { data: batteries } = useQuery<Battery[]>({
    queryKey: ["batteries"],
    queryFn: async () => (await api.get("/api/v1/batteries")).data,
  });
  const battery = batteries?.[0];

  const { data: assessments, isLoading } = useQuery<Array<Record<string, unknown>>>({
    queryKey: ["second-life", battery?.id],
    queryFn: async () => (await api.get(`/api/v1/second-life/${battery?.id}`)).data,
    enabled: Boolean(battery?.id),
  });

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!battery) return;
    try {
      await api.post("/api/v1/second-life/assessments", {
        battery_id: battery.id,
        measured_soh: measuredSoh ? parseFloat(measuredSoh) : null,
        inspection_result: inspectionResult,
        risk_factors: ["Requires human electrical verification"],
        recommended_application: recommendedApp,
        assessment_status: "pending_review",
        notes,
      });
      toast.success("Second-life advisory assessment submitted");
      qc.invalidateQueries({ queryKey: ["second-life", battery.id] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold flex items-center gap-2">
          <RefreshCw className="h-5 w-5 text-primary" /> Second-Life Battery Assessment
        </h1>
        <p className="text-xs text-muted-foreground">Advisory reuse suitability — requires authorized human physical inspection before approval</p>
      </div>

      {battery && hasRole("administrator", "service_centre", "recycler") && (
        <Card>
          <CardHeader title={`Submit Assessment for ${battery.battery_code}`} />
          <CardBody>
            <form onSubmit={handleSubmit} className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
              <div>
                <label className="font-medium">Measured SOH (%)</label>
                <input type="number" step="0.1" value={measuredSoh} onChange={(e) => setMeasuredSoh(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
              </div>
              <div>
                <label className="font-medium">Advisory Recommendation</label>
                <select value={recommendedApp} onChange={(e) => setRecommendedApp(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3">
                  <option>Further testing required</option>
                  <option>Candidate for low-power stationary application</option>
                  <option>Candidate for educational demonstration</option>
                  <option>Not recommended for reuse</option>
                  <option>Recycling assessment required</option>
                </select>
              </div>
              <div className="md:col-span-2">
                <label className="font-medium">Physical Inspection Result</label>
                <input required value={inspectionResult} onChange={(e) => setInspectionResult(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
              </div>
              <div className="md:col-span-2">
                <label className="font-medium">Assessor Notes</label>
                <input value={notes} onChange={(e) => setNotes(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
              </div>
              <div className="md:col-span-2 flex justify-end">
                <Button size="sm" type="submit">Submit Advisory Assessment</Button>
              </div>
            </form>
          </CardBody>
        </Card>
      )}

      <Card>
        <CardHeader title="Recorded Assessments" />
        <CardBody className="space-y-2.5">
          {isLoading && <Skeleton className="h-32 w-full" />}
          {!isLoading && (assessments ?? []).length === 0 && (
            <EmptyState title="No second-life assessments" description="Submit a physical inspection assessment above." />
          )}
          {(assessments ?? []).map((a) => (
            <div key={String(a.id)} className="rounded-md border p-3 text-xs space-y-1">
              <div className="flex items-center justify-between">
                <span className="font-semibold">{String(a.recommended_application)}</span>
                <Badge variant="warning">{String(a.assessment_status)}</Badge>
              </div>
              <p>Inspection: {String(a.inspection_result)}</p>
              <p className="text-muted-foreground">Measured SOH: {String(a.measured_soh ?? "N/A")}% • Predicted SOH: {String(a.predicted_soh ?? "N/A")}%</p>
            </div>
          ))}
        </CardBody>
      </Card>
    </div>
  );
}

export function RecyclingPage() {
  const { hasRole } = useAuth();
  const qc = useQueryClient();
  const [statusVal, setStatusVal] = useState("received");
  const [notes, setNotes] = useState("");

  const { data: batteries } = useQuery<Battery[]>({
    queryKey: ["batteries"],
    queryFn: async () => (await api.get("/api/v1/batteries")).data,
  });
  const battery = batteries?.[0];

  const { data: records } = useQuery<Array<Record<string, unknown>>>({
    queryKey: ["recycling", battery?.id],
    queryFn: async () => (await api.get(`/api/v1/recycling/${battery?.id}`)).data,
    enabled: Boolean(battery?.id),
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!battery) return;
    try {
      await api.post("/api/v1/recycling/records", {
        battery_id: battery.id,
        processing_status: statusVal,
        notes,
      });
      toast.success("Recycling record submitted");
      setNotes("");
      qc.invalidateQueries({ queryKey: ["recycling", battery.id] });
      qc.invalidateQueries({ queryKey: ["batteries"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold flex items-center gap-2">
          <Recycle className="h-5 w-5 text-primary" /> Recycling Management
        </h1>
        <p className="text-xs text-muted-foreground">Authorized end-of-life retirement and material recovery logging</p>
      </div>

      {battery && hasRole("administrator", "recycler") && (
        <Card>
          <CardHeader title={`Log Recycling Status for ${battery.battery_code}`} />
          <CardBody>
            <form onSubmit={handleCreate} className="flex flex-wrap items-end gap-3 text-xs">
              <div>
                <label className="font-medium">Processing Stage</label>
                <select value={statusVal} onChange={(e) => setStatusVal(e.target.value)} className="mt-1 block h-9 rounded-md border bg-background px-3">
                  <option value="received">Received</option>
                  <option value="dismantled">Dismantled</option>
                  <option value="material_recovered">Material Recovered</option>
                  <option value="completed">Completed (Retires Battery)</option>
                </select>
              </div>
              <div className="flex-1 min-w-[200px]">
                <label className="font-medium">Documentation Notes</label>
                <input value={notes} onChange={(e) => setNotes(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
              </div>
              <Button size="sm" type="submit">Record Recycling</Button>
            </form>
          </CardBody>
        </Card>
      )}

      <Card>
        <CardHeader title="Recycling Ledger" />
        <CardBody className="space-y-2">
          {(records ?? []).length === 0 ? (
            <EmptyState title="No recycling records" description="End-of-life recycling logs will appear here." />
          ) : (
            (records ?? []).map((r) => (
              <div key={String(r.id)} className="rounded-md border p-3 text-xs">
                <div className="flex justify-between">
                  <span className="font-semibold capitalize">{String(r.processing_status)}</span>
                  <span className="text-muted-foreground">{formatUtc(String(r.recycling_date))}</span>
                </div>
                <p className="font-mono text-[11px] text-muted-foreground">Hash: {String(r.record_hash)}</p>
              </div>
            ))
          )}
        </CardBody>
      </Card>
    </div>
  );
}
