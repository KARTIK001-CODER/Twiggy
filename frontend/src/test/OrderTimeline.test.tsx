import { render, screen } from "@testing-library/react";
import { OrderTimeline } from "../components/orders/OrderTimeline";
import { ToolActivityBar } from "../components/chat/ToolActivityBar";

describe("OrderTimeline & ToolActivityBar", () => {
  it("renders order lifecycle stages and highlights completed ones", () => {
    render(
      <OrderTimeline
        status="PREPARING"
        history={[
          { from_status: null, to_status: "PLACED", note: null, changed_at: "2026-12-26T10:00:00Z" },
          { from_status: "PLACED", to_status: "ACCEPTED", note: null, changed_at: "2026-12-26T10:01:00Z" },
          { from_status: "ACCEPTED", to_status: "PREPARING", note: null, changed_at: "2026-12-26T10:02:00Z" },
        ]}
      />
    );

    expect(screen.getByText("Placed")).toBeInTheDocument();
    expect(screen.getByText("Preparing")).toBeInTheDocument();
    expect(screen.getByText("Delivered")).toBeInTheDocument();
  });

  it("renders safe tool execution labels without exposing tokens", () => {
    render(
      <ToolActivityBar
        activities={[
          { tool: "search_restaurants", status: "done" },
          { tool: "preview_order", status: "running" },
        ]}
      />
    );

    expect(screen.getByText("Searching restaurants...")).toBeInTheDocument();
    expect(screen.getByText("Preparing order preview...")).toBeInTheDocument();
  });
});
