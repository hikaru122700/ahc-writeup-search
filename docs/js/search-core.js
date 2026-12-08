/* Search core shared by the site (browser) and the parity test (node).
 * The Python port lives in src/ahcsearch/{tokenize,bm25,filters}.py. Keep both identical.
 *
 * Tokenizer: NFKC + lowercase, then
 *   - ASCII words  [a-z0-9]+                    -> one token each
 *   - CJK runs (hiragana, katakana, kanji)      -> character bigrams;
 *     a run of one character becomes a unigram unless it is hiragana.
 * Ranking: BM25 (k1 = 1.2, b = 0.75) over weighted fields (BM25F style term frequency).
 */
(function (root) {
  "use strict";

  var TOKEN_RE = /[a-z0-9]+|[぀-ゟ゠-ヿ㐀-䶿一-鿿]+/g;
  var HIRAGANA_RE = /^[぀-ゟ]$/;
  var K1 = 1.2;
  var B = 0.75;

  // field name -> weight. Arrays are joined with a newline (a bigram never spans it).
  var FIELD_WEIGHTS = {
    ja_title: 3.0,
    tags: 2.0,
    key_ideas: 2.0,
    neighborhoods: 2.0,
    approach: 1.5,
    speedups: 1.5,
    summary_ja: 1.0,
    problem_ja: 0.3
  };

  function normalize(text) {
    return String(text == null ? "" : text).normalize("NFKC").toLowerCase();
  }

  function tokenize(text) {
    var out = [];
    var runs = normalize(text).match(TOKEN_RE) || [];
    for (var i = 0; i < runs.length; i++) {
      var run = runs[i];
      var c = run.charCodeAt(0);
      if (c < 128) { out.push(run); continue; }
      var chars = Array.from(run);
      if (chars.length === 1) {
        if (!HIRAGANA_RE.test(chars[0])) out.push(chars[0]);
        continue;
      }
      for (var j = 0; j + 1 < chars.length; j++) out.push(chars[j] + chars[j + 1]);
    }
    return out;
  }

  function fieldText(rec, field) {
    var v = rec[field];
    if (Array.isArray(v)) return v.join("\n");
    return v == null ? "" : String(v);
  }

  function buildIndex(records) {
    var docs = [];
    var df = new Map();
    var total = 0;
    for (var i = 0; i < records.length; i++) {
      var tf = new Map();
      var len = 0;
      for (var field in FIELD_WEIGHTS) {
        var w = FIELD_WEIGHTS[field];
        var toks = tokenize(fieldText(records[i], field));
        for (var t = 0; t < toks.length; t++) {
          tf.set(toks[t], (tf.get(toks[t]) || 0) + w);
          len += w;
        }
      }
      tf.forEach(function (_v, term) { df.set(term, (df.get(term) || 0) + 1); });
      docs.push({ tf: tf, len: len });
      total += len;
    }
    return { docs: docs, df: df, n: records.length, avgdl: records.length ? total / records.length : 0 };
  }

  function uniqueTokens(query) {
    var seen = new Set();
    var out = [];
    var toks = tokenize(query);
    for (var i = 0; i < toks.length; i++) {
      if (!seen.has(toks[i])) { seen.add(toks[i]); out.push(toks[i]); }
    }
    return out;
  }

  /* Returns [{i: recordIndex, score}] for every record with a non-zero score, best first. */
  function bm25(index, query) {
    var terms = uniqueTokens(query);
    var idf = terms.map(function (t) {
      var d = index.df.get(t) || 0;
      return Math.log(1 + (index.n - d + 0.5) / (d + 0.5));
    });
    var hits = [];
    for (var i = 0; i < index.n; i++) {
      var doc = index.docs[i];
      var norm = K1 * (1 - B + B * doc.len / index.avgdl);
      var score = 0;
      for (var k = 0; k < terms.length; k++) {
        var f = doc.tf.get(terms[k]);
        if (f) score += idf[k] * f * (K1 + 1) / (f + norm);
      }
      if (score > 0) hits.push({ i: i, score: score });
    }
    return hits;
  }

  function rankSortKey(rec) { return rec.rank == null ? Infinity : rec.rank; }

  function passes(rec, f) {
    if (!f) return true;
    if (!f.includeNonSolution && !rec.is_solution_writeup) return false;
    if (f.kind && f.kind !== "all" && rec.kind !== f.kind) return false;
    if (f.maxRank != null && (rec.rank == null || rec.rank > f.maxRank)) return false;
    if (f.official === true && !rec.is_official) return false;
    if (f.official === false && rec.is_official) return false;
    if (f.interactive === true && rec.interactive !== true) return false;
    if (f.interactive === false && rec.interactive === true) return false;
    if (f.approaches && f.approaches.length &&
        !f.approaches.some(function (a) { return rec.approach.indexOf(a) >= 0; })) return false;
    if (f.classes && f.classes.length &&
        !f.classes.some(function (c) { return rec.problem_class.indexOf(c) >= 0; })) return false;
    return true;
  }

  function contestNumber(rec) {
    var m = /(\d+)$/.exec(rec.contest_id);
    return m ? parseInt(m[1], 10) : 0;
  }

  /* sort: "relevance" | "rank" | "contest". Returns [{rec, score}]. */
  function search(index, records, query, filters, sort) {
    var q = String(query || "").trim();
    var rows;
    if (q) {
      rows = bm25(index, q).map(function (h) { return { rec: records[h.i], score: h.score, i: h.i }; });
    } else {
      rows = records.map(function (r, i) { return { rec: r, score: 0, i: i }; });
    }
    rows = rows.filter(function (r) { return passes(r.rec, filters); });
    var mode = sort || (q ? "relevance" : "contest");
    rows.sort(function (a, b) {
      var d = 0;
      if (mode === "relevance") d = b.score - a.score;
      else if (mode === "rank") d = rankSortKey(a.rec) - rankSortKey(b.rec);
      else if (mode === "contest") d = contestNumber(b.rec) - contestNumber(a.rec);
      if (d !== 0 && !isNaN(d)) return d;
      if (mode !== "rank") {
        var r = rankSortKey(a.rec) - rankSortKey(b.rec);
        if (r !== 0 && !isNaN(r)) return r;
      }
      return a.rec.writeup_id - b.rec.writeup_id;
    });
    return rows;
  }

  /* Highlight helper: returns HTML with <mark> around query tokens. Text is escaped. */
  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function highlight(text, query) {
    var norm = normalize(text);
    var terms = uniqueTokens(query);
    if (!terms.length) return escapeHtml(text);
    // Matching is done on the normalised text; if normalisation changed the length
    // the original cannot be indexed position-wise, so display the normalised text.
    var shown = norm.length === String(text).length ? String(text) : norm;
    var mark = new Array(norm.length).fill(false);
    for (var k = 0; k < terms.length; k++) {
      var t = terms[k];
      var from = 0, at;
      while ((at = norm.indexOf(t, from)) >= 0) {
        for (var p = at; p < at + t.length; p++) mark[p] = true;
        from = at + 1;
      }
    }
    var html = "", open = false;
    for (var i = 0; i < shown.length; i++) {
      if (mark[i] && !open) { html += "<mark>"; open = true; }
      if (!mark[i] && open) { html += "</mark>"; open = false; }
      html += escapeHtml(shown[i]);
    }
    if (open) html += "</mark>";
    return html;
  }

  var api = {
    tokenize: tokenize, buildIndex: buildIndex, bm25: bm25, passes: passes,
    search: search, highlight: highlight, escapeHtml: escapeHtml,
    FIELD_WEIGHTS: FIELD_WEIGHTS, K1: K1, B: B
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.AhcSearchCore = api;
})(typeof window !== "undefined" ? window : globalThis);
