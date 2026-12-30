/**
 * SeasonAlpha — Technische Indikatoren & Filter-Engine
 * (Port von shared/indicators.py + shared/indicator_filter_ui.py)
 * =====================================================
 * Berechnet: SMA, EMA, RSI, Bollinger Bands, MACD, LBR Oscillator
 * Filter-Engine: applyIndicatorFilter() gibt Boolean-Array zurueck.
 * UI: renderFilterSidebar() rendert Sidebar-Controls.
 */

window.SA.__release('%%RELEASE%%');   // Releasekennung (landing/js/methode.js) — muss erste Anweisung bleiben
var SA = window.SA || {};

SA.indicators = {

  // ── Berechnungen (Zwilling: shared/indicators.py, Wächter scripts/verify_indikator_zwillinge.py) ──
  // Vertrag für fehlende Kurse (null/undefined/NaN), seit 2026-11-15 gleich in Python: SMA/Bollinger — ein Fenster mit
  // Lücke ist unbestimmt; EMA/RSI/MACD — gerechnet auf den gültigen Kursen, Ergebnis an deren Stellen, Lücke bleibt null.
  // Vorher rechnete JS null als 0 und NaN vergiftete die EMA-Folge (Codex 2026-11-15).
  _gueltig: function(v) { return typeof v === 'number' && !isNaN(v); },

  /** Werte nur an gültigen Stellen rechnen und an ihre Positionen zurücklegen */
  _aufGueltigen: function(closes, fn) {
    var idx = [], werte = [];
    for (var i = 0; i < closes.length; i++) if (SA.indicators._gueltig(closes[i])) { idx.push(i); werte.push(closes[i]); }
    var result = new Array(closes.length).fill(null);
    if (idx.length === closes.length) return fn(werte);
    var teil = fn(werte);
    for (var j = 0; j < idx.length; j++) result[idx[j]] = teil[j];
    return result;
  },

  /** Simple Moving Average — Fenster mit Lücke = null */
  calcSMA: function(closes, period) {
    var result = new Array(closes.length).fill(null);
    for (var i = period - 1; i < closes.length; i++) {
      var sum = 0, ok = true;
      for (var j = i - period + 1; j <= i; j++) {
        if (!SA.indicators._gueltig(closes[j])) { ok = false; break; }
        sum += closes[j];
      }
      if (ok) result[i] = sum / period;
    }
    return result;
  },

  /** Exponential Moving Average (SMA-Startwert über die ersten 'period' gültigen Werte) */
  calcEMA: function(closes, period) {
    return SA.indicators._aufGueltigen(closes, function(c) {
      var result = new Array(c.length).fill(null);
      if (c.length < period) return result;
      var k = 2 / (period + 1), sum = 0;
      for (var i = 0; i < period; i++) sum += c[i];
      result[period - 1] = sum / period;
      for (var i = period; i < c.length; i++) result[i] = c[i] * k + result[i - 1] * (1 - k);
      return result;
    });
  },

  /** Relative Strength Index (0-100) nach Wilder */
  calcRSI: function(closes, period) {
    // Kein Verlust bei Gewinn → 100, keine Bewegung → null (unbestimmt). Bis 2026-11-15 wurde dann RS = 100 gesetzt
    // und eine nur steigende Reihe ergab 99,0099 statt 100 (Audit mit Codex; Zwilling shared/indicators.calc_rsi).
    function rsiAus(g, v) { return v > 0 ? 100 - 100 / (1 + g / v) : (g > 0 ? 100 : null); }
    return SA.indicators._aufGueltigen(closes, function(c) {
      var result = new Array(c.length).fill(null);
      if (c.length < period + 1) return result;
      var gains = [], losses = [];
      for (var i = 1; i < c.length; i++) {
        var d = c[i] - c[i - 1];
        gains.push(d > 0 ? d : 0);
        losses.push(d < 0 ? -d : 0);
      }
      // Erste Durchschnitte (SMA)
      var avgGain = 0, avgLoss = 0;
      for (var i = 0; i < period; i++) { avgGain += gains[i]; avgLoss += losses[i]; }
      avgGain /= period; avgLoss /= period;
      result[period] = rsiAus(avgGain, avgLoss);
      // Weitere Werte (Wilder-Glaettung)
      for (var i = period; i < gains.length; i++) {
        avgGain = (avgGain * (period - 1) + gains[i]) / period;
        avgLoss = (avgLoss * (period - 1) + losses[i]) / period;
        result[i + 1] = rsiAus(avgGain, avgLoss);
      }
      return result;
    });
  },

  /** Bollinger Bands → {middle, upper, lower} */
  calcBollinger: function(closes, period, numStd) {
    numStd = numStd || 2.0;
    var middle = SA.indicators.calcSMA(closes, period);
    var upper = new Array(closes.length).fill(null);
    var lower = new Array(closes.length).fill(null);

    for (var i = period - 1; i < closes.length; i++) {
      if (middle[i] === null) continue;
      var sumSq = 0;
      for (var j = i - period + 1; j <= i; j++) sumSq += (closes[j] - middle[i]) * (closes[j] - middle[i]);
      var std = Math.sqrt(sumSq / period);
      upper[i] = middle[i] + numStd * std;
      lower[i] = middle[i] - numStd * std;
    }
    return { middle: middle, upper: upper, lower: lower };
  },

  /** MACD → {macd, signal, histogram} */
  calcMACD: function(closes, fast, slow, signal) {
    fast = fast || 12; slow = slow || 26; signal = signal || 9;
    var emaFast = SA.indicators.calcEMA(closes, fast);
    var emaSlow = SA.indicators.calcEMA(closes, slow);
    var macdLine = new Array(closes.length).fill(null);
    for (var i = 0; i < closes.length; i++) {
      if (emaFast[i] !== null && emaSlow[i] !== null) macdLine[i] = emaFast[i] - emaSlow[i];
    }
    // Signal = EMA der gültigen MACD-Linie (calcEMA überspringt null — führende und Lücken), wie Python calc_ema
    var signalLine = SA.indicators.calcEMA(macdLine, signal);

    var histogram = new Array(closes.length).fill(null);
    for (var i = 0; i < closes.length; i++) {
      if (macdLine[i] !== null && signalLine[i] !== null) histogram[i] = macdLine[i] - signalLine[i];
    }
    return { macd: macdLine, signal: signalLine, histogram: histogram };
  },

  /** LBR Oscillator (Linda Bradford Raschke) → {fastline, slowline, histogram} */
  calcLBR: function(closes, fast, slow, smoothing) {
    fast = fast || 3; slow = slow || 10; smoothing = smoothing || 16;
    var r = SA.indicators.calcMACD(closes, fast, slow, smoothing);
    return { fastline: r.macd, slowline: r.signal, histogram: r.histogram };
  },

  /**
   * Carhart (1997) Momentum: 12-Monats-Return minus 1-Monats-Return (Skip-1M).
   * Positiv = anhaltendes Aufwärts-Momentum ohne kurzfristige Reversal-Verzerrung.
   * Quelle: Carhart 1997 + Jegadeesh/Titman 1993 (akademisches UMD-Signal).
   */
  calcMomentum: function(closes, longP, shortP) {
    longP = longP || 252; shortP = shortP || 21;
    var n = closes.length;
    var result = new Array(n).fill(null);
    for (var i = longP; i < n; i++) {
      if (closes[i - longP] <= 0 || closes[i - shortP] <= 0) continue;
      result[i] = (closes[i] / closes[i - longP] - 1) - (closes[i] / closes[i - shortP] - 1);
    }
    return result;
  },

  /**
   * Short-Term Reversal (Jegadeesh 1990): 21-Tage-Return.
   * Negatives Vorzeichen = letzter Monat war schwach → Reversal-Setup.
   * Im Filter: 'StRev < 0' = Down-Month → Mean-Reversion-Einstieg.
   */
  calcStRev: function(closes, period) {
    period = period || 21;
    var n = closes.length;
    var result = new Array(n).fill(null);
    for (var i = period; i < n; i++) {
      if (closes[i - period] > 0) result[i] = closes[i] / closes[i - period] - 1;
    }
    return result;
  },

  /**
   * Markt-Regime via Percentil-Clustering → Array of 'Bull'|'Sideways'|'Bear'|null.
   * Klassifiziert jeden Tag anhand von rolling Return (period Tage) und annualisierter Vola.
   * Bear: niedrige Rendite (< 33. Pz.) ODER hohe Vola (> 75. Pz.)
   * Bull: hohe Rendite (> 60. Pz.) UND moderate Vola (< 70. Pz.)
   * Sideways: Rest.
   * Perzentile je Tag NUR aus den Werten bis einschließlich dieses Tages (wachsendes Fenster). Bis 2026-12-30
   * kamen sie aus der gesamten Reihe: ein Tag wurde gegen Renditen und Schwankungen eingeordnet, die erst später
   * eintraten, und der Filter „ML-Regime“ rechnete Backtests mit Zukunftswissen (das shift(1) in
   * _evalSingleFilter verschiebt nur den Tag, nicht die Vergleichsmenge). Für den letzten Tag der Reihe ist das
   * Ergebnis unverändert, sofern sie REGIME_MIN_REFERENZ Vergleichswerte hat; davor gibt es kein Regime (null).
   */
  REGIME_MIN_REFERENZ: 252,
  calcRegime: function(closes, period) {
    period = period || 20;
    var n = closes.length;
    var retArr = new Array(n).fill(null);
    var volArr = new Array(n).fill(null);
    for (var i = period; i < n; i++) {
      var ret = closes[i] / closes[i - period] - 1;
      var drets = [];
      for (var j = i - period + 1; j <= i; j++) {
        if (closes[j - 1] > 0) drets.push(Math.log(closes[j] / closes[j - 1]));
      }
      if (drets.length < 2) continue;
      var dm = 0;
      for (var k = 0; k < drets.length; k++) dm += drets[k];
      dm /= drets.length;
      var dv = 0;
      for (var k = 0; k < drets.length; k++) dv += (drets[k] - dm) * (drets[k] - dm);
      retArr[i] = ret;
      volArr[i] = Math.sqrt(dv / drets.length) * Math.sqrt(252);
    }
    // Rang = Anteil der bisherigen Werte, die kleiner sind (der eigene Wert zählt in der Menge mit, wie bisher)
    function einfuegen(sorted, val) {
      var lo = 0, hi = sorted.length;
      while (lo < hi) { var mid = (lo + hi) >> 1; if (sorted[mid] < val) lo = mid + 1; else hi = mid; }
      sorted.splice(lo, 0, val);
      return lo / sorted.length;
    }
    var sRet = [], sVol = [];
    var regimes = new Array(n).fill(null);
    for (var i = period; i < n; i++) {
      if (retArr[i] === null) continue;
      var rp = einfuegen(sRet, retArr[i]);
      var vp = einfuegen(sVol, volArr[i]);
      if (sRet.length < SA.indicators.REGIME_MIN_REFERENZ) continue;
      if (rp > 0.60 && vp < 0.70) regimes[i] = 'Bull';
      else if (rp < 0.33 || vp > 0.75) regimes[i] = 'Bear';
      else regimes[i] = 'Sideways';
    }
    return regimes;
  },

  // ── Filter-Engine (1:1 Port von apply_indicator_filter) ──

  /** Registry: Indikatoren + Parameter + Bedingungen */
  REGISTRY: {
    SMA:       { label: 'SMA', params: [{ name: 'period', label: 'Periode', min: 10, max: 400, def: 200 }],
                 conditions: ['Close > SMA', 'Close < SMA'] },
    EMA:       { label: 'EMA', params: [{ name: 'period', label: 'Periode', min: 10, max: 400, def: 200 }],
                 conditions: ['Close > EMA', 'Close < EMA'] },
    RSI:       { label: 'RSI', params: [{ name: 'period', label: 'Periode', min: 5, max: 30, def: 14 },
                                         { name: 'threshold', label: 'Schwelle', min: 0, max: 100, def: 50 }],
                 conditions: ['RSI > Threshold', 'RSI < Threshold'] },
    Bollinger: { label: 'Bollinger', params: [{ name: 'period', label: 'Periode', min: 10, max: 50, def: 20 },
                                               { name: 'num_std', label: 'Std', min: 1, max: 3, def: 2, step: 0.5 }],
                 conditions: ['Close > Upper Band', 'Close < Lower Band', 'Close inside Bands'] },
    MACD:      { label: 'MACD', params: [{ name: 'fast', label: 'Fast', min: 5, max: 26, def: 12 },
                                          { name: 'slow', label: 'Slow', min: 12, max: 50, def: 26 },
                                          { name: 'signal', label: 'Signal', min: 5, max: 20, def: 9 }],
                 conditions: ['MACD > Signal (bullish)', 'MACD < Signal (bearish)'] },
    LBR:       { label: 'LBR (Raschke)', params: [{ name: 'fast', label: 'Fast', min: 2, max: 10, def: 3 },
                                                    { name: 'slow', label: 'Slow', min: 5, max: 20, def: 10 },
                                                    { name: 'smoothing', label: 'Smoothing', min: 5, max: 30, def: 16 }],
                 conditions: ['LBR > 0 (bullish)', 'LBR < 0 (bearish)'] },
    Regime:    { label: 'ML-Regime', params: [{ name: 'period', label: 'Periode', min: 10, max: 60, def: 20 }],
                 conditions: ['Regime != Bear', 'Regime == Bull', 'Regime == Bear (Mean-Reversion)'] },
    Momentum:  { label: 'Momentum (12M-1M)', params: [
                   { name: 'long_p', label: 'Long (Tage)', min: 200, max: 365, def: 252 },
                   { name: 'short_p', label: 'Short (Tage)', min: 10, max: 30, def: 21 }],
                 conditions: ['Momentum > 0 (bullisch)', 'Momentum < 0 (bärisch)'] },
    StRev:     { label: 'Short-Rev (21d)', params: [{ name: 'period', label: 'Periode', min: 10, max: 40, def: 21 }],
                 conditions: ['StRev < 0 (Down-Monat → Reversal)', 'StRev > 0 (Up-Monat → Trend)'] }
  },

  /**
   * Bewertet einen einzelnen Filter → Boolean-Array.
   * Nutzt shift(1) um Look-Ahead-Bias zu vermeiden.
   */
  _evalSingleFilter: function(closes, f) {
    var n = closes.length;
    var mask = new Array(n).fill(false);
    var type = f.type, cond = f.condition;
    // Gültigkeit ZUERST (Plan /plain-vanilla v5, Punkt 7): fehlt ein Operand (Warm-up, null, NaN), ist die Bedingung
    // für jeden Operator false — auch für „!=" und negierte Bedingungen. Vorher verglich SMA im Warm-up gegen null
    // wie gegen 0 und lieferte „Close > SMA" = true, obwohl es noch keinen SMA gab.
    function ok() {
      for (var a = 0; a < arguments.length; a++) {
        var v = arguments[a];
        if (typeof v !== 'number' || !isFinite(v)) return false;
      }
      return true;
    }

    if (type === 'SMA') {
      var sma = SA.indicators.calcSMA(closes, f.period || 200);
      for (var i = 1; i < n; i++) if (ok(closes[i - 1], sma[i - 1])) mask[i] = cond === 'Close > SMA' ? closes[i - 1] > sma[i - 1] : closes[i - 1] < sma[i - 1];
    } else if (type === 'EMA') {
      var ema = SA.indicators.calcEMA(closes, f.period || 200);
      for (var i = 1; i < n; i++) if (ok(closes[i - 1], ema[i - 1])) mask[i] = cond === 'Close > EMA' ? closes[i - 1] > ema[i - 1] : closes[i - 1] < ema[i - 1];
    } else if (type === 'RSI') {
      var rsi = SA.indicators.calcRSI(closes, f.period || 14);
      var thr = f.threshold || 50;
      for (var i = 1; i < n; i++) if (ok(rsi[i - 1], thr)) mask[i] = cond === 'RSI > Threshold' ? rsi[i - 1] > thr : rsi[i - 1] < thr;
    } else if (type === 'Bollinger') {
      var bb = SA.indicators.calcBollinger(closes, f.period || 20, f.num_std || 2.0);
      for (var i = 1; i < n; i++) {
        if (!ok(closes[i - 1], bb.upper[i - 1], bb.lower[i - 1])) continue;
        if (cond === 'Close > Upper Band') mask[i] = closes[i - 1] > bb.upper[i - 1];
        else if (cond === 'Close < Lower Band') mask[i] = closes[i - 1] < bb.lower[i - 1];
        else mask[i] = closes[i - 1] >= bb.lower[i - 1] && closes[i - 1] <= bb.upper[i - 1];
      }
    } else if (type === 'MACD') {
      var macd = SA.indicators.calcMACD(closes, f.fast || 12, f.slow || 26, f.signal || 9);
      for (var i = 1; i < n; i++) if (ok(macd.macd[i - 1], macd.signal[i - 1])) mask[i] = cond.indexOf('bullish') >= 0 ? macd.macd[i - 1] > macd.signal[i - 1] : macd.macd[i - 1] < macd.signal[i - 1];
    } else if (type === 'LBR') {
      var lbr = SA.indicators.calcLBR(closes, f.fast || 3, f.slow || 10, f.smoothing || 16);
      for (var i = 1; i < n; i++) if (ok(lbr.fastline[i - 1])) mask[i] = cond.indexOf('bullish') >= 0 ? lbr.fastline[i - 1] > 0 : lbr.fastline[i - 1] < 0;
    } else if (type === 'Regime') {
      var regs = SA.indicators.calcRegime(closes, f.period || 20);
      for (var i = 1; i < n; i++) {
        var rg = regs[i - 1];
        if (rg !== 'Bull' && rg !== 'Bear' && rg !== 'Sideways') continue;   // unbekanntes Regime → false, auch für !=
        if (cond === 'Regime != Bear') mask[i] = rg !== 'Bear';
        else if (cond === 'Regime == Bull') mask[i] = rg === 'Bull';
        else mask[i] = rg === 'Bear';
      }
    } else if (type === 'Momentum') {
      var mom = SA.indicators.calcMomentum(closes, f.long_p || 252, f.short_p || 21);
      for (var i = 1; i < n; i++) if (ok(mom[i - 1])) mask[i] = cond.indexOf('bullisch') >= 0 ? mom[i - 1] > 0 : mom[i - 1] < 0;
    } else if (type === 'StRev') {
      var strev = SA.indicators.calcStRev(closes, f.period || 21);
      for (var i = 1; i < n; i++) if (ok(strev[i - 1])) mask[i] = cond.indexOf('Down') >= 0 ? strev[i - 1] < 0 : strev[i - 1] > 0;
    } else {
      mask.fill(true);
    }
    return mask;
  },

  /**
   * Wendet alle Filter mit UND-Verknuepfung an.
   * @param {Array} closes - Close-Preise
   * @param {Array} filters - [{type, condition, period, ...}]
   * @returns {Array} Boolean-Array (true = Tag erfuellt alle Bedingungen)
   */
  applyFilter: function(closes, filters) {
    if (!filters || filters.length === 0) return new Array(closes.length).fill(true);
    var mask = new Array(closes.length).fill(true);
    for (var fi = 0; fi < filters.length; fi++) {
      var fMask = SA.indicators._evalSingleFilter(closes, filters[fi]);
      for (var i = 0; i < mask.length; i++) mask[i] = mask[i] && fMask[i];
    }
    return mask;
  },

  // ── UI: Sidebar Filter-Controls ──

  /**
   * Rendert Indikator-Filter Controls in einem Container.
   * @param {string} containerId - ID des Containers
   * @param {function} onChange - Callback wenn Filter sich aendern
   * @returns {function} getFilters() — liest aktuelle Filter aus
   */
  /** Registry für programmatisches Setzen von Filter-Presets (keyed by containerId) */
  _presetLoaders: {},

  renderFilterUI: function(containerId, onChange) {
    var el = document.getElementById(containerId);
    if (!el) return function() { return []; };

    var _en = !!(SA.i18n && SA.i18n.isEN && SA.i18n.isEN());
    var filterCount = 0;
    var REG = SA.indicators.REGISTRY;
    var types = Object.keys(REG);

    function rebuild() {
      var html = '';
      for (var i = 0; i < filterCount; i++) {
        html += '<div style="background:rgba(255,255,255,.03);border-radius:6px;padding:.5rem;margin-bottom:.5rem">';
        html += '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:.25rem">';
        html += '<b style="font-size:.75rem;color:var(--dim)">Filter ' + (i + 1) + '</b>';
        html += '<button data-rm="' + i + '" style="background:none;border:none;color:var(--red);cursor:pointer;font-size:.875rem">\u2715</button></div>';
        // Typ
        html += '<select data-idx="' + i + '" data-field="type" style="width:100%;margin-bottom:.25rem">';
        for (var t = 0; t < types.length; t++) html += '<option value="' + types[t] + '">' + REG[types[t]].label + '</option>';
        html += '</select>';
        // Bedingung
        html += '<select data-idx="' + i + '" data-field="condition" style="width:100%;margin-bottom:.25rem" id="ind_cond_' + i + '"></select>';
        // Parameter
        html += '<div id="ind_params_' + i + '"></div>';
        html += '</div>';
      }
      html += '<button id="ind_add_btn" style="width:100%;padding:.375rem;background:rgba(232,168,32,.1);border:1px solid rgba(232,168,32,.15);border-radius:6px;color:var(--accent);cursor:pointer;font-size:.75rem">' + (_en ? SA.i18n.t('ind.btn_add_filter') : '+ Filter hinzuf\u00FCgen') + '</button>';
      if (filterCount > 0) {
        var closes = []; // Placeholder
        html += '<div id="ind_badge" style="margin-top:.5rem;font-size:.6875rem;color:var(--accent);text-align:center"></div>';
      }
      el.innerHTML = html;

      // Events binden
      document.getElementById('ind_add_btn').addEventListener('click', function() { filterCount++; rebuild(); if (onChange) onChange(); });
      el.querySelectorAll('button[data-rm]').forEach(function(btn) {
        btn.addEventListener('click', function() { filterCount--; rebuild(); if (onChange) onChange(); });
      });
      el.querySelectorAll('select[data-field="type"]').forEach(function(sel) {
        sel.addEventListener('change', function() { updateConditions(parseInt(sel.dataset.idx)); if (onChange) onChange(); });
        updateConditions(parseInt(sel.dataset.idx));
      });
      el.querySelectorAll('select[data-field="condition"]').forEach(function(sel) {
        sel.addEventListener('change', function() { if (onChange) onChange(); });
      });
    }

    function updateConditions(idx) {
      var typeSel = el.querySelector('select[data-idx="' + idx + '"][data-field="type"]');
      var condSel = document.getElementById('ind_cond_' + idx);
      var paramDiv = document.getElementById('ind_params_' + idx);
      if (!typeSel || !condSel) return;

      var reg = REG[typeSel.value];
      condSel.innerHTML = '';
      for (var c = 0; c < reg.conditions.length; c++) {
        var opt = document.createElement('option');
        opt.value = reg.conditions[c]; opt.textContent = reg.conditions[c];
        condSel.appendChild(opt);
      }

      // Parameter
      var pHtml = '';
      for (var p = 0; p < reg.params.length; p++) {
        var pr = reg.params[p];
        var step = pr.step || 1;
        var prLabel = pr.label;
        if (_en) {
          if (pr.label === 'Periode')  prLabel = SA.i18n.t('ind.param_period');
          if (pr.label === 'Schwelle') prLabel = SA.i18n.t('ind.param_threshold');
        }
        pHtml += '<label style="font-size:.6875rem;color:var(--muted)">' + prLabel +
          ' <input type="number" data-idx="' + idx + '" data-param="' + pr.name + '" value="' + pr.def +
          '" min="' + pr.min + '" max="' + pr.max + '" step="' + step +
          '" style="width:60px;font-size:.75rem"></label> ';
      }
      paramDiv.innerHTML = pHtml;
      paramDiv.querySelectorAll('input').forEach(function(inp) {
        inp.addEventListener('change', function() { if (onChange) onChange(); });
      });
    }

    rebuild();

    // Preset-Loader: programmatisch Filter setzen (für Strategie-Presets)
    SA.indicators._presetLoaders[containerId] = function(filters) {
      filterCount = filters.length;
      rebuild();
      filters.forEach(function(f, i) {
        var typeSel = el.querySelector('select[data-idx="' + i + '"][data-field="type"]');
        if (typeSel) { typeSel.value = f.type; updateConditions(i); }
        var condSel = document.getElementById('ind_cond_' + i);
        if (condSel) condSel.value = f.condition;
        Object.keys(f).forEach(function(k) {
          if (k === 'type' || k === 'condition') return;
          var inp = el.querySelector('input[data-idx="' + i + '"][data-param="' + k + '"]');
          if (inp) inp.value = f[k];
        });
      });
      if (onChange) onChange();
    };

    // Getter: aktuelle Filter auslesen
    return function getFilters() {
      var filters = [];
      for (var i = 0; i < filterCount; i++) {
        var typeSel = el.querySelector('select[data-idx="' + i + '"][data-field="type"]');
        var condSel = document.getElementById('ind_cond_' + i);
        if (!typeSel || !condSel) continue;
        var f = { type: typeSel.value, condition: condSel.value };
        var params = el.querySelectorAll('input[data-idx="' + i + '"]');
        params.forEach(function(inp) {
          f[inp.dataset.param] = parseFloat(inp.value);
        });
        filters.push(f);
      }
      return filters;
    };
  }
};

window.SA = SA;
