import { CheckCircle2, Loader2 } from "lucide-react";

export interface ToolActivity {
  tool: string;
  status: "running" | "done" | "error";
}

const TOOL_LABELS: Record<string, string> = {
  search_restaurants: "Searching restaurants...",
  get_menu: "Checking menus...",
  add_to_cart: "Updating your cart...",
  view_cart: "Checking your cart...",
  preview_order: "Preparing order preview...",
  place_order: "Placing your order...",
  track_order: "Checking order status...",
  cancel_order: "Cancelling order...",
};

export function ToolActivityBar({ activities }: { activities: ToolActivity[] }) {
  if (activities.length === 0) return null;

  return (
    <div className="mb-3 flex flex-wrap gap-2">
      {activities.map((a, idx) => (
        <span
          key={`${a.tool}-${idx}`}
          className="inline-flex items-center gap-1.5 rounded-full border border-[#E8E0D2] bg-[#FAF7F2] px-3 py-1 text-xs text-[#1F1D1A]"
        >
          {a.status === "running" ? (
            <Loader2 className="h-3 w-3 animate-spin text-[#D94E28]" />
          ) : (
            <CheckCircle2
              className={`h-3 w-3 ${a.status === "done" ? "text-[#2E6F40]" : "text-red-600"}`}
            />
          )}
          {TOOL_LABELS[a.tool] || a.tool}
        </span>
      ))}
    </div>
  );
}
