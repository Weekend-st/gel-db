(function () {
  var DATA_URL = "https://raw.githubusercontent.com/Weekend-st/gel-db/refs/heads/main/public/gels.json";

  var FALLBACK_DATA = {
    generated_at: "",
    items: []
  };

  var elCalcDist = document.getElementById("g-calc-dist");
  var elCalcHours = document.getElementById("g-calc-hours");
  var elCalcMins = document.getElementById("g-calc-mins");
  var elCalcWeight = document.getElementById("g-calc-weight");
  var elPaceNote = document.getElementById("g-pace-note");
  var elResCarb = document.getElementById("g-res-carb");
  var elResCount = document.getElementById("g-res-count");
  var elResInterval = document.getElementById("g-res-interval");
  var elIntervalKmNote = document.getElementById("g-interval-km-note");
  var elPlans = document.getElementById("g-plans");
  var elUpdatedAt = document.getElementById("g-updated-at");
  var elTbody = document.getElementById("g-tbody");

  var elFilterTexture = document.getElementById("g-filter-texture");
  var elFilterCaffeine = document.getElementById("g-filter-caffeine");
  var elFilterQ = document.getElementById("g-filter-q");

  var allItems = [];
  var loadFailed = false;
  var currentGelCount = 4;
  var sortState = { key: "price_per_100kcal", dir: "asc" };

  function esc(str) {
    var val = str === null || str === undefined ? "" : String(str);
    return val
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function isSafeUrl(url) {
    var s = String(url || "").trim();
    return s.indexOf("https://") === 0 || s.indexOf("http://") === 0;
  }

  function formatCaffeine(mg) {
    var n = Number(mg) || 0;
    return n > 0 ? n + "mg" : "ノンカフェイン";
  }

  function formatShortName(item) {
    var name = String(item.name || "");
    var brand = String(item.brand || "").trim();
    if (brand && name.indexOf(brand) === 0) {
      name = name.slice(brand.length).trim();
    }
    name = name
      .replace(/^アミノバイタル\s*/, "")
      .replace(/\s*\d+g[×x＊]\d+(個|袋|本|食).*$/i, "")
      .replace(/\s*\d+g$/i, "")
      .trim();
    return name || String(item.name || "");
  }

  function getMetric(item, key) {
    var m = item.metrics || {};
    if (key === "price_per_100kcal") {
      if (typeof m.price_per_100kcal === "number") return m.price_per_100kcal;
      var kcal = (Number(item.kcal) || 0) * (Number(item.units) || 1);
      var price = Number(item.price) || 0;
      if (price > 0 && kcal > 0) return (price / kcal) * 100;
      return Infinity;
    }
    if (key === "price_per_carb_g") {
      if (typeof m.price_per_carb_g === "number") return m.price_per_carb_g;
      var carb = (Number(item.carb_g) || 0) * (Number(item.units) || 1);
      var price2 = Number(item.price) || 0;
      if (price2 > 0 && carb > 0) return price2 / carb;
      return Infinity;
    }
    if (key === "carb_g" || key === "caffeine_mg") {
      return Number(item[key]) || 0;
    }
    var val = item[key];
    return typeof val === "number" ? val : String(val || "");
  }

  function updateCalculator() {
    if (!elCalcDist || !elCalcHours || !elCalcMins || !elCalcWeight) return;
    var dist = parseFloat(elCalcDist.value) || 42.195;
    var hours = Math.max(0, parseInt(elCalcHours.value, 10) || 0);
    var mins = Math.max(0, parseInt(elCalcMins.value, 10) || 0);
    var weight = Math.max(35, parseFloat(elCalcWeight.value) || 65);

    var totalMins = Math.max(30, hours * 60 + mins);
    var totalHours = totalMins / 60;

    var pace = totalMins / dist;
    var pMin = Math.floor(pace);
    var pSec = String(Math.round((pace - pMin) * 60)).padStart(2, "0");
    if (elPaceNote) elPaceNote.textContent = "平均ペース " + pMin + ":" + pSec + " /km";

    var rate = 0.8;
    if (dist < 25) rate = 0.5;
    if (dist >= 80) rate = 0.75;

    var totalCarb = Math.round((weight * rate * totalHours) / 5) * 5;
    var totalKcal = totalCarb * 4;
    var count = Math.max(1, Math.round(totalKcal / 110));
    if (dist < 25 && count > 2) count = 2;

    var intervalMin = Math.max(20, Math.round(totalMins / (count + 1)));
    var intervalKm = (dist / (count + 1)).toFixed(1);

    currentGelCount = count;
    if (elResCarb) elResCarb.textContent = totalCarb.toLocaleString();
    if (elResCount) elResCount.textContent = count;
    if (elResInterval) elResInterval.textContent = intervalMin;
    if (elIntervalKmNote) elIntervalKmNote.textContent = "約 " + intervalKm + " km ごとに1本";

    renderPlans(currentGelCount);
  }

  function renderPlans(count) {
    if (!elPlans) return;
    if (!allItems.length) {
      elPlans.innerHTML = "";
      return;
    }
    var byCost = allItems.slice().sort(function (a, b) {
      return getMetric(a, "price_per_100kcal") - getMetric(b, "price_per_100kcal");
    });
    var byCarbCost = allItems.slice().sort(function (a, b) {
      return getMetric(a, "price_per_carb_g") - getMetric(b, "price_per_carb_g");
    });

    var practiceGel = byCost[0];
    var raceGel = byCarbCost[0] || byCost[0];
    var raceCount = Math.min(count, 2);
    var practiceCount = Math.max(0, count - raceCount);

    elPlans.innerHTML =
      '<div class="g-plan">' +
        '<div class="g-plan-title">コスパ重視セット（練習＋本番）</div>' +
        '<div>練習枠 ' + practiceCount + '本: <strong>' + esc(formatShortName(practiceGel)) + '</strong></div>' +
        '<div>本番枠 ' + raceCount + '本: <strong>' + esc(formatShortName(raceGel)) + '</strong></div>' +
      '</div>' +
      '<div class="g-plan">' +
        '<div class="g-plan-title">糖質単価ミニマルセット</div>' +
        '<div>主軸 ' + count + '本: <strong>' + esc(formatShortName(raceGel)) + '</strong></div>' +
      '</div>';
  }

  function updateSortIndicators() {
    var els = document.querySelectorAll("#gel-db-app .g-sort-ind");
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      var col = el.getAttribute("data-for");
      el.textContent = col === sortState.key ? (sortState.dir === "asc" ? "↑" : "↓") : "";
    }
  }

  function buildLinksHtml(item) {
    var amazonUrl = isSafeUrl(item.amazon_url) ? item.amazon_url : (isSafeUrl(item.aff_url) ? item.aff_url : "");
    var rakutenUrl = isSafeUrl(item.rakuten_url) ? item.rakuten_url : "";
    var yahooUrl = isSafeUrl(item.yahoo_url) ? item.yahoo_url : "";

    var btns = [];
    if (amazonUrl) {
      btns.push('<a class="g-btn" href="' + esc(amazonUrl) + '" target="_blank" rel="nofollow sponsored noopener">Amazon</a>');
    }
    if (rakutenUrl) {
      btns.push('<a class="g-btn" href="' + esc(rakutenUrl) + '" target="_blank" rel="nofollow sponsored noopener">楽天</a>');
    }
    if (yahooUrl) {
      btns.push('<a class="g-btn" href="' + esc(yahooUrl) + '" target="_blank" rel="nofollow sponsored noopener">Yahoo!</a>');
    }
    return btns.length ? '<div class="g-links">' + btns.join("") + "</div>" : "";
  }

  function renderTable() {
    if (!elTbody) return;
    var textureVal = elFilterTexture ? elFilterTexture.value : "";
    var cafVal = elFilterCaffeine ? elFilterCaffeine.value : "";
    var q = (elFilterQ ? elFilterQ.value : "").trim().toLowerCase();

    var filtered = allItems.filter(function (item) {
      if (item.status === "expired") return false;
      if (textureVal && (item.texture || "") !== textureVal) return false;
      var caf = Number(item.caffeine_mg) || 0;
      if (cafVal === "free" && caf > 0) return false;
      if (cafVal === "with" && caf <= 0) return false;
      if (q) {
        var hay = (
          (item.name || "") + " " +
          (item.brand || "") + " " +
          (item.texture || "") + " " +
          (item.taste_note || "")
        ).toLowerCase();
        if (hay.indexOf(q) === -1) return false;
      }
      return true;
    });

    filtered.sort(function (a, b) {
      var av = getMetric(a, sortState.key);
      var bv = getMetric(b, sortState.key);
      var cmp = 0;
      if (typeof av === "number" && typeof bv === "number") {
        cmp = av - bv;
      } else {
        cmp = String(av).localeCompare(String(bv), "ja");
      }
      return sortState.dir === "asc" ? cmp : -cmp;
    });

    updateSortIndicators();

    if (!filtered.length) {
      var msg = loadFailed
        ? "データを取得できませんでした。時間をおいて再度お試しください。"
        : "条件に一致する補給食がありません。";
      elTbody.innerHTML = '<tr><td colspan="7">' + msg + "</td></tr>";
      return;
    }

    elTbody.innerHTML = filtered.map(function (item) {
      var p100 = getMetric(item, "price_per_100kcal");
      var pCarb = getMetric(item, "price_per_carb_g");
      var p100Text = Number.isFinite(p100) ? "¥" + Math.round(p100) : "-";
      var pCarbText = Number.isFinite(pCarb) ? "¥" + pCarb.toFixed(1) : "-";
      var linksHtml = buildLinksHtml(item);
      var carbText = (item.carb_g || item.carb_g === 0) ? item.carb_g + "g" : "-";
      var units = Number(item.units) || 1;
      var subMeta = [item.brand || "", units > 1 ? "×" + units : ""].filter(Boolean).join(" / ");

      return (
        "<tr>" +
          "<td><strong>" + esc(formatShortName(item)) + "</strong><div class=\"g-note\">" + esc(subMeta) + "</div></td>" +
          "<td><span class=\"g-badge\">" + esc(item.texture || "-") + "</span></td>" +
          "<td>" + esc(formatCaffeine(item.caffeine_mg)) + "</td>" +
          "<td>" + esc(carbText) + "</td>" +
          "<td>" + p100Text + "</td>" +
          "<td>" + pCarbText + "</td>" +
          "<td><div>" + esc(item.taste_note || "") + "</div>" + linksHtml + "</td>" +
        "</tr>"
      );
    }).join("");
  }

  function loadData() {
    if (elUpdatedAt) elUpdatedAt.textContent = "最終更新: 読み込み中...";
    var url = DATA_URL + "?t=" + Date.now();
    fetch(url, { cache: "no-store" })
      .then(function (res) {
        if (!res.ok) throw new Error("HTTP " + res.status);
        return res.json();
      })
      .then(function (json) {
        var items = Array.isArray(json && json.items) ? json.items : null;
        if (!items) throw new Error("items配列なし");
        allItems = items.filter(function (item) { return item.status !== "expired"; });
        loadFailed = false;
        if (elUpdatedAt) {
          elUpdatedAt.textContent = json.generated_at
            ? "最終更新: " + String(json.generated_at).slice(0, 10)
            : "最終更新: 日付不明";
        }
        renderPlans(currentGelCount);
        renderTable();
      })
      .catch(function (err) {
        console.warn("Gel DB fetch failed:", err);
        allItems = FALLBACK_DATA.items;
        loadFailed = true;
        if (elUpdatedAt) {
          elUpdatedAt.textContent = "最終更新: 取得エラー (" + (err && err.message ? err.message : "unknown") + ")";
        }
        renderPlans(currentGelCount);
        renderTable();
      });
  }

  var calcInputs = [elCalcDist, elCalcHours, elCalcMins, elCalcWeight];
  for (var i = 0; i < calcInputs.length; i++) {
    if (calcInputs[i]) calcInputs[i].addEventListener("input", updateCalculator);
  }

  var filterInputs = [elFilterTexture, elFilterCaffeine, elFilterQ];
  for (var j = 0; j < filterInputs.length; j++) {
    if (filterInputs[j]) {
      filterInputs[j].addEventListener("input", renderTable);
      filterInputs[j].addEventListener("change", renderTable);
    }
  }

  var headers = document.querySelectorAll("#gel-db-app th[data-sort]");
  for (var k = 0; k < headers.length; k++) {
    headers[k].addEventListener("click", function () {
      var key = this.getAttribute("data-sort");
      if (sortState.key === key) {
        sortState.dir = sortState.dir === "asc" ? "desc" : "asc";
      } else {
        sortState.key = key;
        sortState.dir = "asc";
      }
      renderTable();
    });
  }

  updateCalculator();
  loadData();
})();
