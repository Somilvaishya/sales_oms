// The sheet that sends a PDF on WhatsApp. Server side: sales_oms/whatsapp.py.
import { reactive } from "vue";

export const offers = window.oms_features?.whatsapp || {}; // { order, ledger }: set up on this site
export const sheet = reactive({ open: null });

// document: "order" with the order's number, or "ledger" with the customer
export const openSend = (document, key, name) => (sheet.open = { document, key, name });
