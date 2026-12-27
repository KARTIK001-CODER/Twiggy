import { Check } from "lucide-react";
import type { OrderStatusHistory } from "../../types/api";

const LIFECYCLE_STEPS = [
  "PLACED",
  "ACCEPTED",
  "PREPARING",
  "OUT_FOR_DELIVERY",
  "DELIVERED",
] as const;

const LABELS: Record<string, string> = {
  PLACED: "Placed",
  ACCEPTED: "Accepted",
  PREPARING: "Preparing",
  OUT_FOR_DELIVERY: "Out for Delivery",
  DELIVERED: "Delivered",
};

export function OrderTimeline({
  status,
  history,
}: {
  status: string;
  history: OrderStatusHistory[];
}) {
  if (status === "CANCELLED") {
    return (
      <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
        This order was cancelled.
      </div>
    );
  }

  const currentIdx = LIFECYCLE_STEPS.indexOf(status as (typeof LIFECYCLE_STEPS)[number]);
  const timeByStatus = new Map(history.map((h) => [h.to_status, h.changed_at]));

  return (
    <ol className="space-y-3">
      {LIFECYCLE_STEPS.map((step, idx) => {
        const done = idx <= currentIdx;
        const ts = timeByStatus.get(step);
        return (
          <li key={step} className="flex items-center gap-3">
            <span
              className={`flex h-7 w-7 items-center justify-center rounded-full border text-xs font-semibold ${
                done
                  ? "border-[#2E6F40] bg-[#2E6F40] text-white"
                  : "border-[#E8E0D2] bg-white text-[#6B655D]"
              }`}
            >
              {done ? <Check className="h-3.5 w-3.5" /> : idx + 1}
            </span>
            <div className="flex-1">
              <p className={`text-sm font-medium ${done ? "text-[#1F1D1A]" : "text-[#6B655D]"}`}>
                {LABELS[step]}
              </p>
              {ts && (
                <p className="text-xs text-[#6B655D]">
                  {new Date(ts).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                </p>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
