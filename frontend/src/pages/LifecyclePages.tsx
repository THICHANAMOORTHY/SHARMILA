import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ArrowLeftRight, CheckCircle2, GitBranch, XCircle } from "lucide-react";
import { api } from "@/services/api";
import type { Battery, LifecycleEvent, OwnershipTransfer } from "@/types/api";
import { Badge, Button, Card, CardBody, CardHeader, EmptyState, Skeleton } from "@/components/ui/Primitives";
import { formatUtc } from "@/utils/cn";

const STAGES = [
  "Manufactured",
  "In Distribution",
  "Assigned to EV Owner",
  "In Operation",
  "Under Maintenance",
  "Returned to Operation",
  "Second-Life Assessment",
  "Second-Life Operation",
  "Retired",
  "Recycled",
];

export function LifecycleTimelinePage() {
  const qc = useQueryClient();
  const [newStage, setNewStage] = useState("Under Maintenance");
  const [notes, setNotes] = useState("");

  const { data: batteries } = useQuery<Battery[]>({
    queryKey: ["batteries"],
    queryFn: async () => (await api.get("/api/v1/batteries")).data,
  });
  const battery = batteries?.[0];

  const { data: events, isLoading } = useQuery<LifecycleEvent[]>({
    queryKey: ["lifecycle", battery?.id],
    queryFn: async () => (await api.get(`/api/v1/lifecycle/${battery?.id}`)).data,
    enabled: Boolean(battery?.id),
  });

  const handleTransition = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!battery) return;
    try {
      await api.post(`/api/v1/lifecycle/${battery.id}/events`, { new_stage: newStage, notes });
      toast.success(`Transitioned to ${newStage}`);
      setNotes("");
      qc.invalidateQueries({ queryKey: ["batteries"] });
      qc.invalidateQueries({ queryKey: ["lifecycle", battery.id] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Transition rejected");
    }
  };

  if (isLoading) return <Skeleton className="h-64 w-full" />;
  if (!battery) return <EmptyState title="No battery found" description="Register a battery first." />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold flex items-center gap-2">
            <GitBranch className="h-5 w-5 text-primary" /> Battery Lifecycle Timeline
          </h1>
          <p className="text-xs text-muted-foreground">Validated 10-stage state machine for {battery.battery_code}</p>
        </div>
        <Badge variant="info">Current Stage: {battery.lifecycle_stage}</Badge>
      </div>

      <Card>
        <CardHeader title="Record Stage Transition" subtitle="Backend validates allowed transitions and role authorization atomically" />
        <CardBody>
          <form onSubmit={handleTransition} className="flex flex-wrap items-end gap-3 text-xs">
            <div>
              <label className="font-medium">Target Stage</label>
              <select value={newStage} onChange={(e) => setNewStage(e.target.value)} className="mt-1 block h-9 rounded-md border bg-background px-3">
                {STAGES.map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </div>
            <div className="flex-1 min-w-[200px]">
              <label className="font-medium">Notes</label>
              <input value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Reason for transition..." className="mt-1 h-9 w-full rounded-md border bg-background px-3" />
            </div>
            <Button size="sm" type="submit">Apply Transition</Button>
          </form>
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="Immutable Event Timeline" subtitle="Canonical SHA-256 hashed records (off-chain)" />
        <CardBody className="space-y-3">
          {(events ?? []).length === 0 ? (
            <EmptyState title="No lifecycle events" description="Transitions and registrations appear here." />
          ) : (
            (events ?? []).map((ev) => (
              <div key={ev.id} className="rounded-lg border p-3 text-xs space-y-1">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold">{ev.event_type}</span>
                  <div className="flex items-center gap-2">
                    <Badge variant="outline">{ev.previous_stage || "Start"} → {ev.new_stage || "-"}</Badge>
                    <span className="text-muted-foreground">{formatUtc(ev.event_timestamp)}</span>
                  </div>
                </div>
                <p className="font-mono text-[11px] text-muted-foreground break-all">SHA-256: {ev.record_hash}</p>
              </div>
            ))
          )}
        </CardBody>
      </Card>
    </div>
  );
}

