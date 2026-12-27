import { useEffect, useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { MapPin } from "lucide-react";
import { useAddresses, useMe } from "../hooks/useApi";
import { ApiError, authApi } from "../services/api";
import type { DietPreference } from "../types/api";
import { Button } from "../components/ui/Button";

const CITY_PRESETS: Record<string, { lat: number; lng: number }> = {
  Bengaluru: { lat: 12.9716, lng: 77.5946 },
  Mumbai: { lat: 19.076, lng: 72.8777 },
  Delhi: { lat: 28.6139, lng: 77.209 },
  Hyderabad: { lat: 17.385, lng: 78.4867 },
  Chennai: { lat: 13.0827, lng: 80.2707 },
  Pune: { lat: 18.5204, lng: 73.8567 },
};

export function ProfilePage() {
  const { data: user } = useMe();
  const { data: addresses = [] } = useAddresses();
  const qc = useQueryClient();

  const [fullName, setFullName] = useState("");
  const [city, setCity] = useState("");
  const [diet, setDiet] = useState<DietPreference>("veg");
  const [allergensRaw, setAllergensRaw] = useState("");
  const [budget, setBudget] = useState("");
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const [addrLabel, setAddrLabel] = useState("Home");
  const [addrLine, setAddrLine] = useState("");
  const [addrCity, setAddrCity] = useState("Bengaluru");
  const [addrError, setAddrError] = useState<string | null>(null);
  const [addingAddr, setAddingAddr] = useState(false);

  useEffect(() => {
    if (user) {
      setFullName(user.full_name);
      setCity(user.profile?.default_city || "");
      setDiet((user.profile?.diet_preference as DietPreference) || "veg");
      setAllergensRaw((user.profile?.allergens || []).join(", "));
      setBudget(
        user.profile?.default_budget_inr != null ? String(user.profile.default_budget_inr) : ""
      );
      if (user.profile?.default_city && CITY_PRESETS[user.profile.default_city]) {
        setAddrCity(user.profile.default_city);
      }
    }
  }, [user]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSaved(false);
    setSaving(true);
    try {
      const allergens = allergensRaw
        .split(",")
        .map((a) => a.trim().toLowerCase())
        .filter(Boolean);
      await authApi.updateProfile({
        full_name: fullName,
        default_city: city,
        diet_preference: diet,
        allergens,
        default_budget_inr: budget ? Number(budget) : null,
      });
      await qc.invalidateQueries({ queryKey: ["me"] });
      setSaved(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save profile.");
    } finally {
      setSaving(false);
    }
  }

  async function handleAddAddress(e: FormEvent) {
    e.preventDefault();
    setAddrError(null);
    setAddingAddr(true);
    try {
      const coords = CITY_PRESETS[addrCity] || CITY_PRESETS.Bengaluru;
      await authApi.createAddress({
        label: addrLabel,
        address_line: addrLine,
        city: addrCity,
        lat: coords.lat,
        lng: coords.lng,
        is_default: true,
      });
      setAddrLine("");
      await qc.invalidateQueries({ queryKey: ["addresses"] });
    } catch (err) {
      setAddrError(err instanceof ApiError ? err.message : "Failed to add address.");
    } finally {
      setAddingAddr(false);
    }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6 px-4 py-6">
      <div className="rounded-2xl border border-[#E8E0D2] bg-white p-6 shadow-xs">
        <h1 className="text-xl font-bold text-[#1F1D1A]">Your Profile & Safety Preferences</h1>
        <p className="mt-1 text-sm text-[#6B655D]">
          Backend safety checks enforce these rules on every order.
        </p>

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div>
            <label className="block text-xs font-medium">Name</label>
            <input
              type="text"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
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
              <label className="block text-xs font-medium">Dietary Preference</label>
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
                value={allergensRaw}
                onChange={(e) => setAllergensRaw(e.target.value)}
                placeholder="peanut, tree_nut, shellfish"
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
          {saved && (
            <p className="rounded-lg bg-green-50 px-3 py-2 text-xs text-[#2E6F40]">
              Profile updated.
            </p>
          )}

          <Button type="submit" disabled={saving}>
            {saving ? "Saving..." : "Save Preferences"}
          </Button>
        </form>
      </div>

      {/* Delivery Addresses */}
      <div className="rounded-2xl border border-[#E8E0D2] bg-white p-6 shadow-xs">
        <div className="flex items-center gap-2">
          <MapPin className="h-5 w-5 text-[#D94E28]" />
          <h2 className="text-lg font-bold text-[#1F1D1A]">Delivery Addresses</h2>
        </div>

        {addresses.length > 0 ? (
          <ul className="mt-3 space-y-2">
            {addresses.map((a) => (
              <li
                key={a.id}
                className="flex items-center justify-between rounded-xl bg-[#FAF7F2] px-3.5 py-2.5 text-sm"
              >
                <div>
                  <span className="font-semibold">{a.label}</span> — {a.address_line}, {a.city}
                </div>
                {a.is_default && (
                  <span className="rounded-full bg-green-50 px-2.5 py-0.5 text-[11px] font-medium text-[#2E6F40]">
                    Default
                  </span>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-2 text-xs text-[#6B655D]">
            Add a delivery address below to enable ETA calculation and order checkout.
          </p>
        )}

        <form onSubmit={handleAddAddress} className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
          <input
            type="text"
            required
            placeholder="Label (Home)"
            value={addrLabel}
            onChange={(e) => setAddrLabel(e.target.value)}
            className="rounded-xl border border-[#E8E0D2] px-3 py-2 text-sm"
          />
          <input
            type="text"
            required
            placeholder="Street / Area"
            value={addrLine}
            onChange={(e) => setAddrLine(e.target.value)}
            className="rounded-xl border border-[#E8E0D2] px-3 py-2 text-sm"
          />
          <select
            value={addrCity}
            onChange={(e) => setAddrCity(e.target.value)}
            className="rounded-xl border border-[#E8E0D2] bg-white px-3 py-2 text-sm"
          >
            {Object.keys(CITY_PRESETS).map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <div className="sm:col-span-3">
            {addrError && (
              <p className="mb-2 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">
                {addrError}
              </p>
            )}
            <Button type="submit" variant="secondary" disabled={addingAddr}>
              {addingAddr ? "Adding..." : "Add Delivery Address"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
