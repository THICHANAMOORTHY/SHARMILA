import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Download, FileBarChart2, Settings, ShieldCheck, User, Users } from "lucide-react";
import { api, API_BASE_URL, getStoredToken } from "@/services/api";
import { useAuth } from "@/contexts/AuthContext";
import { useTheme } from "@/contexts/ThemeContext";
import type { Battery, ReportItem, SystemStatus, UserProfile, UserRole } from "@/types/api";
import { Badge, Button, Card, CardBody, CardHeader, EmptyState, Skeleton } from "@/components/ui/Primitives";
import { formatUtc } from "@/utils/cn";

const REPORT_TYPES = [
  { id: "complete_lifecycle", label: "Complete Battery Lifecycle Report" },
  { id: "digital_battery_passport", label: "Digital Battery Passport Report" },
  { id: "battery_specification", label: "Battery Specification Report" },
  { id: "daily_monitoring", label: "Daily Battery Monitoring Report" },
  { id: "battery_health", label: "Battery Health Report" },
  { id: "energy_consumption", label: "Energy Consumption Report" },
  { id: "ai_prediction", label: "AI Prediction Report" },
  { id: "predictive_maintenance", label: "Predictive Maintenance Report" },
  { id: "lifecycle_history", label: "Lifecycle History Report" },
  { id: "maintenance_inspection", label: "Maintenance Inspection Report" },
  { id: "second_life_assessment", label: "Second-Life Assessment Report" },
  { id: "recycling", label: "Recycling Report" },
];

