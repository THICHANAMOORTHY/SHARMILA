-- ==============================================================================
-- BatteryChain AI — Supabase Row Level Security (RLS) Policies
-- ==============================================================================

-- Helper functions to resolve current authenticated profile and role safely
CREATE OR REPLACE FUNCTION public.current_profile_id()
RETURNS UUID AS $$
    SELECT id FROM public.profiles WHERE auth_user_id = auth.uid() LIMIT 1;
$$ LANGUAGE SQL STABLE SECURITY DEFINER;

CREATE OR REPLACE FUNCTION public.current_user_role()
RETURNS TEXT AS $$
    SELECT role FROM public.profiles WHERE auth_user_id = auth.uid() AND account_status = 'active' LIMIT 1;
$$ LANGUAGE SQL STABLE SECURITY DEFINER;

-- Enable RLS across all tables
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.batteries ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.battery_specifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.devices ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.simulation_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.telemetry ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.battery_metrics ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.lifecycle_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ownership_transfers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.maintenance_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ml_models ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ml_predictions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.alerts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.second_life_assessments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.recycling_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notification_preferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notification_deliveries ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.integrity_outbox ENABLE ROW LEVEL SECURITY;

-- Profiles: Users read/update own profile (cannot self-promote role); Admins manage all
CREATE POLICY profiles_select_own_or_admin ON public.profiles
    FOR SELECT USING (auth_user_id = auth.uid() OR public.current_user_role() = 'administrator');

CREATE POLICY profiles_update_own ON public.profiles
    FOR UPDATE USING (auth_user_id = auth.uid())
    WITH CHECK (auth_user_id = auth.uid() AND role = (SELECT role FROM public.profiles WHERE auth_user_id = auth.uid()));

CREATE POLICY profiles_admin_all ON public.profiles
    FOR ALL USING (public.current_user_role() = 'administrator');

-- Batteries: Admin/Service/Manufacturer/Distributor/Recycler visibility by role + Owner sees owned
CREATE POLICY batteries_select_authorized ON public.batteries
    FOR SELECT USING (
        public.current_user_role() IN ('administrator', 'service_centre', 'manufacturer', 'distributor', 'recycler')
        OR current_owner_id = public.current_profile_id()
    );

CREATE POLICY batteries_insert_manufacturer_admin ON public.batteries
    FOR INSERT WITH CHECK (public.current_user_role() IN ('administrator', 'manufacturer'));

CREATE POLICY batteries_update_authorized ON public.batteries
    FOR UPDATE USING (
        public.current_user_role() IN ('administrator', 'manufacturer', 'distributor', 'service_centre', 'recycler')
        OR current_owner_id = public.current_profile_id()
    );

-- Battery Specifications: follow battery access
CREATE POLICY battery_specs_select ON public.battery_specifications
    FOR SELECT USING (
        EXISTS (
            SELECT 1 FROM public.batteries b
            WHERE b.id = battery_id AND (
                public.current_user_role() IN ('administrator', 'service_centre', 'manufacturer', 'distributor', 'recycler')
                OR b.current_owner_id = public.current_profile_id()
            )
        )
    );

-- Telemetry & Metrics: follow battery ownership / diagnostic roles
CREATE POLICY telemetry_select ON public.telemetry
    FOR SELECT USING (
        EXISTS (
            SELECT 1 FROM public.batteries b
            WHERE b.id = battery_id AND (
                public.current_user_role() IN ('administrator', 'service_centre', 'manufacturer')
                OR b.current_owner_id = public.current_profile_id()
            )
        )
    );

CREATE POLICY metrics_select ON public.battery_metrics
    FOR SELECT USING (
        EXISTS (
            SELECT 1 FROM public.batteries b
            WHERE b.id = battery_id AND (
                public.current_user_role() IN ('administrator', 'service_centre', 'manufacturer')
                OR b.current_owner_id = public.current_profile_id()
            )
        )
    );

-- Lifecycle Events & Audit Logs: append-only (SELECT + INSERT only; no UPDATE/DELETE via user JWT)
CREATE POLICY lifecycle_events_select ON public.lifecycle_events
    FOR SELECT USING (
        EXISTS (
            SELECT 1 FROM public.batteries b
            WHERE b.id = battery_id AND (
                public.current_user_role() IN ('administrator', 'service_centre', 'manufacturer', 'distributor', 'recycler')
                OR b.current_owner_id = public.current_profile_id()
            )
        )
    );

CREATE POLICY lifecycle_events_insert ON public.lifecycle_events
    FOR INSERT WITH CHECK (public.current_user_role() IS NOT NULL);

CREATE POLICY audit_logs_admin_select ON public.audit_logs
    FOR SELECT USING (public.current_user_role() = 'administrator');

CREATE POLICY audit_logs_insert ON public.audit_logs
    FOR INSERT WITH CHECK (public.current_user_role() IS NOT NULL);

-- Ownership Transfers: visible to involved parties and admins
CREATE POLICY ownership_transfers_select ON public.ownership_transfers
    FOR SELECT USING (
        public.current_user_role() = 'administrator'
        OR previous_owner_id = public.current_profile_id()
        OR proposed_owner_id = public.current_profile_id()
    );

-- Maintenance, Second-Life, Recycling
CREATE POLICY maintenance_select ON public.maintenance_records
    FOR SELECT USING (
        public.current_user_role() IN ('administrator', 'service_centre', 'manufacturer')
        OR EXISTS (SELECT 1 FROM public.batteries b WHERE b.id = battery_id AND b.current_owner_id = public.current_profile_id())
    );

CREATE POLICY second_life_select ON public.second_life_assessments
    FOR SELECT USING (
        public.current_user_role() IN ('administrator', 'service_centre', 'recycler')
        OR EXISTS (SELECT 1 FROM public.batteries b WHERE b.id = battery_id AND b.current_owner_id = public.current_profile_id())
    );

CREATE POLICY recycling_select ON public.recycling_records
    FOR SELECT USING (
        public.current_user_role() IN ('administrator', 'recycler', 'service_centre')
    );

-- Alerts & Notifications
CREATE POLICY alerts_select ON public.alerts
    FOR SELECT USING (
        public.current_user_role() IN ('administrator', 'service_centre')
        OR EXISTS (SELECT 1 FROM public.batteries b WHERE b.id = battery_id AND b.current_owner_id = public.current_profile_id())
    );

CREATE POLICY notif_prefs_own ON public.notification_preferences
    FOR ALL USING (user_id = public.current_profile_id() OR public.current_user_role() = 'administrator');

-- ML Models & Predictions
CREATE POLICY ml_models_select ON public.ml_models
    FOR SELECT USING (public.current_user_role() IS NOT NULL);

CREATE POLICY ml_predictions_select ON public.ml_predictions
    FOR SELECT USING (
        public.current_user_role() IN ('administrator', 'service_centre', 'manufacturer')
        OR EXISTS (SELECT 1 FROM public.batteries b WHERE b.id = battery_id AND b.current_owner_id = public.current_profile_id())
    );

-- Note: Public Digital Battery Passport reads via backend service endpoint `/api/v1/public/passport/{token}`
-- which explicitly projects only non-sensitive battery fields without exposing profiles or device credentials.
