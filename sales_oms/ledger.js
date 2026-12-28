// Fills the statement of BNS's Party GL report as the Desk does in the browser, with Frappe's own template code.
// Run by ledger.py: a page as JSON comes in, its HTML goes out.
const fs = require("fs");
const vm = require("vm");

const page = JSON.parse(fs.readFileSync(0, "utf8"));
const translate = (text, values) => String(text).replace(/\{(\d+)\}/g, (all, i) => values?.[i] ?? all);

const frappe = {
  boot: { sysdefaults: page.sysdefaults, print_css: page.print_css, lang: page.lang },
  sys_defaults: page.sysdefaults,
  templates: { print_template: page.wrapper },
  defaults: { is_enabled: (key) => ["1", 1, "Yes", true].includes(page.sysdefaults[key]), get_default: (key) => page.sysdefaults[key] },
  model: { get_value: (doctype, name, field) => (doctype === ":Currency" ? page.currencies[name]?.[field] : undefined) },
  datetime: {
    str_to_user(text) {
      const [, y, m, d] = /^(\d{4})-(\d\d)-(\d\d)/.exec(text || "") || [];
      return y ? page.date_format.replace("yyyy", y).replace("mm", m).replace("dd", d) : text || "";
    },
  },
  // Used for the labels 'Opening', 'Total' and 'Closing' only.
  format: (value) => String(value ?? "").replace(/^'(.*)'$/, "$1"),
  assets: { bundled_asset: (name) => `/assets/${name}` },
  urllib: { get_base_url: () => page.base_url },
  utils: { is_rtl: () => ["ar", "he", "fa", "ps", "ur"].includes(page.lang) },
  throw(message) {
    throw new Error(message);
  },
};
// Of the Desk's general helpers, those its number formats use.
const helpers = {
  lstrip(text, chars) {
    while (text && chars.includes(text[0])) text = text.slice(1);
    return text;
  },
  replace_all: (text, from, to) => text.split(from).join(to),
};
const world = vm.createContext({ frappe, __: translate, console: { log: console.error, warn: console.error }, ...helpers });
world.window = world;
for (const file of page.frappe) vm.runInContext(fs.readFileSync(file, "utf8").replace(/^import .*$/gm, ""), world, { filename: file });

const options = {
  template: page.template,
  title: page.title,
  subtitle: null,
  print_settings: { orientation: "Portrait" },
  landscape: false,
  filters: page.filters,
  data: page.data,
  original_data: page.data,
  columns: page.columns,
  report: { report_name: page.title, data: page.data, _statement_meta: page.meta },
  can_use_smaller_font: 0,
};
const html = frappe.render_template("print_template", {
  ...options,
  content: frappe.render_template(page.template, options),
  base_url: page.base_url,
  print_css: page.print_css,
  lang: page.lang,
  layout_direction: frappe.utils.is_rtl() ? "rtl" : "ltr",
});
// As BNS does, so that the PDF needs nothing from the network.
process.stdout.write(html.replace(/<link[^>]+href="[^"]*print\.bundle[^"]*"[^>]*>/, () => `<style>${page.bundle_css}</style>`));