export function ReportsPage() {
  const qc = useQueryClient();
  const [reportType, setReportType] = useState("complete_lifecycle");
  const [fileFormat, setFileFormat] = useState<"pdf" | "csv">("pdf");
  const [generating, setGenerating] = useState(false);

  const { data: batteries } = useQuery<Battery[]>({
    queryKey: ["batteries"],
    queryFn: async () => (await api.get("/api/v1/batteries")).data,
  });
  const battery = batteries?.[0];

  const { data: reports, isLoading } = useQuery<ReportItem[]>({
    queryKey: ["reports"],
    queryFn: async () => (await api.get("/api/v1/reports")).data,
  });

  const handleGenerate = async () => {
    setGenerating(true);
    try {
      await api.post("/api/v1/reports/generate", {
        battery_id: battery?.id ?? null,
        report_type: reportType,
        file_format: fileFormat,
      });
      toast.success("Report generated");
      qc.invalidateQueries({ queryKey: ["reports"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to generate report");
    } finally {
      setGenerating(false);
    }
  };

  const downloadReport = async (rep: ReportItem) => {
    try {
      const resp = await fetch(`${API_BASE_URL}${rep.download_url}`, {
        headers: { Authorization: `Bearer ${getStoredToken()}` },
      });
      if (!resp.ok) throw new Error("Download failed");
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${rep.report_type}.${rep.file_format}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      toast.error("Report download failed");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold flex items-center gap-2">
          <FileBarChart2 className="h-5 w-5 text-primary" /> Reports & Exports (PDF / CSV)
        </h1>
        <p className="text-xs text-muted-foreground">Branded PDF engineering reports with embedded charts, tables, and page numbers</p>
      </div>

      <Card>
        <CardHeader title="Generate New Report" />
        <CardBody className="flex flex-wrap items-end gap-3 text-xs">
          <div className="flex-1 min-w-[240px]">
            <label className="font-medium">Report Type (12 Templates)</label>
            <select value={reportType} onChange={(e) => setReportType(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3">
              {REPORT_TYPES.map((rt) => (
                <option key={rt.id} value={rt.id}>{rt.label}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="font-medium">Format</label>
            <select value={fileFormat} onChange={(e) => setFileFormat(e.target.value as "pdf" | "csv")} className="mt-1 block h-9 rounded-md border bg-background px-3">
              <option value="pdf">PDF (ReportLab)</option>
              <option value="csv">CSV Data Export</option>
            </select>
          </div>
          <Button size="sm" onClick={handleGenerate} disabled={generating}>
            {generating ? "Generating..." : "Generate Report"}
          </Button>
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="Generated Reports" />
        <CardBody className="space-y-2">
          {isLoading && <Skeleton className="h-32 w-full" />}
          {!isLoading && (reports ?? []).length === 0 && (
            <EmptyState title="No reports generated yet" description="Choose a template above to generate a PDF or CSV report." />
          )}
          {(reports ?? []).map((r) => (
            <div key={r.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-3 text-xs">
              <div>
                <p className="font-semibold">{REPORT_TYPES.find((t) => t.id === r.report_type)?.label || r.report_type}</p>
                <p className="text-muted-foreground">{formatUtc(r.created_at)} • Format: {r.file_format.toUpperCase()}</p>
              </div>
              <Button size="sm" variant="outline" onClick={() => downloadReport(r)}>
                <Download className="h-3.5 w-3.5" /> Download {r.file_format.toUpperCase()}
              </Button>
            </div>
          ))}
        </CardBody>
      </Card>
    </div>
  );
}

export function AdminUsersPage() {
  const qc = useQueryClient();
  const { data: users, isLoading } = useQuery<UserProfile[]>({
    queryKey: ["admin-users"],
    queryFn: async () => (await api.get("/api/v1/admin/users")).data,
  });

  const updateUser = async (userId: string, patch: { role?: UserRole; account_status?: string }) => {
    try {
      await api.patch(`/api/v1/admin/users/${userId}`, patch);
      toast.success("User updated");
      qc.invalidateQueries({ queryKey: ["admin-users"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Update failed");
    }
  };

  if (isLoading) return <Skeleton className="h-64 w-full" />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold flex items-center gap-2">
          <Users className="h-5 w-5 text-secondary" /> User & Role Management
        </h1>
        <p className="text-xs text-muted-foreground">Administrator-only RBAC role assignment and account activation controls</p>
      </div>
      <Card>
        <CardBody className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b text-muted-foreground">
                <th className="py-2 pr-3">Name</th>
                <th className="py-2 pr-3">Email</th>
                <th className="py-2 pr-3">Role</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2">Actions</th>
              </tr>
            </thead>
            <tbody>
              {(users ?? []).map((u) => (
                <tr key={u.id} className="border-b last:border-0">
                  <td className="py-2 pr-3 font-medium">{u.full_name}</td>
                  <td className="py-2 pr-3 font-mono">{u.email}</td>
                  <td className="py-2 pr-3">
                    <select
                      value={u.role}
                      onChange={(e) => updateUser(u.id, { role: e.target.value as UserRole })}
                      className="h-7 rounded border bg-background px-2"
                    >
                      <option value="administrator">administrator</option>
                      <option value="manufacturer">manufacturer</option>
                      <option value="distributor">distributor</option>
                      <option value="ev_owner">ev_owner</option>
                      <option value="service_centre">service_centre</option>
                      <option value="recycler">recycler</option>
                    </select>
                  </td>
                  <td className="py-2 pr-3">
                    <Badge variant={u.account_status === "active" ? "success" : "critical"}>{u.account_status}</Badge>
                  </td>
                  <td className="py-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        updateUser(u.id, { account_status: u.account_status === "active" ? "inactive" : "active" })
                      }
                    >
                      {u.account_status === "active" ? "Deactivate" : "Activate"}
                    </Button>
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

export function AuditLogsPage() {
  const { data: logs, isLoading } = useQuery<Array<Record<string, unknown>>>({
    queryKey: ["audit-logs"],
    queryFn: async () => (await api.get("/api/v1/admin/audit-logs")).data,
  });

  if (isLoading) return <Skeleton className="h-64 w-full" />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold flex items-center gap-2">
          <ShieldCheck className="h-5 w-5 text-primary" /> System Audit Logs
        </h1>
        <p className="text-xs text-muted-foreground">Append-only security and lifecycle audit trail</p>
      </div>
      <Card>
        <CardBody className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b text-muted-foreground">
                <th className="py-2 pr-3">Timestamp</th>
                <th className="py-2 pr-3">Action</th>
                <th className="py-2 pr-3">Resource</th>
                <th className="py-2">Metadata</th>
              </tr>
            </thead>
            <tbody>
              {(logs ?? []).map((l) => (
                <tr key={String(l.id)} className="border-b last:border-0">
                  <td className="py-2 pr-3">{formatUtc(String(l.timestamp))}</td>
                  <td className="py-2 pr-3 font-semibold font-mono">{String(l.action)}</td>
                  <td className="py-2 pr-3 font-mono">{String(l.resource_type)}:{String(l.resource_id || "-").slice(0, 12)}</td>
                  <td className="py-2 font-mono text-muted-foreground">{JSON.stringify(l.metadata)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardBody>
      </Card>
    </div>
  );
}

export function SettingsPage() {
  const { theme, setTheme } = useTheme();
  const { data: status } = useQuery<SystemStatus>({
    queryKey: ["system-status"],
    queryFn: async () => (await api.get("/api/v1/system/status")).data,
  });
  const { data: prefs, refetch } = useQuery<{
    email_enabled: boolean;
    dashboard_enabled: boolean;
    minimum_severity: "info" | "warning" | "critical";
  }>({
    queryKey: ["notif-prefs"],
    queryFn: async () => (await api.get("/api/v1/notifications/preferences")).data,
  });

  const savePrefs = async (next: { email_enabled: boolean; dashboard_enabled: boolean; minimum_severity: string }) => {
    try {
      await api.put("/api/v1/notifications/preferences", next);
      toast.success("Notification preferences updated");
      refetch();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold flex items-center gap-2">
          <Settings className="h-5 w-5 text-secondary" /> System Settings & Health
        </h1>
        <p className="text-xs text-muted-foreground">Appearance, notification thresholds, and backend connectivity diagnostics</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <Card>
          <CardHeader title="Theme & Notifications" />
          <CardBody className="space-y-4 text-xs">
            <div className="flex items-center justify-between">
              <span>Interface Theme</span>
              <div className="flex gap-2">
                <Button size="sm" variant={theme === "dark" ? "primary" : "outline"} onClick={() => setTheme("dark")}>Dark</Button>
                <Button size="sm" variant={theme === "light" ? "primary" : "outline"} onClick={() => setTheme("light")}>Light</Button>
              </div>
            </div>
            {prefs && (
              <>
                <div className="flex items-center justify-between">
                  <span>Email Alert Delivery</span>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => savePrefs({ ...prefs, email_enabled: !prefs.email_enabled })}
                  >
                    {prefs.email_enabled ? "Enabled" : "Disabled"}
                  </Button>
                </div>
                <div className="flex items-center justify-between">
                  <span>Minimum Email Severity</span>
                  <select
                    value={prefs.minimum_severity}
                    onChange={(e) => savePrefs({ ...prefs, minimum_severity: e.target.value })}
                    className="h-8 rounded border bg-background px-2"
                  >
                    <option value="info">Info</option>
                    <option value="warning">Warning</option>
                    <option value="critical">Critical</option>
                  </select>
                </div>
              </>
            )}
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Backend Infrastructure Status" />
          <CardBody className="space-y-2 text-xs">
            {status ? (
              <>
                <div className="flex justify-between"><span>Database Backend</span><Badge variant="info">{status.database_backend}</Badge></div>
                <div className="flex justify-between"><span>Supabase Cloud Configured</span><Badge variant={status.supabase_configured ? "success" : "warning"}>{String(status.supabase_configured)}</Badge></div>
                <div className="flex justify-between"><span>Auth Provider</span><Badge variant="outline">{status.auth_provider}</Badge></div>
                <div className="flex justify-between"><span>Email Provider</span><Badge variant="outline">{status.email_provider}</Badge></div>
                <div className="flex justify-between"><span>Blockchain Status</span><Badge variant="warning">{status.blockchain_notice}</Badge></div>
              </>
            ) : (
              <Skeleton className="h-28 w-full" />
            )}
          </CardBody>
        </Card>
      </div>
    </div>
  );
}

export function ProfilePage() {
  const { user, refreshProfile } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [organization, setOrganization] = useState(user?.organization || "");

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.patch("/api/v1/auth/me", { full_name: fullName, organization });
      await refreshProfile();
      toast.success("Profile updated");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to update profile");
    }
  };

  return (
    <div className="space-y-6 max-w-xl">
      <div>
        <h1 className="text-xl font-bold flex items-center gap-2">
          <User className="h-5 w-5 text-primary" /> User Profile
        </h1>
        <p className="text-xs text-muted-foreground">Account identity and backend-verified role</p>
      </div>
      <Card>
        <CardBody>
          <form onSubmit={handleSave} className="space-y-3 text-xs">
            <div>
              <label className="font-medium">Email</label>
              <input disabled value={user?.email || ""} className="mt-1 h-9 w-full rounded-md border bg-muted px-3" />
            </div>
            <div>
              <label className="font-medium">Role (server-enforced)</label>
              <input disabled value={user?.role || ""} className="mt-1 h-9 w-full rounded-md border bg-muted px-3 uppercase font-mono" />
            </div>
            <div>
              <label className="font-medium">Full Name</label>
              <input required value={fullName} onChange={(e) => setFullName(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
            </div>
            <div>
              <label className="font-medium">Organization</label>
              <input value={organization} onChange={(e) => setOrganization(e.target.value)} className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
            </div>
            <Button size="sm" type="submit">Save Changes</Button>
          </form>
        </CardBody>
      </Card>
    </div>
  );
}
