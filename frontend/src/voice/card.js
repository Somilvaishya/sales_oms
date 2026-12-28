// What a card shows and what its button will do. `edit` holds what was corrected on the card by hand.
// A card with the action "all" is about every line of the order and has no item.
import { percent } from "../format";

const lineOf = (card, order) => order.items.find((l) => l === card.line) || order.items.findLast((l) => l.code === card.options[0].code);
const OF_A_LINE = ["set", "remark", "discount"];

// A line taken out of the order meanwhile cannot be changed, only added again.
export const actionOf = (card, order) => (OF_A_LINE.includes(card.action) && !lineOf(card, order) ? "add" : card.action);
export const targetOf = lineOf;
export const qtyOf = (card) => card.edit?.qty ?? card.qty;
export function uomOf(card, item, order) {
  const own = actionOf(card, order) === "set" && lineOf(card, order)?.uom;
  return [card.edit?.uom, card.uom, own].find((uom) => uom && uom in item.uoms) || item.default_uom;
}
export const validQty = (card, order) => Number(qtyOf(card)) > 0 || !["add", "set"].includes(actionOf(card, order));

// A remark can come in the next breath: `later` holds those, by the sentence they were said in.
export const remarksOf = (card) => [card.remarks, ...Object.values(card.later || {})].filter(Boolean).join(", ").slice(0, 500);

// The discount in percent, also from the next breath (`laterOff`); undefined when none was said or typed.
export const saidOff = (card) => Object.values(card.laterOff || {}).at(-1) ?? card.off;
export const offOf = (card) => (card.edit?.off !== undefined ? percent(card.edit.off) : saidOff(card));
export const discountOf = (line) => Number(line?.discount) || 0;
// The lines a card for the whole order would change.
export const toChange = (card, order) => order.items.filter((l) => discountOf(l) !== offOf(card));
