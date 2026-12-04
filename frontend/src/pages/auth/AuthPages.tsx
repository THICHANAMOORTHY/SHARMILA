import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { BatteryCharging, KeyRound, Shield } from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";
import { api } from "@/services/api";
import { Badge, Button, Card, CardBody } from "@/components/ui/Primitives";

const loginSchema = z.object({
  email: z.string().email("Enter a valid email"),
  password: z.string().min(6, "Password must be at least 6 characters"),
});

const registerSchema = z.object({
  full_name: z.string().min(2, "Full name is required"),
  email: z.string().email("Enter a valid email"),
  organization: z.string().optional(),
  password: z.string().min(8, "Password must be at least 8 characters"),
});

function AuthShell({ title, subtitle, children }: { title: string; subtitle: string; children: React.ReactNode }) {
  return (
    <div className="min-h-screen flex items-center justify-center bg-background p-4">
      <div className="w-full max-w-md space-y-5">
        <div className="text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-primary/15 text-primary">
            <BatteryCharging className="h-7 w-7" />
          </div>
          <h1 className="text-xl font-bold tracking-tight">BatteryChain AI</h1>
          <p className="text-xs text-muted-foreground">Intelligent Battery Lifecycle Management</p>
        </div>
        <Card>
          <CardBody className="space-y-4">
            <div>
              <h2 className="text-base font-semibold">{title}</h2>
              <p className="text-xs text-muted-foreground">{subtitle}</p>
            </div>
            {children}
          </CardBody>
        </Card>
      </div>
    </div>
  );
}

export function LoginPage() {
  const { login, supabaseEnabled } = useAuth();
  const navigate = useNavigate();
  const [devAccounts, setDevAccounts] = useState<Array<{ full_name: string; email: string; role: string }>>([]);

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<z.infer<typeof loginSchema>>({ resolver: zodResolver(loginSchema) });

  useEffect(() => {
    api
      .get<{ accounts: Array<{ full_name: string; email: string; role: string }> }>("/api/v1/auth/dev-accounts")
      .then((res) => setDevAccounts(res.data.accounts || []))
      .catch(() => setDevAccounts([]));
  }, []);

  const onSubmit = async (vals: z.infer<typeof loginSchema>) => {
    try {
      await login(vals.email, vals.password);
      toast.success("Signed in to BatteryChain AI");
      navigate("/dashboard");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Login failed");
    }
  };

  return (
    <AuthShell
      title="Sign in"
      subtitle={
        supabaseEnabled
          ? "Authenticate using your Supabase project credentials."
          : "Local development authentication mode active (Supabase URL not configured)."
      }
    >
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-3">
        <div>
          <label className="text-xs font-medium">Email</label>
          <input
            type="email"
            {...register("email")}
            className="mt-1 h-9 w-full rounded-md border bg-background px-3 text-sm"
            placeholder="you@organization.com"
          />
          {errors.email && <p className="mt-1 text-xs text-destructive">{errors.email.message}</p>}
        </div>
        <div>
          <label className="text-xs font-medium">Password</label>
          <input
            type="password"
            {...register("password")}
            className="mt-1 h-9 w-full rounded-md border bg-background px-3 text-sm"
          />
          {errors.password && <p className="mt-1 text-xs text-destructive">{errors.password.message}</p>}
        </div>
        <Button type="submit" className="w-full" disabled={isSubmitting}>
          {isSubmitting ? "Signing in..." : "Sign In"}
        </Button>
      </form>

      <div className="flex items-center justify-between text-xs pt-1">
        <Link to="/register" className="text-secondary hover:underline">
          Create EV Owner account
        </Link>
        <Link to="/forgot-password" className="text-muted-foreground hover:underline">
          Forgot password?
        </Link>
      </div>

      {devAccounts.length > 0 && (
        <div className="border-t pt-3 space-y-2">
          <div className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
            <Shield className="h-3.5 w-3.5 text-warning" />
            Development Demo Accounts (DEV_AUTH_MODE)
          </div>
          <div className="grid grid-cols-2 gap-1.5">
            {devAccounts.map((acc) => (
              <button
                key={acc.email}
                type="button"
                onClick={() => {
                  setValue("email", acc.email);
                  setValue("password", "BatteryChainDev!2026");
                }}
                className="rounded border px-2 py-1.5 text-left text-[11px] hover:bg-accent"
              >
                <div className="font-semibold capitalize">{acc.role.replace("_", " ")}</div>
                <div className="truncate text-muted-foreground">{acc.email}</div>
              </button>
            ))}
          </div>
        </div>
      )}
    </AuthShell>
  );
}

