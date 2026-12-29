// PDFs open inside the app: a kiosk tablet has no other program for them, and its browser shows none by itself.
import { reactive } from "vue";
import { getFile } from "./api";

export const viewer = reactive({ open: null });

const url = (method, args) => `/api/method/sales_oms.${method}?${new URLSearchParams(args)}`;
const show = (title, address) => (viewer.open = { title, url: address });
export const viewOrder = (name) => show(name, url("prints.order", { name }));
export const viewLedger = (customer, year, name) => show(`Ledger of ${name || customer}`, url("ledger.download", { customer, year }));
export const viewSheet = (title, args) => show(title, url("pending.download", args));

let library = null;
// Loaded with the first PDF only. The build for older browsers: kiosk tablets are rarely up to date.
function load() {
  library ||= Promise.all([import("pdfjs-dist/legacy/build/pdf.mjs"), import("pdfjs-dist/legacy/build/pdf.worker.mjs?worker")])
    .then(([pdfjs, worker]) => {
      pdfjs.GlobalWorkerOptions.workerPort = new worker.default();
      return pdfjs;
    })
    .catch((e) => {
      library = null;
      throw e;
    });
  return library;
}

export async function openPdf(address, signal) {
  const [pdfjs, file] = await Promise.all([load(), getFile(address, signal)]);
  const data = await file.arrayBuffer();
  return { file, task: pdfjs.getDocument({ data, isEvalSupported: false }) };
}
