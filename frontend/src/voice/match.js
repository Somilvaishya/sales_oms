// Turns what was said into order lines, on the tablet, against the items it already has. No network, no AI.
import {
  ADD, ALL, DISCOUNT, FILLER, GIVE, GOES_ON, JOIN, KINDS, MONEY, NOTE, NUMBERS, OFF, PERCENT, REMARK, REMOVE, SAME, SET, SIZES, TAX, TIMES, UNITS, VERB, WEAK, WHOLE, WRITE,
} from "./words.js";

const LATIN = {
  क: "k", ख: "kh", ग: "g", घ: "gh", ङ: "n", च: "ch", छ: "ch", ज: "j", झ: "jh", ञ: "n", ट: "t", ठ: "th", ड: "d", ढ: "dh", ण: "n",
  त: "t", थ: "th", द: "d", ध: "dh", न: "n", प: "p", फ: "f", ब: "b", भ: "bh", म: "m", य: "y", र: "r", ल: "l", ळ: "l", व: "v",
  श: "sh", ष: "sh", स: "s", ह: "h", अ: "a", आ: "a", इ: "i", ई: "i", उ: "u", ऊ: "u", ऋ: "ri", ए: "e", ऐ: "e", ऑ: "o", ओ: "o", औ: "o", ऍ: "e",
  "ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "ृ": "ri", "े": "e", "ै": "e", "ॉ": "o", "ो": "o", "ौ": "o", "ॅ": "e", "ं": "n", "ँ": "n",
};
const latin = (word) => word.normalize("NFD").replace(/़/g, "").replace(/[ऀ-ॿ]/g, (c) => LATIN[c] ?? "");
// How a word sounds: the same for "yellow" and "येलो", "pichkari" and "पिचकारी".
const sound = (word) => {
  let w = latin(word.toLowerCase());
  if (/^[a-z]{4,}s$/.test(w) && !w.endsWith("ss")) w = w.slice(0, -1);
  return w
    .replace(/ge$/, "j").replace(/ph/g, "f").replace(/ch/g, "C").replace(/c(?=[eiy])/g, "s").replace(/c?k|c|q/g, "k")
    .replace(/x/g, "ks").replace(/([gjtdbskz])h/g, "$1").replace(/z/g, "j").replace(/w/g, "v").replace(/m(?=[pb])/g, "n")
    .replace(/oo|ou/g, "u").replace(/ee|ea/g, "i").replace(/ai|ay/g, "e").replace(/au|ow/g, "o").replace(/(.)\1+/g, "$1");
};
const bones = (s) => (/^[aeiou]/.test(s) ? "A" : "") + s.replace(/[aeiouyh]/g, "").replace(/(.)\1+/g, "$1");

// The same for sounds a small model mixes up: p and b, t and d, k and g, ch and j.
const soft = (b) => b.replace(/b/g, "p").replace(/d/g, "t").replace(/g/g, "k").replace(/j/g, "C").replace(/(.)\1+/g, "$1");

function distance(a, b) {
  let row = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const next = [i];
    for (let j = 1; j <= b.length; j++) next[j] = Math.min(next[j - 1] + 1, row[j] + 1, row[j - 1] + (a[i - 1] !== b[j - 1]));
    row = next;
  }
  return row[b.length];
}
const cache = new Map();
function form(word) {
  if (!cache.has(word)) {
    if (cache.size > 5000) cache.clear();
    const s = sound(word);
    cache.set(word, { word, s, b: bones(s), soft: soft(bones(s)) });
  }
  return cache.get(word);
}
// 0 to 1: how surely two words are the same.
function alike(a, b) {
  if (a.word === b.word) return 1;
  if (/\d/.test(a.word + b.word)) return 0;
  if (a.s === b.s) return 0.97;
  const far = distance(a.s, b.s);
  if (a.b === b.b) return a.b.length >= 3 ? 0.9 : far <= 1 && a.b.length === 2 ? 0.8 : 0;
  if (a.b.length >= 4 && b.b.length >= 4 && distance(a.b, b.b) === 1 && far <= 2) return 0.7;
  return a.soft.length >= 4 && a.soft === b.soft && far <= 3 ? 0.7 : 0;
}

