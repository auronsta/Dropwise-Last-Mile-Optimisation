/** Format rupees in Indian numbering format (e.g. "Rs 1,48,500" or "Rs 1,485.50"). */
export function formatINR(value: number, decimals = 0): string {
  const neg = value < 0;
  const mag = neg ? -value : value;
  const formatted = mag.toLocaleString("en-IN", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
  return `${neg ? "-" : ""}Rs ${formatted}`;
}

/** Format signed rupee delta without ever flipping a negative saving into a positive number. */
export function formatSignedINR(value: number, decimals = 2): string {
  const sign = value > 0 ? "+" : value < 0 ? "-" : "";
  const mag = value < 0 ? -value : value;
  return `${sign}Rs ${mag.toLocaleString("en-IN", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })}`;
}