export function OwnershipTransferPage() {
  const qc = useQueryClient();
  const [recipientEmail, setRecipientEmail] = useState("");

  const { data: batteries } = useQuery<Battery[]>({
    queryKey: ["batteries"],
    queryFn: async () => (await api.get("/api/v1/batteries")).data,
  });
  const battery = batteries?.[0];

  const { data: transfers, isLoading } = useQuery<OwnershipTransfer[]>({
    queryKey: ["ownership-transfers"],
    queryFn: async () => (await api.get("/api/v1/ownership/transfers")).data,
  });

  const handleInitiate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!battery) return;
    try {
      await api.post("/api/v1/ownership/transfer", {
        battery_id: battery.id,
        proposed_owner_email: recipientEmail,
      });
      toast.success("Ownership transfer initiated");
      setRecipientEmail("");
      qc.invalidateQueries({ queryKey: ["ownership-transfers"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Transfer initiation failed");
    }
  };

  const actTransfer = async (id: string, action: "accept" | "reject") => {
    try {
      await api.post(`/api/v1/ownership/${id}/${action}`);
      toast.success(`Transfer ${action}ed`);
      qc.invalidateQueries({ queryKey: ["ownership-transfers"] });
      qc.invalidateQueries({ queryKey: ["batteries"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Action failed");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold flex items-center gap-2">
          <ArrowLeftRight className="h-5 w-5 text-secondary" /> Ownership Transfer Workflow
        </h1>
        <p className="text-xs text-muted-foreground">Ownership changes atomically only after recipient acceptance</p>
      </div>

      {battery && (
        <Card>
          <CardHeader title={`Initiate Transfer for ${battery.battery_code}`} />
          <CardBody>
            <form onSubmit={handleInitiate} className="flex flex-wrap gap-2 text-xs">
              <input
                type="email"
                required
                value={recipientEmail}
                onChange={(e) => setRecipientEmail(e.target.value)}
                placeholder="Recipient registered email (e.g. owner@batterychain.org)"
                className="h-9 flex-1 min-w-[240px] rounded-md border bg-background px-3"
              />
              <Button size="sm" type="submit">Send Transfer Request</Button>
            </form>
          </CardBody>
        </Card>
      )}

      <Card>
        <CardHeader title="Transfer Requests" />
        <CardBody className="space-y-2.5">
          {isLoading && <Skeleton className="h-32 w-full" />}
          {!isLoading && (transfers ?? []).length === 0 && (
            <EmptyState title="No ownership transfers" description="Initiated and historical transfers appear here." />
          )}
          {(transfers ?? []).map((t) => (
            <div key={t.id} className="flex flex-wrap items-center justify-between gap-3 rounded-md border p-3 text-xs">
              <div>
                <p className="font-mono font-semibold">Transfer {t.id.slice(0, 8)} • Battery {t.battery_id.slice(0, 8)}</p>
                <p className="text-muted-foreground">Initiated: {formatUtc(t.initiated_at)}</p>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant={t.transfer_status === "accepted" ? "success" : t.transfer_status === "rejected" ? "critical" : "warning"}>
                  {t.transfer_status}
                </Badge>
                {t.transfer_status === "pending" && (
                  <>
                    <Button size="sm" onClick={() => actTransfer(t.id, "accept")}>
                      <CheckCircle2 className="h-3.5 w-3.5" /> Accept
                    </Button>
                    <Button size="sm" variant="destructive" onClick={() => actTransfer(t.id, "reject")}>
                      <XCircle className="h-3.5 w-3.5" /> Reject
                    </Button>
                  </>
                )}
              </div>
            </div>
          ))}
        </CardBody>
      </Card>
    </div>
  );
}