// ---- items
const parts = (text) =>
  text.toLowerCase().normalize("NFC")
    .replace(/(\d)\s*(gms?|grams?|ml|ltr|litres?|liters?|inch(?:es)?|cm|g|l)(?![a-z])/g, (_, n, unit) => `${n}${SIZES[unit]}`)
    .match(/\d+(?:\.\d+)?[a-z]*|[\p{L}\p{M}]+/gu) || [];

// "balloon" and "balloons" are one word.
const single = (w) => (/^[a-z]{4,}[^s]s$/.test(w) ? w.slice(0, -1) : w);

export function indexItems(items) {
  const seen = new Map();
  const list = items.map((item, rank) => {
    const words = [...new Set(parts(item.name).filter((w) => !FILLER.has(w)).map((w) => (/^\d+(\.\d+)?$/.test(w) ? `#${w}` : SAME[w] || single(w))))];
    for (const w of words) seen.set(w, (seen.get(w) || 0) + 1);
    return { item, rank, words };
  });
  const weight = (w) => Math.log(1 + list.length / seen.get(w)) + 0.2;
  const index = new Map(); // word -> { form, weight, holders }
  for (const entry of list) {
    entry.full = entry.words.reduce((sum, w) => sum + weight(w), 0);
    for (const w of entry.words) {
      if (!index.has(w)) index.set(w, { form: form(w), weight: weight(w), holders: new Set() });
      index.get(w).holders.add(entry);
    }
  }
  // Said quickly, "water gun" is written as one word.
  const pairs = new Map();
  for (const { words } of list)
    words.slice(1).forEach((w, i) => {
      if (!/[#\d]/.test(words[i] + w)) pairs.set(words[i] + w, { form: form(words[i] + w), words: [words[i], w] });
    });
  return { list, index, pairs: [...pairs.values()], memo: new Map() };
}

// Words for the speech service to listen for. Single words only: told whole names, it hears "three box" as
// "100g" and makes item names out of ordinary talk.
export function hints(items, most = 50) {
  const words = items.flatMap((i) => i.name.match(/[\p{L}\p{M}]{4,}/gu) || []);
  return [...new Set(words)].filter((w) => w.toLowerCase() !== "pack").slice(0, most);
}

// Whole names without sizes, for the model on the device: it copes with them, and needs them in noise.
export function names(items, most = 100) {
  const plain = items.map((i) => i.name.toLowerCase().replace(/\b(pack of )?\d[\d.]*\s*\p{L}*/giu, "").replace(/\s+/g, " ").trim());
  return [...new Set(plain.filter((n) => /\p{L}{2}/u.test(n)))].slice(0, most);
}

// The words of items a spoken word can stand for: [[item word, score]].
function meanings(idx, word) {
  if (!idx.memo.has(word)) {
    if (idx.memo.size > 5000) idx.memo.clear();
    const said = form(SAME[word] || word);
    const found = [];
    for (const [name, entry] of idx.index) {
      const score = alike(said, entry.form);
      if (score) found.push([name, score]);
    }
    const best = Math.max(0, ...found.map((f) => f[1]));
    idx.memo.set(word, found.filter((f) => f[1] >= best - 0.08));
  }
  return idx.memo.get(word);
}
function unjoin(idx, word) {
  if (word.length < 6 || meanings(idx, word).length || word in UNITS) return [word];
  const said = form(word);
  return idx.pairs.find((p) => p.form.b.length >= 4 && alike(said, p.form) >= 0.7)?.words || [word];
}
const isWeak = (word) => WEAK.has(SAME[word] || word) || [...WEAK].some((w) => alike(form(word), form(w)) >= 0.8);

// Items that hold every one of these words, best first.
function holding(idx, words) {
  let left = null;
  for (const word of words) {
    const next = new Map();
    for (const [name, score] of meanings(idx, word)) {
      const { weight, holders } = idx.index.get(name);
      for (const entry of holders) {
        const before = left ? left.get(entry) : { sum: 0, used: [] };
        if (!before || before.used.includes(name)) continue;
        const sum = before.sum + weight * score;
        if (!next.has(entry) || next.get(entry).sum < sum) next.set(entry, { sum, used: [...before.used, name] });
      }
    }
    if (!next.size) return [];
    left = next;
  }
  return [...(left || [])]
    .map(([entry, { sum }]) => ({ entry, sum, cover: sum / entry.full }))
    .sort((a, b) => b.sum - a.sum || a.entry.rank - b.entry.rank);
}

// ---- discount
const isDiscount = (word) => Boolean(word) && (DISCOUNT.has(word) || alike(form(word), form("discount")) >= 0.8);
// How many words "percent" is written in here: 0, 1, or 2 for "per cent".
const percentAt = (raw, i) => {
  if (!raw[i]) return 0;
  if (PERCENT.has(raw[i]) || alike(form(raw[i]), form("percent")) >= 0.8) return 1;
  return /^(per|par|पर)$/.test(raw[i]) && /^(cent|sent|सेंट)$/.test(raw[i + 1] || "") ? 2 : 0;
};
const isNumber = (word) => /^\d/.test(word || "") || word in NUMBERS;

// The words after a percentage or an amount that belong to it: "ka discount kar do". Returns the last one's place.
function restOf(raw, i) {
  let j = i + 1;
  while (JOIN.has(raw[j])) j++;
  let end = OFF.has(raw[j]) || isDiscount(raw[j]) ? j : i;
  // "discount do" is to give it, "discount do box" is two boxes.
  while (GIVE.has(raw[end + 1]) && !(/^(do|दो)$/.test(raw[end + 1]) && (raw[end + 2] in UNITS || raw[end + 2] in TIMES))) end++;
  return end;
}
// The words before it: "gulal pink pe discount". True when one of them is "discount"; they are taken away.
function dropBefore(out) {
  const joins = () => {
    while (out.at(-1)?.type === "word" && JOIN.has(out.at(-1).word)) out.pop();
  };
  joins();
  if (out.at(-1)?.type === "break" && out.at(-2)?.type === "discount") out.pop();
  const said = out.at(-1)?.type === "discount";
  if (said) out.pop();
  joins();
  return said;
}
// "sab pe 5 percent", "5 percent poore order pe"
function wholeOrder(raw, i, out) {
  let j = i + 1;
  while (JOIN.has(raw[j])) j++;
  if (ALL.has(raw[j])) {
    while (ALL.has(raw[j]) || WHOLE.has(raw[j]) || JOIN.has(raw[j])) j++;
    return j - 1;
  }
  let k = out.length;
  while (out[k - 1]?.type === "word" && WHOLE.has(out[k - 1].word)) k--;
  if (out[k - 1]?.type !== "word" || !ALL.has(out[k - 1].word)) return 0;
  out.length = k - 1;
  return i;
}

// ---- words of a sentence
function read(text, idx) {
  const sizes = idx.index;
  const raw = text.toLowerCase().normalize("NFC").replace(/[०-९]/g, (d) => d.charCodeAt(0) - 0x966)
    .replace(/(\d),(?=\d{3})/g, "$1").match(/\d+(?:\.\d+)?|[\p{L}\p{M}]+|[,.;।?!\n%₹]/gu) || [];
  // "das percent" is heard as "this percent".
  raw.forEach((word, i) => /^(this|dis|दिस)$/.test(word) && percentAt(raw, i + 1) && (raw[i] = "10"));
  const out = [];
  for (let i = 0; i < raw.length; i++) {
    const word = raw[i];
    if (/^[,.;।?!\n]$/.test(word)) {
      out.push({ type: "break" });
      continue;
    }
    const digits = /^\d/.test(word);
    if ((word === "du" || word === "डू") && raw[i + 1] in UNITS) {
      raw[i--] = "do";
      continue;
    }
    const verb = (word === "do" || word === "दो") && VERB.has(raw[i - 1]);
    if (verb || word === "%" || word === "₹") continue;
    if (isDiscount(word)) {
      // "discount hata do" takes the discount off, not the item.
      let j = i + 1;
      while (JOIN.has(raw[j])) j++;
      if (REMOVE.has(raw[j])) {
        dropBefore(out);
        const all = wholeOrder(raw, j, out);
        i = all || j;
        dropBefore(out);
        out.push({ type: "off", off: 0, all: Boolean(all) });
      } else {
        if (/^(do|दो)$/.test(raw[i + 1]) && !(raw[i + 2] in UNITS || raw[i + 2] in TIMES)) i++; // give one
        out.push({ type: "discount" });
      }
      continue;
    }
    if (!digits && !(word in NUMBERS) && !(word in TIMES)) {
      out.push({ type: "word", word });
      continue;
    }
    // One number out of "do sau bees", "twenty four", "dhai sau", "2 dozen".
    let total = 0;
    let part = word in TIMES ? 1 : digits ? Number(word) : NUMBERS[word];
    let last = part;
    if (word in TIMES) i--;
    const of = /^(of|ऑफ)$/.test(raw[i - (word in TIMES ? 0 : 1)] || "");
    for (;;) {
      // "pack of five hundred ten box" is the pack of 500, and ten of them.
      if (of && sizes?.has(`#${total + part}`) && !(raw[i + 1] in TIMES)) break;
      const next = raw[i + 1];
      if (next in TIMES) {
        total += part * TIMES[next];
        part = 0;
        last = TIMES[next];
      } else if (next in NUMBERS && !(next === "do" || next === "दो") && ((last === 100 || last === 1000) || (part >= 20 && part % 10 === 0 && NUMBERS[next] < 10 && /^[a-z]+ty$/.test(raw[i])))) {
        part += NUMBERS[next];
        last = part;
      } else break;
      i++;
    }
    let qty = total + part;
    const percent = percentAt(raw, i + 1);
    if (percent) {
      // "do sau paanch percent" is two hundred of them, and five percent.
      if (qty > 99 && total && part && part <= 99) {
        out.push({ type: "qty", qty: total, unit: null, said: "", spoken: `${total}` });
        qty = part;
      }
      if (/^(साढ़े|साढे|saadhe|sadhe|sade)$/.test(out.at(-1)?.word || "")) {
        out.pop();
        qty += 0.5;
      }
      i += percent;
      if (TAX.has(raw[i + 1])) out.push({ type: "kinds", word: `${qty} percent ${raw[++i]}` });
      else if (qty <= 99) {
        i = restOf(raw, i);
        dropBefore(out);
        const all = wholeOrder(raw, i, out);
        if (all) i = all;
        dropBefore(out);
        out.push({ type: "off", off: qty, all: Boolean(all) });
      }
      continue;
    }
    // An amount is neither a quantity nor a percentage: it stays what was said.
    if (MONEY.has(raw[i + 1]) || /^(₹|rs)$/.test(raw[i - 1] || "")) {
      const from = i;
      if (MONEY.has(raw[i + 1])) i++;
      i = restOf(raw, i);
      const said = dropBefore(out) ? "discount " : "";
      if (out.at(-1)?.word === "rs") out.pop();
      out.push({ type: "money", word: `${said}${qty} ${MONEY.has(raw[from + 1]) ? "" : "rupaye "}${raw.slice(from + 1, i + 1).join(" ")}`.trim() });
      continue;
    }
    if (!(raw[i + 1] in UNITS) && !(raw[i + 1] in SIZES)) {
      const ka = JOIN.has(raw[i + 1]) && isDiscount(raw[i + 2]);
      const before = out.findLast((t) => !(t.type === "word" && JOIN.has(t.word)) && t.type !== "break")?.type === "discount";
      const after = raw[i + 1] === "off" || (isDiscount(raw[i + 1]) && !isNumber(raw[i + 2]));
      if (qty <= 99 && (ka || before)) {
        // "paanch ka discount", "discount paanch"
        if (ka) i = restOf(raw, i);
        dropBefore(out);
        const all = wholeOrder(raw, i, out);
        if (all) i = all;
        out.push({ type: "off", off: qty, all: Boolean(all) });
        continue;
      }
      if (after || ka) {
        // "24 discount": 24 pieces, or 24 percent? Not guessed.
        const from = i;
        i = restOf(raw, i);
        out.push({ type: "kinds", word: `${qty} ${raw.slice(from + 1, i + 1).join(" ")}` });
        continue;
      }
    }
    const size = SIZES[raw[i + 1]];
    if (size) {
      out.push({ type: "word", word: `${qty}${size}` });
      i++;
      continue;
    }
    const named = of || /^(wala|wali|wale|वाला|वाली|वाले)$/.test(raw[i + 1] || "");
    if (named) {
      out.push({ type: "word", word: `#${qty}` });
      continue;
    }
    // "बीस पीस" comes back as "बीस बीस": no number is said that way, so the second one is "piece".
    if (/^(बीस|bees)$/.test(raw[i + 1] || "") && !UNITS[raw[i + 2]] && qty < 100) raw[i + 1] = "पीस";
    // "4 colour mein" is a remark, but "4 colour spray" is four of an item.
    if (KINDS.has(raw[i + 1]) && !(raw[i + 2] && !FILLER.has(raw[i + 2]) && !isWeak(raw[i + 2]) && holding(idx, [raw[i + 1], raw[i + 2]]).length)) {
      out.push({ type: "kinds", word: `${qty} ${raw[++i]}` });
      continue;
    }
    const unit = UNITS[raw[i + 1]];
    if (unit) i++;
    if (!qty) continue;
    const spoken = `${qty}${unit ? ` ${raw[i]}` : ""}`;
    out.push({ type: "qty", qty, unit: unit || null, said: unit ? raw[i] : "", spoken });
  }
  return out;
}

// Split a run of words into item names and other words, so that each piece fits one item.
function pieces(idx, words) {
  const best = [{ score: 0, cut: [] }];
  for (let end = 1; end <= words.length; end++) {
    let top = { ...best[end - 1], cut: [...best[end - 1].cut, { other: words[end - 1] }] };
    for (let start = Math.max(0, end - 7); start < end; start++) {
      const span = words.slice(start, end);
      if (FILLER.has(span[0]) || FILLER.has(span.at(-1))) continue;
      const named = span.filter((w) => !FILLER.has(w));
      const hits = holding(idx, named);
      if (!hits.length) continue;
      const score = best[start].score + hits[0].sum - 0.6;
      if (score > top.score) top = { score, cut: [...best[start].cut, { words: named, hits }] };
    }
    best.push(top);
  }
  return best.at(-1).cut;
}

const unitOf = (item, names) => (names ? Object.keys(item.uoms).find((u) => names.includes(u.toLowerCase())) : "");

// A dictated remark, word for word, without the "daal do ki" before it.
function remarkOf(said) {
  const words = said.trim().split(/\s+/).filter(Boolean);
  const is = (i, set) => set.has((words[i] || "").toLowerCase().normalize("NFC").replace(/[,.;:।?!-]+$/, ""));
  let i = 0;
  while (is(i, WRITE.before)) i++;
  if (is(i, WRITE.verb)) for (i++; is(i, WRITE.after); ) i++;
  if (is(i, WRITE.that)) i++;
  return words.slice(i).join(" ").replace(/[\s,.;।]+$/, "");
}

// A row of items, quantities, actions and other words.
function rowOf(idx, text) {
  const row = [];
  let run = [];
  const flush = () => {
    if (run.length) for (const piece of pieces(idx, run)) row.push(piece.hits ? { type: "item", ...piece } : { type: "other", word: piece.other });
    run = [];
  };
  for (const token of read(text, idx)) {
    const act = token.type === "word" && (REMOVE.has(token.word) ? "remove" : SET.has(token.word) ? "set" : ADD.has(token.word) ? "add" : null);
    if (token.type === "word" && !act) run.push(...unjoin(idx, token.word));
    else {
      flush();
      if (token.type === "kinds") row.push({ type: "other", word: token.word, remark: true });
      else row.push(act ? { type: "act", act } : token);
    }
  }
  flush();
  return row;
}

// Is this the quantity for an item said before a pause? "teen box", "20 piece blue", but not "paanch minute"
// and not "do box gulal yellow", which is an order of its own.
export function continues(idx, whole) {
  const row = rowOf(idx, whole.split(NOTE)[0]).filter((t) => !["break", "off", "discount"].includes(t.type) && !(t.type === "other" && FILLER.has(t.word)));
  if (row[0]?.type !== "qty") return false;
  const items = row.filter((t) => t.type === "item" && !t.words.every(isWeak)).length;
  if (items) return row.filter((t) => t.type === "qty").length > items;
  return !row.some((t) => t.type === "other" && !t.remark && !REMARK.has(t.word) && !isWeak(t.word));
}
// "gulal pink paanch" ... "percent discount", and "discount" ... "paanch": `tail` is how the sentence before ended.
export function completes(tail, text) {
  const raw = text.toLowerCase().normalize("NFC").match(/\d+(?:\.\d+)?|[\p{L}\p{M}]+|%/gu) || [];
  return tail === "number" ? percentAt(raw, 0) > 0 : tail === "discount" && isNumber(raw[0]) && raw.length <= 3 && !(raw[1] in UNITS);
}

// The sentence before the pause and what came after it, as one. A quantity goes in front of a dictated remark.
export function joined(before, after, note) {
  if (note) return `${before} ${after}`;
  // No comma or full stop in between: "gulal pink. teen box gulal yellow do box" has the three boxes for the pink.
  const open = (text) => text.replace(/[\s,.;।?!]+$/, "");
  const at = before.search(NOTE);
  return at < 0 ? `${open(before)} ${after}` : `${open(before.slice(0, at))} ${open(after)} ${before.slice(at).trim()}`;
}

// The model on the tablet reads a sentence again at its end, and at times that loses words: "gulal pink do box 5
// percent" became "gulal pink though boxed per cent". `live` is what it read just before. It is taken when it says
// more of an order and is not merely the beginning of the sentence.
export function clearer(idx, live, final) {
  const says = (text) => {
    const { suggestions, off } = match(idx, text);
    return suggestions.reduce((sum, s) => sum + 1 + !s.guessed + (s.off !== undefined), off ? 1 : 0);
  };
  const words = (text) => text.trim().split(/\s+/).length;
  return live && words(live) >= words(final) * 0.75 && says(live) > says(final) ? live : final;
}

// `text` is one sentence, `lines` the order so far. Returns suggestions:
// { action: add|set|remark|remove, options: [item, ...], qty, uom, remarks, noUnit },
// `note`: a remark said without an item, for the one before; and `unclear`: a quantity was heard for something that is not recognised. A choice between items is not
// unclear: the salesperson makes it. `open`: what is still to come, "count" or "note"; `named`: an item was said.
// `off` on a suggestion is a discount in percent; the one of the result, { off, all }, was said without an item.
export function match(idx, whole, lines = []) {
  // Only the first "remark" counts: a later one is a word of it.
  const cut = whole.match(NOTE);
  const text = cut ? whole.slice(0, cut.index) : whole;
  const dictated = cut ? remarkOf(whole.slice(cut.index + cut[0].length)) : "";
  const all = rowOf(idx, text);
  // Discounts are set aside with their place, so that they come between nothing.
  const offs = [];
  const row = [];
  const items = all.some((t) => t.type === "item");
  for (const t of all) {
    if (t.type === "off") offs.push({ ...t, at: row.length });
    else if (t.type === "money") row.push(items ? { type: "other", word: t.word, remark: true } : { type: "lost" });
    else if (t.type !== "discount") row.push(t);
  }
  const ending = all.findLast((t) => t.type !== "break");
  const tail = cut ? "" : ending?.type === "discount" ? "discount" : ending?.type === "qty" && !ending.unit ? "number" : "";

  // 1. "pink", "large": an item when it has a quantity of its own, else a remark.
  const isQty = (t) => t?.type === "qty";
  const solid = row.filter((t) => !(t.type === "other" && FILLER.has(t.word)));
  solid.forEach((t, i) => {
    if (t.type !== "item" || !t.words.every(isWeak)) return;
    const before = solid[i - 1];
    const after = solid[i + 1];
    // Is the quantity before it that of an earlier item?
    let taken = false;
    for (let j = i - 2; isQty(before) && solid[j] && !isQty(solid[j]) && solid[j].type !== "act"; j--) taken ||= solid[j].type === "item";
    let own = isQty(after) || after?.type === "act" || (isQty(before) && !taken);
    // "water balloons 100 carton, green 20 pink 30": no such item in pink, so it is about the balloons.
    const main = solid.slice(0, i).findLast((s) => s.type === "item" && !s.weak && s.words.some((w) => !isWeak(w)));
    if (own && main && !holding(idx, [...main.words.filter((w) => !isWeak(w) && !/^[#\d]/.test(w)), ...t.words]).length) {
      own = false;
      const mate = isQty(after) ? after : isQty(before) && !taken ? before : null;
      if (mate) Object.assign(mate, { type: "other", word: mate.spoken, remark: true });
    }
    if (offs.length && !main && !solid.some((s) => s !== t && s.type === "item")) own = true; // "pink pe 5 percent"
    if (own) t.weak = true;
    else Object.assign(t, { type: "other", word: t.words.join(" "), remark: true });
  });

  // 2. Which item each quantity belongs to: the one it is said before, or after.
  const first = row.find((t) => t.type === "item" || t.type === "qty");
  const leading = first?.type === "qty";
  const found = [];
  const near = (from, by, far) => {
    for (let i = from + by; row[i] && (far || row[i].type !== "break") && row[i].type !== "qty"; i += by) if (row[i].type === "item") return row[i];
  };
  row.forEach((t, i) => {
    if (t.type === "item") found.push(t);
    if (t.type !== "qty") return;
    // In its own part of the sentence first; "pack of 500, 10 box" has a comma in between.
    const order = leading ? [1, -1] : [-1, 1];
    const sides = [false, true].flatMap((far) => order.map((by) => near(i, by, far)));
    const owner = sides.find((item) => item && !item.count);
    if (owner) owner.count = t;
    else t.lost = true;
  });
  // A discount goes to the item before it, or to the one after when it was said first.
  let loose = null; // without an item: for the one said last, or for all of them
  const early = offs[0] && !row.slice(0, offs[0].at).some((t) => t.type === "item");
  for (const { off, all: every, at } of offs) {
    const before = row.slice(0, at).findLast((t) => t.type === "item");
    const after = row.slice(at).find((t) => t.type === "item");
    const owner = every ? null : early ? after || before : before || after;
    if (owner) owner.off = off;
    else loose = { off, all: every };
  }

  // 3. Remarks and actions go to the item before them, or the first one after.
  let current = null;
  let waiting = [];
  let words = [];
  let note = "";
  const starts = (w) => w && (w.remark || REMARK.has(w.word) || isWeak(w.word));
  const settle = () => {
    if (words.some((w) => w.remark || REMARK.has(w.word) || isWeak(w.word))) {
      const kept = words.filter((w) => w.remark || !FILLER.has(w.word)).map((w) => w.word).join(" ");
      if (current) current.remarks = [current.remarks, kept].filter(Boolean).join(", ");
      // Starts with an unknown word: that may be an item heard wrongly, and its remark is not for another one.
      else if (!found.length && starts(words.find((w) => w.remark || !FILLER.has(w.word)))) note = [note, kept].filter(Boolean).join(", ");
    }
    words = [];
  };
  for (const t of row) {
    if (t.type === "other") words.push(t);
    else if (t.type === "item") {
      settle();
      current = t;
      if (waiting.length) t.act = waiting.pop();
      waiting = [];
    } else if (t.type === "act") {
      settle();
      if (t.act === "add" || !current) waiting = [t.act];
      else if (current.act !== "remove") current.act = t.act;
    } else if (t.type === "break") settle();
  }
  settle();
  if (dictated) {
    if (found.length) found.at(-1).remarks = [found.at(-1).remarks, dictated].filter(Boolean).join(", ");
    else note = [note, dictated].filter(Boolean).join(", ");
  }

  // 4. One item, or a few to choose from.
  const inOrder = new Set(lines.map((l) => l.code));
  let family = [];
  const suggestions = [];
  const unclear = row.some((t) => t.lost || t.type === "lost");
  for (const t of found) {
    let hits = t.hits;
    const changing = t.act === "set" || t.act === "remove";
    if (changing) {
      const there = hits.filter((h) => inOrder.has(h.entry.item.code));
      if (there.length) hits = there;
      else if (t.act === "remove") continue;
    } else if (!t.count && (t.remarks || t.off !== undefined)) {
      // Only a remark or a discount: about the one already in the order, if there is one.
      const there = hits.filter((h) => inOrder.has(h.entry.item.code) && h.sum >= hits[0].sum * 0.93);
      if (there.length) hits = there;
    }
    if (t.weak && family.length && hits.length > 1) {
      const kin = holding(idx, [...family, ...t.words]);
      if (kin.length) hits = kin;
    }
    const strong = t.words.filter((w) => !isWeak(w) && !/^[#\d]/.test(w));
    if (strong.length) family = strong;
    const top = hits[0];
    let options = hits.filter((h) => h.sum >= top.sum * 0.93);
    // The whole name was said: "Water Gun Large" is not also "Tank Water Gun Large".
    const whole = options.filter((h) => h.cover > 0.88);
    if (whole.length === 1) options = whole;
    options.sort((a, b) => a.entry.rank - b.entry.rank);
    // One common word in passing, without a quantity, is talk.
    if (options.length > 1 && !t.count && !t.remarks && t.off === undefined && (!strong.length || (!t.act && t.words.length === 1))) continue;
    const items = options.slice(0, 4).map((h) => h.entry.item);
    const uom = unitOf(items[0], t.count?.unit);
    const known = items.length === 1 && inOrder.has(items[0].code);
    const cheaper = t.off !== undefined;
    // An item of the order said again: with a remark it is about that line, alone it is talk.
    const again = known && t.act !== "remove" && t.act !== "add" && (!t.count || lines.some((l) => l.code === items[0].code && Number(l.qty) === t.count.qty && (!uom || l.uom === uom)));
    if (again && !t.count && !t.remarks && !cheaper) continue;
    let action = t.act === "remove" ? "remove" : t.act === "set" && known && t.count ? "set" : "add";
    if (again && t.remarks) action = "remark";
    else if (cheaper && t.act !== "remove" && (again || (!t.count && items.every((i) => inOrder.has(i.code))))) action = "discount";
    if (action === "add" && t.off === 0 && !t.count) continue; // no discount to take off
    suggestions.push({
      action,
      options: items,
      qty: t.count?.qty || 1,
      guessed: !t.count,
      uom: uom || "",
      noUnit: t.count?.unit && !uom ? t.count.said : "",
      remarks: t.remarks || "",
      ...(cheaper && action !== "remove" && { off: t.off }),
    });
  }
  const last = found.at(-1);
  let open = last && !last.count && last.act !== "remove" && last.words.some((w) => !isWeak(w)) ? "count" : "";
  if (cut && (!dictated || GOES_ON.has(dictated.split(" ").at(-1).toLowerCase()))) open = "note";
  return { suggestions, unclear, note, open, off: loose, tail, named: found.length > 0 };
}

// The likeliest items for a phrase that was not clear, for the model to choose from.
export function likely(idx, text, limit = 40) {
  const score = new Map();
  for (const t of read(text, idx)) {
    if (t.type !== "word" || FILLER.has(t.word)) continue;
    for (const [name, s] of meanings(idx, t.word)) {
      const { weight, holders } = idx.index.get(name);
      for (const entry of holders) score.set(entry, (score.get(entry) || 0) + weight * s);
    }
  }
  const usual = idx.list.slice(0, limit);
  const hits = [...score].sort((a, b) => b[1] - a[1]).slice(0, limit).map(([entry]) => entry);
  return [...new Set([...hits, ...usual])].slice(0, limit).map((entry) => entry.item.code);
}
