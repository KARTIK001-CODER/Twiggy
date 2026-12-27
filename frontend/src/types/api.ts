export type DietPreference = "veg" | "egg" | "eggetarian" | "nonveg" | "jain";

export interface UserProfile {
  diet_preference: DietPreference | null;
  allergens: string[];
  default_city: string | null;
  default_budget_inr: number | null;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  profile: UserProfile | null;
}

export interface Address {
  id: string;
  label: string;
  address_line: string;
  city: string;
  lat: number;
  lng: number;
  is_default: boolean;
}

export interface CartItem {
  id: string;
  dish_id: string;
  dish_name: string;
  unit_price_inr: number;
  quantity: number;
  line_total_inr: number;
  prep_minutes: number;
}

export interface Cart {
  id: string | null;
  restaurant_id: string | null;
  restaurant_name: string | null;
  restaurant_is_open: boolean | null;
  items: CartItem[];
  subtotal_inr: number;
  delivery_fee_inr: number;
  tax_inr: number;
  total_inr: number;
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  restaurant_id: string;
  restaurant_name: string;
  address_id: string;
  delivery_address: {
    id: string;
    label: string;
    address_line: string;
    city: string;
    lat: number;
    lng: number;
  };
  items: CartItem[];
  subtotal_inr: number;
  delivery_fee_inr: number;
  tax_inr: number;
  total_inr: number;
  estimated_eta_minutes: number;
  requires_high_value_confirmation: boolean;
  high_value_threshold_inr: number;
  warnings: string[];
}

export interface OrderItem {
  id: string;
  dish_id: string;
  dish_name_snapshot: string;
  unit_price_inr: number;
  quantity: number;
  line_total_inr: number;
}

export interface OrderStatusHistory {
  from_status: string | null;
  to_status: string;
  note: string | null;
  changed_at: string;
}

export interface Order {
  id: string;
  user_id: string;
  restaurant_id: string;
  restaurant_name: string | null;
  address_id: string | null;
  delivery_address_snapshot: Record<string, unknown> | null;
  status: string;
  subtotal_inr: number;
  delivery_fee_inr: number;
  tax_inr: number;
  total_inr: number;
  estimated_eta_minutes: number | null;
  created_at: string;
  updated_at: string;
  items: OrderItem[];
  status_history: OrderStatusHistory[];
}

export interface PaginatedOrders {
  items: Order[];
  total: number;
  page: number;
  page_size: number;
}

export interface ChatSession {
  id: string;
  title: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "tool";
  content: string;
  created_at: string;
}

export type SSEEventType =
  | "message_delta"
  | "tool_started"
  | "tool_completed"
  | "cart_updated"
  | "order_preview"
  | "approval_required"
  | "order_placed"
  | "order_status"
  | "error"
  | "done";

export interface StreamCallbacks {
  onEvent: (type: SSEEventType, data: Record<string, unknown>) => void;
  onError?: (message: string) => void;
}
