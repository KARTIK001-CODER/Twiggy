import type { ButtonHTMLAttributes } from "react";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md";
}

export function Button({
  variant = "primary",
  size = "md",
  className = "",
  children,
  ...props
}: ButtonProps) {
  const base =
    "inline-flex items-center justify-center rounded-xl font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-[#D94E28]/40 disabled:opacity-50 disabled:cursor-not-allowed";
  const variants = {
    primary: "bg-[#D94E28] text-white hover:bg-[#B93D1B]",
    secondary: "bg-[#F3EDE2] text-[#1F1D1A] hover:bg-[#E7DEC9]",
    ghost: "bg-transparent text-[#6B655D] hover:bg-[#F3EDE2] hover:text-[#1F1D1A]",
    danger: "bg-red-600 text-white hover:bg-red-700",
  };
  const sizes = {
    sm: "px-3 py-1.5 text-xs",
    md: "px-4 py-2 text-sm",
  };
  return (
    <button className={`${base} ${variants[variant]} ${sizes[size]} ${className}`} {...props}>
      {children}
    </button>
  );
}
