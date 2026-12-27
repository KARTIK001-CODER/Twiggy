import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { ApiError, authApi } from "../services/api";
import type { DietPreference } from "../types/api";
import { Button } from "../components/ui/Button";

export function SignupPage() {
  const navigate = useNavigate();
  const qc = useQueryClient();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [diet, setDiet] = useState<DietPreference>("veg");
  const [allergensRaw, setAllergensRaw] = useState("");
  const [budget, setBudget] = useState("500");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const allergens = allergensRaw
        .split(",")
        .map((a) => a.trim().toLowerCase())
        .filter(Boolean);

      await authApi.register({
        full_name: fullName,
        email,
        password,
        default_city: city,
        diet_preference: diet,
        allergens,
        default_budget_inr: budget ? Number(budget) : null,
      });
      await qc.invalidateQueries({ queryKey: ["me"] });
      navigate("/chat");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Signup failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto mt-8 max-w-md rounded-2xl border border-[#E8E0D2] bg-white p-8 shadow-xs">
      <h1 className="text-2xl font-bold text-[#1F1D1A]">Create your account</h1>
      <p className="mt-1 text-sm text-[#6B655D]">Set your dietary preferences for safer ordering.</p>

      <form onSubmit={handleSubmit} className="mt-6 space-y-4">
        <div>
          <label className="block text-xs font-medium">Full Name</label>
          <input
            type="text"
            required
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="mt-1 w-full rounded-xl border border-[#E8E0D2] px-3.5 py-2 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs font-medium">Email</label>
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1 w-full rounded-xl border border-[#E8E0D2] px-3.5 py-2 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs font-medium">Password (min 8 chars)</label>
          <input
            type="password"
            required
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 w-full rounded-xl border border-[#E8E0D2] px-3.5 py-2 text-sm"
          />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-medium">City</label>
            <input
              type="text"
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#E8E0D2] px-3.5 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium">Diet</label>
            <select
              value={diet}
              onChange={(e) => setDiet(e.target.value as DietPreference)}
              className="mt-1 w-full rounded-xl border border-[#E8E0D2] bg-white px-3 py-2 text-sm"
            >
              <option value="veg">Vegetarian</option>
              <option value="jain">Jain</option>
              <option value="eggetarian">Eggetarian</option>
              <option value="nonveg">Non-Vegetarian</option>
            </select>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-medium">Allergies (comma-separated)</label>
            <input
              type="text"
              placeholder="peanut, shellfish"
              value={allergensRaw}
              onChange={(e) => setAllergensRaw(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#E8E0D2] px-3.5 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium">Default Budget (₹)</label>
            <input
              type="number"
              min={0}
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#E8E0D2] px-3.5 py-2 text-sm"
            />
          </div>
        </div>

        {error && <p className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">{error}</p>}

        <Button type="submit" className="w-full" disabled={loading}>
          {loading ? "Creating account..." : "Create Account"}
        </Button>
      </form>

      <p className="mt-4 text-center text-xs text-[#6B655D]">
        Already have an account?{" "}
        <Link to="/login" className="font-semibold text-[#D94E28] hover:underline">
          Sign in
        </Link>
      </p>
    </div>
  );
}
