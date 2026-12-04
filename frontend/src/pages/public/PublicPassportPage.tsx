import React from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { BatteryCharging, Lock, ShieldAlert } from "lucide-react";
import { api } from "@/services/api";
import { Badge, Card, CardBody, CardHeader, ErrorState, Skeleton } from "@/components/ui/Primitives";
import { formatUtc } from "@/utils/cn";

interface PublicPassport {
  passport_scope: string;
  battery_code: string;
  manufacturer_organization: string;
  chemistry: string;
  nominal_voltage: number;
  rated_capacity_ah: number;
  series_cell_count: number;
  manufacturing_date: string;
  lifecycle_stage: string;
  operational_status: string;
  latest_soh_percent: number | null;
  estimated_rul_cycles: number | null;
  second_life_status: string;
  recycling_status: string;
  lifecycle_event_count: number;
  blockchain_status: string;
  last_updated: string;
}

export function PublicPassportPage() {
  const { token } = useParams<{ token: string }>();
  const { data, isLoading, error, refetch } = useQuery<PublicPassport>({
    queryKey: ["public-passport", token],
    queryFn: async () => (await api.get(`/api/v1/public/passport/${token}`)).data,
    enabled: Boolean(token),
  });

  return (
    <div className="min-h-screen bg-background text-foreground p-4 md:p-8">
      <div className="mx-auto max-w-3xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b pb-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary/15 text-primary">
              <BatteryCharging className="h-6 w-6" />
            </div>
            <div>
              <h1 className="text-lg font-bold">Digital Battery Passport (Public View)</h1>
              <p className="text-xs text-muted-foreground">BatteryChain AI — Non-sensitive lifecycle summary</p>
            </div>
          </div>
          <Link to="/login" className="text-xs font-medium text-secondary hover:underline flex items-center gap-1">
            <Lock className="h-3.5 w-3.5" /> Authorized Sign In
          </Link>
        </div>

        {isLoading && <Skeleton className="h-64 w-full" />}
        {error && <ErrorState message={(error as Error).message} onRetry={() => refetch()} />}

        {data && (
          <>
            <div className="flex items-center gap-2 rounded-lg border border-warning/40 bg-warning/10 px-4 py-2.5 text-xs text-warning">
              <ShieldAlert className="h-4 w-4 shrink-0" />
              <span>{data.blockchain_status}</span>
            </div>

            <Card>
              <CardHeader
                title={`Battery ${data.battery_code}`}
                subtitle={`Manufactured by ${data.manufacturer_organization} on ${data.manufacturing_date}`}
                action={<Badge variant="info">{data.lifecycle_stage}</Badge>}
              />
              <CardBody className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
                <div>
                  <p className="text-xs text-muted-foreground">Chemistry</p>
                  <p className="font-medium">{data.chemistry}</p>
                </div>
                <div>
                  <p className="text-xs text-muted-foreground">Electrical Configuration</p>
                  <p className="font-medium font-mono">
                    {data.nominal_voltage} V / {data.rated_capacity_ah} Ah ({data.series_cell_count}S)
                  </p>
                </div>
                <div>
                  <p className="text-xs text-muted-foreground">Operational Status</p>
                  <p className="font-medium capitalize">{data.operational_status}</p>
                </div>
                <div>
                  <p className="text-xs text-muted-foreground">Latest SOH / Estimated RUL</p>
                  <p className="font-medium font-mono">
                    {data.latest_soh_percent !== null ? `${data.latest_soh_percent}%` : "Not assessed"} /{" "}
                    {data.estimated_rul_cycles !== null ? `${data.estimated_rul_cycles} cycles` : "N/A"}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-muted-foreground">Second-Life Status</p>
                  <p className="font-medium">{data.second_life_status}</p>
                </div>
                <div>
                  <p className="text-xs text-muted-foreground">Recycling Status</p>
                  <p className="font-medium capitalize">{data.recycling_status}</p>
                </div>
                <div>
                  <p className="text-xs text-muted-foreground">Recorded Lifecycle Events</p>
                  <p className="font-medium font-mono">{data.lifecycle_event_count}</p>
                </div>
                <div>
                  <p className="text-xs text-muted-foreground">Last Updated</p>
                  <p className="font-medium">{formatUtc(data.last_updated)}</p>
                </div>
              </CardBody>
            </Card>

            <p className="text-[11px] text-muted-foreground text-center">
              Owner personal data, confidential maintenance notes, and device credentials are excluded from the public passport.
            </p>
          </>
        )}
      </div>
    </div>
  );
}
