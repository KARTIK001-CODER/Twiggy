import { render, screen, fireEvent } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { OrderPreviewModal } from "../components/orders/OrderPreviewModal";
import { useUIStore } from "../stores/uiStore";

describe("OrderPreviewModal", () => {
  it("requires extra explicit checkbox for orders > ₹2,000", () => {
    useUIStore.getState().setOrderPreview({
      confirmation_id: "conf-123",
      expires_at: new Date(Date.now() + 600_000).toISOString(),
      restaurant_id: "R001",
      restaurant_name: "Chaat Hub 1",
      address_id: "addr-1",
      delivery_address: {
        id: "addr-1",
        label: "Home",
        address_line: "10 MG Road",
        city: "Bengaluru",
        lat: 13.04,
        lng: 77.61,
      },
      items: [
        {
          id: "item-1",
          dish_id: "D0001",
          dish_name: "Mysore Masala Dosa",
          unit_price_inr: 343,
          quantity: 7,
          line_total_inr: 2401,
          prep_minutes: 10,
        },
      ],
      subtotal_inr: 2401,
      delivery_fee_inr: 30,
      tax_inr: 120,
      total_inr: 2551,
      estimated_eta_minutes: 15,
      requires_high_value_confirmation: true,
      high_value_threshold_inr: 2000,
      warnings: ["Exceeds ₹2,000"],
    });

    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <OrderPreviewModal />
        </MemoryRouter>
      </QueryClientProvider>
    );

    const confirmBtn = screen.getByRole("button", { name: /Confirm Order/i });
    expect(confirmBtn).toBeDisabled();

    const checkbox = screen.getByRole("checkbox");
    fireEvent.click(checkbox);
    expect(confirmBtn).toBeEnabled();

    useUIStore.getState().setOrderPreview(null);
  });
});
