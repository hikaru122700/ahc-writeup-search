/* AHC 解説検索: plain JavaScript, no dependencies. Hash routing so it works on any static host. */
(function () {
  "use strict";
  var Core = window.AhcSearchCore;
  var esc = Core.escapeHtml;
  var main = document.getElementById("main");
  var data = { records: null, contests: null, similar: null, stats: null, index: null };
  var PAGE = 30;
  var shown = PAGE;
  var KIND = { short: "短期", long: "長期" };

  function getJson(name) {
    return fetch("data/" + name).then(function (r) {
      if (!r.ok) throw new Error(name + " を読み込めませんでした (HTTP " + r.status + ")");
      return r.json();
    });
  }
  function ensure(key, file, pick) {
    if (data[key]) return Promise.resolve(data[key]);
    return getJson(file).then(function (d) { data[key] = pick(d); return data[key]; });
  }
  var loadIndex = function () {
    return ensure("records", "index.json", function (d) { return d.records; }).then(function (r) {
      if (!data.index) data.index = Core.buildIndex(r);
      return r;
    });
  };
  var loadContests = function () { return ensure("contests", "contests.json", function (d) { return d.contests; }); };
  var loadSimilar = function () { return ensure("similar", "similar.json", function (d) { return d.similar; }); };
  var loadStats = function () {
    return ensure("stats", "stats.json", function (d) {
      var ov = d.groups.overall.share;
      d.approaches = d.approaches.slice().sort(function (x, y) {
        if (x === "その他") return 1; if (y === "その他") return -1; return (ov[y] || 0) - (ov[x] || 0);
      });
      return d;
    });
  };

  // ---- URL state -------------------------------------------------
  function parseHash() {
    var h = location.hash.replace(/^#/, "") || "/";
    var qi = h.indexOf("?");
    var path = qi >= 0 ? h.slice(0, qi) : h;
    var params = new URLSearchParams(qi >= 0 ? h.slice(qi + 1) : "");
    return { path: path, params: params };
  }
  function stateFromParams(p) {
    return {
      q: p.get("q") || "",
      kind: p.get("kind") || "all",
      rank: p.get("rank") || "all",
      who: p.get("who") || "all",
      approaches: p.getAll("a"),
      classes: p.getAll("c"),
      interactive: p.get("int") || "all",
      ns: p.get("ns") === "1",
      sort: p.get("sort") || ""
    };
  }
  function paramsFromState(s) {
    var p = new URLSearchParams();
    if (s.q) p.set("q", s.q);
    if (s.kind !== "all") p.set("kind", s.kind);
    if (s.rank !== "all") p.set("rank", s.rank);
    if (s.who !== "all") p.set("who", s.who);
    s.approaches.forEach(function (a) { p.append("a", a); });
    s.classes.forEach(function (c) { p.append("c", c); });
    if (s.interactive !== "all") p.set("int", s.interactive);
    if (s.ns) p.set("ns", "1");
    if (s.sort) p.set("sort", s.sort);
    return p;
  }
  function filtersFromState(s) {
    return {
      kind: s.kind,
      maxRank: s.rank === "all" ? null : parseInt(s.rank, 10),
      official: s.who === "official" ? true : s.who === "participant" ? false : null,
      interactive: s.interactive === "yes" ? true : s.interactive === "no" ? false : null,
      approaches: s.approaches,
      classes: s.classes,
      includeNonSolution: s.ns
    };
  }

  // ---- shared pieces ---------------------------------------------
  var CLASS_JA = {
    "grid/puzzle": "盤面・パズル", "simulation/stochastic": "シミュレーション・確率", "graph": "グラフ",
    "packing/placement": "詰め込み・配置", "selection": "選択", "scheduling": "スケジューリング",
    "geometry": "幾何", "routing": "経路", "multi-agent": "複数の主体", "interactive": "対話形式", "other": "その他"
  };
  function cl(x) { return CLASS_JA[x] || x; }
  function hl(text, q) { return q ? Core.highlight(text, q) : esc(text); }
  function safeUrl(u) { return /^https?:\/\//i.test(u || "") ? u : ""; }
  function rankText(r) {
    if (r.is_official) return "公式解説";
    return r.rank != null ? r.rank + " 位" : "順位は不明";
  }
  function contestLink(r) {
    return '<a href="#/contest/' + esc(r.contest_id) + '">' + esc(r.contest_id) + "</a>";
  }

  function card(r, q) {
    var url = safeUrl(r.url);
    var summary = (r.summary_ja || "").split("\n").filter(Boolean);
    var html = '<article class="card" data-id="' + r.writeup_id + '">';
    html += '<div class="meta"><span class="badge">' + esc(KIND[r.kind] || r.kind) + "</span>" +
      contestLink(r) + " " + esc(r.contest_title) + " / <strong>" + esc(rankText(r)) + "</strong> / " + esc(r.author) +
      (r.is_solution_writeup ? "" : ' / <span class="badge">解法の解説ではありません</span>') + "</div>";
    html += "<h3>" + hl(r.ja_title || "(題名なし)", q) + "</h3>";
    if (summary.length) {
      html += '<ul class="summary">' + summary.map(function (l) { return "<li>" + hl(l, q) + "</li>"; }).join("") + "</ul>";
    }
    if (r.approach.length) {
      html += '<div class="chips" aria-label="手法">' + r.approach.map(function (a) { return '<span class="chip">' + esc(a) + "</span>"; }).join("") + "</div>";
    }
    if (r.key_ideas.length) {
      html += '<ul class="ideas">' + r.key_ideas.map(function (k) { return "<li>" + hl(k, q) + "</li>"; }).join("") + "</ul>";
    }
    html += '<div class="actions">';
    if (url) html += '<a class="orig" href="' + esc(url) + '" target="_blank" rel="noopener noreferrer">原文を開く (別のタブ)</a>';
    html += '<details class="similar"><summary>似ている解説</summary><div class="sim-body muted">読み込み中です...</div></details>';
    html += "</div></article>";
    return html;
  }

  function wireSimilar(root) {
    root.querySelectorAll("details.similar").forEach(function (d) {
      d.addEventListener("toggle", function () {
        if (!d.open || d.dataset.done) return;
        d.dataset.done = "1";
        var id = d.closest("article").dataset.id;
        var body = d.querySelector(".sim-body");
        Promise.all([loadSimilar(), loadIndex()]).then(function (res) {
          var list = res[0][id] || [];
          var byId = {};
          res[1].forEach(function (r) { byId[r.writeup_id] = r; });
          if (!list.length) { body.textContent = "似ている解説の情報はありません。"; return; }
          body.className = "sim-body";
          body.innerHTML = "<ul>" + list.map(function (p) {
            var r = byId[p[0]];
            if (!r) return "";
            var u = safeUrl(r.url);
            return "<li>" + contestLink(r) + " " + esc(rankText(r)) + " / " + esc(r.author) + " : " +
              (u ? '<a href="' + esc(u) + '" target="_blank" rel="noopener noreferrer">' + esc(r.ja_title) + "</a>" : esc(r.ja_title)) +
              ' <span class="muted">(近さ ' + p[1].toFixed(2) + ")</span></li>";
          }).join("") + "</ul>";
        }).catch(function (e) { body.textContent = String(e.message || e); });
      });
    });
  }

  function optionList(name, items, selected, labelFn) {
    return items.map(function (it) {
      return '<label class="opt"><input type="checkbox" name="' + name + '" value="' + esc(it) + '"' +
        (selected.indexOf(it) >= 0 ? " checked" : "") + "> " + esc(labelFn ? labelFn(it) : it) + "</label>";
    }).join("");
  }
  function radio(name, value, label, cur) {
    return '<label class="opt"><input type="radio" name="' + name + '" value="' + value + '"' +
      (cur === value ? " checked" : "") + "> " + label + "</label>";
  }

  // ---- search view -----------------------------------------------
  function viewSearch(params) {
    var s = stateFromParams(params);
    return Promise.all([loadIndex(), loadStats()]).then(function (res) {
      var records = res[0], stats = res[1];
      var classes = {};
      records.forEach(function (r) { r.problem_class.forEach(function (c) { classes[c] = (classes[c] || 0) + 1; }); });
      var classList = Object.keys(classes).sort(function (a, b) { return classes[b] - classes[a]; });
      var filterOpen = s.kind !== "all" || s.rank !== "all" || s.who !== "all" || s.approaches.length ||
        s.classes.length || s.interactive !== "all" || s.ns || s.sort;
      main.innerHTML =
        "<h1>AtCoder ヒューリスティックコンテストの解説を探す</h1>" +
        '<p class="muted">' + stats.counts.summarised + " 件の解説を AI が要約した索引です。手法・近傍・高速化・問題の種類などの言葉で探せます。</p>" +
        '<form id="f" role="search" autocomplete="off"><div class="searchbar">' +
        '<input type="search" id="q" name="q" aria-label="検索語" placeholder="例: 焼きなましの近傍 / ビームサーチ 評価関数 / インタラクティブ 推定 (/ キーで移動)" value="' + esc(s.q) + '">' +
        '<button type="submit">検索</button></div>' +
        '<details class="filters"' + (filterOpen ? " open" : "") + "><summary>絞り込みと並べ替え</summary><div class=\"filter-grid\">" +
        "<fieldset><legend>コンテストの種類</legend>" + radio("kind", "all", "すべて", s.kind) + radio("kind", "short", "短期 (4 時間ほど)", s.kind) + radio("kind", "long", "長期 (10 日ほど)", s.kind) + "</fieldset>" +
        "<fieldset><legend>順位</legend>" + radio("rank", "all", "すべて", s.rank) + radio("rank", "10", "10 位以内", s.rank) + radio("rank", "50", "50 位以内", s.rank) + "</fieldset>" +
        "<fieldset><legend>書いた人</legend>" + radio("who", "all", "すべて", s.who) + radio("who", "official", "公式の解説", s.who) + radio("who", "participant", "参加者の解説", s.who) + "</fieldset>" +
        "<fieldset><legend>インタラクティブ問題</legend>" + radio("int", "all", "すべて", s.interactive) + radio("int", "yes", "インタラクティブのみ", s.interactive) + radio("int", "no", "それ以外", s.interactive) + "</fieldset>" +
        "<fieldset><legend>手法 (どれか一つに当てはまればよい)</legend>" + optionList("a", stats.approaches, s.approaches) + "</fieldset>" +
        "<fieldset><legend>問題の種類 (どれか一つに当てはまればよい)</legend>" + optionList("c", classList, s.classes, cl) + "</fieldset>" +
        '<fieldset><legend>並べ替え</legend><select name="sort" aria-label="並べ替え">' +
        [["", "関連度 (検索語がなければ新しい順)"], ["rank", "順位が良い順"], ["contest", "コンテスト番号が新しい順"]].map(function (o) {
          return '<option value="' + o[0] + '"' + (s.sort === o[0] ? " selected" : "") + ">" + o[1] + "</option>";
        }).join("") + "</select></fieldset>" +
        '<fieldset><legend>表示</legend><label class="opt"><input type="checkbox" name="ns" value="1"' + (s.ns ? " checked" : "") + "> 解法ではない記事も表示する</label></fieldset>" +
        '</div><button type="button" class="secondary" id="reset">絞り込みを解除</button></details></form>' +
        '<div id="status" class="status" role="status" aria-live="polite"></div><div id="results"></div>';

      var form = document.getElementById("f");
      var qEl = document.getElementById("q");
      function readState() {
        var fd = new FormData(form);
        return {
          q: qEl.value.trim(), kind: fd.get("kind") || "all", rank: fd.get("rank") || "all",
          who: fd.get("who") || "all", interactive: fd.get("int") || "all",
          approaches: fd.getAll("a"), classes: fd.getAll("c"), ns: fd.get("ns") === "1", sort: fd.get("sort") || ""
        };
      }
      function renderResults(state, more) {
        if (!more) shown = PAGE;
        var rows = Core.search(data.index, records, state.q, filtersFromState(state), state.sort || null);
        var box = document.getElementById("results");
        var slice = rows.slice(0, shown);
        document.getElementById("status").textContent = rows.length + " 件が見つかりました" +
          (rows.length > shown ? " (先頭の " + shown + " 件を表示)" : "") + "。";
        box.innerHTML = slice.map(function (r) { return card(r.rec, state.q); }).join("") +
          (rows.length > shown ? '<div class="more"><button type="button" class="secondary" id="more">さらに表示する</button></div>' : "");
        wireSimilar(box);
        var more_ = document.getElementById("more");
        if (more_) more_.addEventListener("click", function () { shown += PAGE; renderResults(state, true); });
      }
      function sync(push) {
        var state = readState();
        var p = paramsFromState(state).toString();
        var h = "#/" + (p ? "?" + p : "");
        if (location.hash !== h) {
          if (push) location.hash = h; // goes through hashchange -> full render
          else history.replaceState(null, "", h);
        }
        if (!push) renderResults(state, false);
      }
      var timer = null;
      qEl.addEventListener("input", function () { clearTimeout(timer); timer = setTimeout(function () { sync(false); }, 200); });
      form.addEventListener("change", function () { sync(false); });
      form.addEventListener("submit", function (e) { e.preventDefault(); sync(false); });
      document.getElementById("reset").addEventListener("click", function () {
        location.hash = "#/" + (qEl.value.trim() ? "?q=" + encodeURIComponent(qEl.value.trim()) : "");
      });
      renderResults(s, false);
    });
  }

  // ---- contest views ---------------------------------------------
  function yesNo(v) { return v === true ? "はい" : v === false ? "いいえ" : "不明"; }

  function viewContest(id) {
    return Promise.all([loadIndex(), loadContests()]).then(function (res) {
      var records = res[0];
      var c = res[1].filter(function (x) { return x.contest_id === id; })[0];
      if (!c) { main.innerHTML = '<p class="error">コンテスト ' + esc(id) + ' は見つかりませんでした。<a href="#/contests">一覧へ</a></p>'; return; }
      var ws = records.filter(function (r) { return r.contest_id === id; }).sort(function (a, b) {
        var ra = a.rank == null ? 1e9 : a.rank, rb = b.rank == null ? 1e9 : b.rank;
        return ra - rb || a.writeup_id - b.writeup_id;
      });
      var base = "https://atcoder.jp/contests/" + encodeURIComponent(id);
      main.innerHTML = "<p><a href=\"#/contests\">&larr; コンテスト一覧</a></p>" +
        "<h1>" + esc(c.contest_id) + " " + esc(c.title) + "</h1>" +
        "<p>" + esc(c.problem_ja) + "</p>" +
        '<dl class="feat">' +
        "<dt>種類</dt><dd>" + esc(KIND[c.kind] || c.kind) + " (" + esc(c.duration_hours) + " 時間)</dd>" +
        "<dt>終了日</dt><dd>" + esc(c.end_date) + "</dd>" +
        "<dt>問題の種類</dt><dd>" + esc(c.classes.map(cl).join("、")) + "</dd>" +
        "<dt>入力の大きさ</dt><dd>" + esc(c.input_size) + "</dd>" +
        "<dt>実行時間の制限</dt><dd>" + (c.time_limit != null ? esc(c.time_limit) + " 秒" : "不明") + "</dd>" +
        "<dt>得点の方向</dt><dd>" + esc(c.objective === "maximize" ? "大きいほどよい" : c.objective === "minimize" ? "小さいほどよい" : c.objective) + "</dd>" +
        "<dt>乱数を使う問題</dt><dd>" + yesNo(c.randomness) + "</dd>" +
        "<dt>インタラクティブ</dt><dd>" + yesNo(c.interactive) + "</dd>" +
        "<dt>上位 10 位の解説</dt><dd>" + (c.has_top10 ? "あり" : "なし") + "</dd>" +
        "<dt>AtCoder のページ</dt><dd><a href=\"" + base + '/tasks" target="_blank" rel="noopener noreferrer">問題文</a> / <a href="' + base +
        '/editorial" target="_blank" rel="noopener noreferrer">公式の解説</a></dd></dl>' +
        "<h2>このコンテストの解説 (" + ws.length + " 件、順位順)</h2>" +
        ws.map(function (r) { return card(r, ""); }).join("");
      wireSimilar(main);
    });
  }

  function viewContests() {
    return loadContests().then(function (cs) {
      var rows = cs.slice().sort(function (a, b) { return b.end_date.localeCompare(a.end_date); });
      main.innerHTML = "<h1>コンテスト一覧</h1>" +
        '<div class="tablewrap"><table><thead><tr><th>コンテスト</th><th>種類</th><th>終了日</th><th>問題の種類</th><th>解説の数</th><th>上位 10 位の解説</th></tr></thead><tbody>' +
        rows.map(function (c) {
          return '<tr><td><a href="#/contest/' + esc(c.contest_id) + '">' + esc(c.contest_id) + "</a> " + esc(c.title) + "</td><td>" +
            esc(KIND[c.kind] || c.kind) + "</td><td>" + esc(c.end_date) + "</td><td>" + esc(c.classes.map(cl).join("、")) +
            '</td><td class="num">' + c.n_writeups + "</td><td>" + (c.has_top10 ? "あり" : "なし") + "</td></tr>";
        }).join("") + "</tbody></table></div>";
    });
  }

  // ---- statistics ------------------------------------------------
  function pct(x) { return (x * 100).toFixed(1) + "%"; }
  function barCell(share, count) {
    return '<td class="cell"><div class="bar" style="width:' + Math.round(share * 100) + '%"></div><span>' + pct(share) +
      (count != null ? " (" + count + ")" : "") + "</span></td>";
  }
  function viewStats() {
    return loadStats().then(function (st) {
      var names = [["overall", "全体"], ["short", "短期"], ["long", "長期"], ["rank_le_10", "10 位以内"], ["rank_gt_10", "11 位以下"]];
      var c = st.counts;
      var html = "<h1>統計</h1><p class=\"muted\">対象は、解法の解説で要約できた " + c.summarised + " 件です。割合は「その手法を含む解説の数 ÷ 解説の数」で、一つの解説が複数の手法を持つため合計は 100% になりません。</p>" +
        "<h2>手法の割合</h2>" + '<div class="tablewrap"><table><thead><tr><th>手法</th>' +
        names.map(function (n) { return "<th>" + n[1] + "<br><small>解説 " + st.groups[n[0]].n + " 件</small></th>"; }).join("") + "</tr></thead><tbody>" +
        st.approaches.map(function (a) {
          return "<tr><th scope=\"row\">" + esc(a) + "</th>" + names.map(function (n) {
            var g = st.groups[n[0]]; return barCell(g.share[a], g.counts[a]);
          }).join("") + "</tr>";
        }).join("") + "</tbody></table></div>" +
        "<h2>問題の種類ごとの手法の割合</h2>" + '<div class="tablewrap"><table><thead><tr><th>問題の種類</th>' +
        st.approaches.map(function (a) { return "<th>" + esc(a) + "</th>"; }).join("") + "</tr></thead><tbody>" +
        Object.keys(st.class_by_approach).sort(function (a, b) { return st.class_by_approach[b].n - st.class_by_approach[a].n; }).map(function (k) {
          var g = st.class_by_approach[k];
          return "<tr><th scope=\"row\">" + esc(cl(k)) + "<br><small>解説 " + g.n + " 件</small></th>" +
            st.approaches.map(function (a) { return barCell(g.share[a], g.counts[a]); }).join("") + "</tr>";
        }).join("") + "</tbody></table></div>" +
        "<h2>件数</h2><dl class=\"feat\">" +
        [["解説の記事", c.writeups], ["うち解法の解説", c.solution_writeups], ["要約できたもの", c.summarised], ["コンテスト", c.contests],
          ["短期コンテストの記事", c.short_writeups], ["長期コンテストの記事", c.long_writeups], ["公式の解説", c.official_writeups], ["順位が分かるもの", c.rank_known]]
          .map(function (p) { return "<dt>" + p[0] + "</dt><dd>" + p[1] + "</dd>"; }).join("") + "</dl>" +
        '<p class="muted">データ生成: ' + esc(st.generated_at) + "</p>";
      main.innerHTML = html;
    });
  }

  function viewAbout() {
    main.innerHTML = "<h1>このサイトについて</h1>" +
      "<p>AtCoder Heuristic Contest (AHC) の解説記事 (公式の解説と参加者のブログ記事) を、AI が日本語で要約し、手法・近傍・高速化・問題の種類などの項目に整理した索引です。このサイトは AtCoder 株式会社とは関係のない個人の取り組みです。</p>" +
      "<h2>データについて</h2><ul>" +
      "<li>要約は gpt-oss-120b (さくらの AI Engine) が公開記事から自動で作りました。誤り、抜け、順位や得点の取り違えが起こりえます。必ず原文を確認してください。</li>" +
      "<li>順位は AtCoder の結果ページと公式の解説ページから取ったもので、記事の自己申告と食い違うことがあります。</li>" +
      "<li>記事の本文、提出したプログラム、得点は含みません。リンク先の原文の著作権は、それぞれの書き手に帰属します。</li>" +
      "<li>似ている解説は、文章の意味を数値にしたもの (Qwen3-Embedding-4B) の近さで事前に計算してあります。</li></ul>" +
      "<h2>公式の解説</h2><p><a href=\"https://atcoder.jp/contests/archive?ratedType=4\" target=\"_blank\" rel=\"noopener noreferrer\">AtCoder のコンテスト一覧 (ヒューリスティック)</a> から、各コンテストの「解説」ページへ進めます。このサイトの各コンテストのページにも直接のリンクがあります。</p>" +
      "<h2>取り下げの依頼</h2><p>ご自身の記事の掲載を取り下げたい場合や、要約に誤りがある場合は、GitHub のリポジトリの Issue でお知らせください。記事の URL か writeup_id (カードの内部番号) を書いていただければ、速やかに索引から外します。</p>" +
      "<h2>コマンドラインから使う</h2><p>同じ検索をコマンドで行う <code>ahcsearch</code> もあります。データは <code>data/index.json</code> として公開しているので、<code>curl</code> と <code>jq</code> でも使えます。詳しくはリポジトリの README をご覧ください。</p>" +
      "<h2>検索の仕組み</h2><p>題名・要約・工夫・近傍・高速化・タグ・問題文を、日本語は 2 文字ずつに分け、英数字は単語として照合し、語の珍しさと出現回数で順位を付けています (すべてお使いのブラウザの中で動き、検索語は送信されません)。</p>";
    return Promise.resolve();
  }

  // ---- router ----------------------------------------------------
  function setNav(key) {
    document.querySelectorAll("nav a").forEach(function (a) {
      a.classList.toggle("current", a.dataset.nav === key);
      if (a.dataset.nav === key) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
  }
  function route() {
    var h = parseHash();
    var m;
    var job;
    if ((m = /^\/contest\/([A-Za-z0-9_-]+)$/.exec(h.path))) { setNav("contests"); job = viewContest(m[1].toLowerCase()); }
    else if (h.path === "/contests") { setNav("contests"); job = viewContests(); }
    else if (h.path === "/stats") { setNav("stats"); job = viewStats(); }
    else if (h.path === "/about") { setNav("about"); job = viewAbout(); }
    else { setNav("search"); job = viewSearch(h.params); }
    job.catch(function (e) {
      main.innerHTML = '<p class="error">読み込みに失敗しました: ' + esc(e.message || e) +
        "<br>ローカルで開く場合は <code>python -m http.server</code> で配信してください。</p>";
    });
    if (h.path !== "/") window.scrollTo(0, 0);
  }
  window.addEventListener("hashchange", route);
  document.addEventListener("keydown", function (e) {
    var t = e.target.tagName;
    if (e.key === "/" && t !== "INPUT" && t !== "TEXTAREA" && t !== "SELECT") {
      var q = document.getElementById("q");
      if (q) { e.preventDefault(); q.focus(); q.select(); }
    }
  });
  route();
})();
