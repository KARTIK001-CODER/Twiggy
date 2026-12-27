import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { ApiError, authApi } from "../services/api";
import { Button } from "../components/ui/Button";

export function LoginPage() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await authApi.login(email, password);
      await qc.invalidateQueries({ queryKey: ["me"] });
      navigate("/chat");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Login failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto mt-12 max-w-md rounded-2xl border border-[#E8E0D2] bg-white p-8 shadow-xs">
      <h1 className="text-2xl font-bold text-[#1F1D1A]">Welcome back</h1>
      <p className="mt-1 text-sm text-[#6B655D]">Sign in to order with Twiggy Genie.</p>

      <form onSubmit={handleSubmit} className="mt-6 space-y-4">
        <div>
          <label className="block text-xs font-medium text-[#1F1D1A]">Email</label>
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1 w-full rounded-xl border border-[#E8E0D2] px-3.5 py-2 text-sm focus:border-[#D94E28] focus:outline-none"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-[#1F1D1A]">Password</label>
          <input
            type="password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 w-full rounded-xl border border-[#E8E0D2] px-3.5 py-2 text-sm focus:border-[#D94E28] focus:outline-none"
          />
        </div>

        {error && <p className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">{error}</p>}

        <Button type="submit" className="w-full" disabled={loading}>
          {loading ? "Signing in..." : "Sign In"}
        </Button>
      </form>

      <p className="mt-4 text-center text-xs text-[#6B655D]">
        New to Twiggy Genie?{" "}
        <Link to="/signup" className="font-semibold text-[#D94E28] hover:underline">
          Create an account
        </Link>
      </p>
    </div>
  );
}
