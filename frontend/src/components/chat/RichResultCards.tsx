import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Clock, Flame, Plus, Star } from "lucide-react";
import { ApiError, cartApi } from "../../services/api";
import { Button } from "../ui/Button";

export interface RestaurantCardItem {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  rating: number;
  is_open: boolean;
  price_band: number;
  estimated_eta_minutes?: number | null;
}

export interface DishCardItem {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  rating: number;
}

export function RichResultCards({
  restaurants,
  dishes,
  onViewMenu,
}: {
  restaurants: RestaurantCardItem[];
  dishes: DishCardItem[];
  onViewMenu: (restaurantId: string, restaurantName: string) => void;
}) {
  const qc = useQueryClient();
  const [addingId, setAddingId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ id: string; ok: boolean; msg: string } | null>(null);

  if (restaurants.length === 0 && dishes.length === 0) return null;

  async function handleQuickAdd(dish: DishCardItem) {
    setFeedback(null);
    setAddingId(dish.id);
    try {
      await cartApi.addItem(dish.id, 1);
      await qc.invalidateQueries({ queryKey: ["cart"] });
      setFeedback({ id: dish.id, ok: true, msg: `Added ${dish.name}` });
    } catch (err) {
      setFeedback({
        id: dish.id,
        ok: false,
        msg: err instanceof ApiError ? err.message : "Could not add dish.",
      });
    } finally {
      setAddingId(null);
    }
  }

  return (
    <div className="space-y-3">
      {restaurants.length > 0 && (
        <div className="grid gap-2.5 sm:grid-cols-2">
          {restaurants.map((r) => (
            <div
              key={r.id}
              className="flex flex-col justify-between rounded-xl border border-[#E8E0D2] bg-white p-3 shadow-2xs"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <p className="text-sm font-semibold text-[#1F1D1A]">{r.name}</p>
                  <span
                    className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                      r.is_open ? "bg-green-50 text-[#2E6F40]" : "bg-red-50 text-red-700"
                    }`}
                  >
                    {r.is_open ? "Open" : "Closed"}
                  </span>
                </div>
                <p className="mt-0.5 text-xs text-[#6B655D]">
                  {r.cuisine} · {r.city} · {"₹".repeat(r.price_band)}
                </p>
              </div>
              <div className="mt-2.5 flex items-center justify-between">
                <span className="inline-flex items-center gap-1 text-xs font-medium text-[#1F1D1A]">
                  <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
                  {r.rating}
                  {r.estimated_eta_minutes != null && (
                    <span className="ml-2 text-[#6B655D]">· {r.estimated_eta_minutes}m</span>
                  )}
                </span>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={!r.is_open}
                  onClick={() => onViewMenu(r.id, r.name)}
                >
                  View Menu
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}

      {dishes.length > 0 && (
        <div className="grid gap-2.5 sm:grid-cols-2">
          {dishes.map((d) => (
            <div
              key={d.id}
              className="flex flex-col justify-between rounded-xl border border-[#E8E0D2] bg-white p-3 shadow-2xs"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <p className="text-sm font-semibold text-[#1F1D1A]">
                    {d.name}{" "}
                    <span className="text-[10px] font-normal text-[#6B655D]">({d.id})</span>
                  </p>
                  <span className="text-sm font-bold text-[#1F1D1A]">₹{d.price}</span>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-[#6B655D]">
                  <span
                    className={`rounded px-1.5 py-0.5 font-medium ${
                      d.veg_type === "veg"
                        ? "bg-green-50 text-[#2E6F40]"
                        : d.veg_type === "egg"
                        ? "bg-amber-50 text-amber-800"
                        : "bg-red-50 text-red-700"
                    }`}
                  >
                    {d.veg_type}
                  </span>
                  {d.jain_friendly && (
                    <span className="rounded bg-emerald-50 px-1.5 py-0.5 font-medium text-emerald-800">
                      Jain
                    </span>
                  )}
                  <span className="inline-flex items-center gap-0.5">
                    <Flame className="h-3 w-3 text-[#D94E28]" /> {d.spice_level}/5
                  </span>
                  <span className="inline-flex items-center gap-0.5">
                    <Clock className="h-3 w-3" /> {d.prep_minutes}m
                  </span>
                </div>
                {d.allergens.length > 0 && (
                  <p className="mt-1 text-[10px] text-amber-800">
                    Allergens: {d.allergens.join(", ")}
                  </p>
                )}
              </div>

              <div className="mt-2.5 flex items-center justify-between">
                <span className="inline-flex items-center gap-1 text-xs text-[#6B655D]">
                  <Star className="h-3 w-3 fill-amber-400 text-amber-400" /> {d.rating}
                </span>
                <Button
                  size="sm"
                  onClick={() => handleQuickAdd(d)}
                  disabled={addingId === d.id}
                >
                  <Plus className="mr-1 h-3 w-3" />
                  {addingId === d.id ? "Adding..." : "Add"}
                </Button>
              </div>
              {feedback && feedback.id === d.id && (
                <p
                  className={`mt-1.5 text-[11px] ${
                    feedback.ok ? "text-[#2E6F40]" : "text-red-700"
                  }`}
                >
                  {feedback.msg}
                </p>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