export function RegisterPage() {
  const { register: registerUser } = useAuth();
  const navigate = useNavigate();
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<z.infer<typeof registerSchema>>({ resolver: zodResolver(registerSchema) });

  const onSubmit = async (vals: z.infer<typeof registerSchema>) => {
    try {
      await registerUser(vals.full_name, vals.email, vals.password, vals.organization);
      toast.success("Account created");
      navigate("/dashboard");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Registration failed");
    }
  };

  return (
    <AuthShell title="Register Account" subtitle="Self-registration assigns EV Owner access. Privileged roles require administrator approval.">
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-3">
        <div>
          <label className="text-xs font-medium">Full Name</label>
          <input {...register("full_name")} className="mt-1 h-9 w-full rounded-md border bg-background px-3 text-sm" />
          {errors.full_name && <p className="mt-1 text-xs text-destructive">{errors.full_name.message}</p>}
        </div>
        <div>
          <label className="text-xs font-medium">Email</label>
          <input type="email" {...register("email")} className="mt-1 h-9 w-full rounded-md border bg-background px-3 text-sm" />
          {errors.email && <p className="mt-1 text-xs text-destructive">{errors.email.message}</p>}
        </div>
        <div>
          <label className="text-xs font-medium">Organization (optional)</label>
          <input {...register("organization")} className="mt-1 h-9 w-full rounded-md border bg-background px-3 text-sm" />
        </div>
        <div>
          <label className="text-xs font-medium">Password</label>
          <input type="password" {...register("password")} className="mt-1 h-9 w-full rounded-md border bg-background px-3 text-sm" />
          {errors.password && <p className="mt-1 text-xs text-destructive">{errors.password.message}</p>}
        </div>
        <Button type="submit" className="w-full" disabled={isSubmitting}>
          {isSubmitting ? "Creating account..." : "Create Account"}
        </Button>
      </form>
      <p className="text-center text-xs text-muted-foreground">
        Already registered?{" "}
        <Link to="/login" className="text-secondary hover:underline">
          Sign in
        </Link>
      </p>
    </AuthShell>
  );
}

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [devToken, setDevToken] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const { data } = await api.post<{ message: string; dev_reset_token?: string }>("/api/v1/auth/forgot-password", { email });
      setSent(true);
      setDevToken(data.dev_reset_token || null);
      toast.success(data.message);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to send reset request");
    }
  };

  return (
    <AuthShell title="Forgot Password" subtitle="Request a password reset token for your BatteryChain AI account.">
      <form onSubmit={onSubmit} className="space-y-3">
        <div>
          <label className="text-xs font-medium">Email</label>
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1 h-9 w-full rounded-md border bg-background px-3 text-sm"
          />
        </div>
        <Button type="submit" className="w-full">
          <KeyRound className="h-4 w-4" /> Send Reset Request
        </Button>
      </form>
      {sent && devToken && (
        <div className="rounded-md border border-warning/40 bg-warning/10 p-3 text-xs space-y-1">
          <p className="font-semibold">Local Dev Reset Token:</p>
          <code className="block break-all font-mono">{devToken}</code>
          <Link to={`/reset-password?token=${encodeURIComponent(devToken)}`} className="inline-block text-secondary hover:underline">
            Proceed to Reset Password →
          </Link>
        </div>
      )}
      <div className="text-center text-xs">
        <Link to="/login" className="text-secondary hover:underline">
          Back to Sign in
        </Link>
      </div>
    </AuthShell>
  );
}

export function ResetPasswordPage() {
  const navigate = useNavigate();
  const params = new URLSearchParams(window.location.search);
  const [token, setToken] = useState(params.get("token") || "");
  const [newPassword, setNewPassword] = useState("");

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/api/v1/auth/reset-password", { token, new_password: newPassword });
      toast.success("Password updated. Please sign in.");
      navigate("/login");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Reset failed");
    }
  };

  return (
    <AuthShell title="Reset Password" subtitle="Enter your reset token and choose a new password.">
      <form onSubmit={onSubmit} className="space-y-3">
        <div>
          <label className="text-xs font-medium">Reset Token</label>
          <input
            required
            value={token}
            onChange={(e) => setToken(e.target.value)}
            className="mt-1 h-9 w-full rounded-md border bg-background px-3 text-sm font-mono"
          />
        </div>
        <div>
          <label className="text-xs font-medium">New Password</label>
          <input
            type="password"
            required
            minLength={8}
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            className="mt-1 h-9 w-full rounded-md border bg-background px-3 text-sm"
          />
        </div>
        <Button type="submit" className="w-full">
          Update Password
        </Button>
      </form>
      <div className="text-center text-xs">
        <Badge variant="outline">Password updates are verified server-side</Badge>
      </div>
    </AuthShell>
  );
}
