export const VAT_RATE = 0.25;

export function withVat(amount) {
  return amount * (1 + VAT_RATE);
}
