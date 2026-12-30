/* Filter „ML-Regime“ (SA.indicators.calcRegime) ohne Zukunftswissen.
   Bis 2026-12-30 kamen die Perzentile aus der gesamten Kursreihe: das Regime eines Tages hing von späteren Kursen ab.
   Geprüft wird an der echten landing/js/indicators.js:
     1. Präfix-Eigenschaft: das Regime von Tag j ist dasselbe, egal wie viele spätere Tage die Reihe enthält
        (auch für die Filtermaske aus applyFilter).
     2. Unabhängige Nachrechnung je Tag (Rang nur gegen Werte bis einschließlich dieses Tages).
     3. Der letzte Tag stimmt mit der früheren Rechnung über die ganze Reihe überein (Dashboard-Anzeige unverändert).
     4. Kein Regime vor REGIME_MIN_REFERENZ Vergleichswerten.
   Aufruf: node scripts/js/probe_regime_kausal.js [Pfad zu indicators.js]   (Exit 0 grün, 1 rot) */
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const REPO = path.resolve(__dirname, '..', '..');
const datei = process.argv[2] || path.join(REPO, 'landing/js/indicators.js');

let fehler = 0;
const pruefe = (b, was) => { console.log((b ? '  ok   ' : '  FEHL ') + was); if (!b) fehler++; };

const win = { SA: { __release: function () {} } };
win.window = win;
vm.runInNewContext(fs.readFileSync(datei, 'utf8'), win);
const I = win.SA.indicators;

// Reihe mit festem Zufall: 3000 Tage, in der zweiten Hälfte dreifache Schwankung und Abwärtsdrift. Mit Perzentilen
// aus der ganzen Reihe verschiebt die zweite Hälfte die Einordnung der ersten.
let z = 20261230;
const zufall = () => { z = (z * 1103515245 + 12345) % 2147483648; return z / 2147483648; };
const normal = () => { let s = 0; for (let k = 0; k < 12; k++) s += zufall(); return s - 6; };
const closes = [100];
for (let i = 1; i < 3000; i++) {
  const spaet = i >= 1500;
  closes.push(closes[i - 1] * Math.exp((spaet ? -0.0004 : 0.0005) + (spaet ? 0.03 : 0.01) * normal()));
}
const P = 20;
const voll = I.calcRegime(closes, P);

// ── 1. Präfix-Eigenschaft ───────────────────────────────────────────────────────────────────────────────────────────
console.log('Präfix-Eigenschaft:');
for (const k of [400, 900, 1499, 1501, 2200, 2999]) {
  const teil = I.calcRegime(closes.slice(0, k), P);
  let ab = 0;
  for (let j = 0; j < k; j++) if (teil[j] !== voll[j]) ab++;
  pruefe(ab === 0, `Regime der ersten ${k} Tage unabhängig von späteren Kursen (Abweichungen: ${ab})`);
}
const f = [{ type: 'Regime', condition: 'Regime != Bear', period: P }];
const mVoll = I.applyFilter(closes, f), mTeil = I.applyFilter(closes.slice(0, 1400), f);
let mab = 0;
for (let j = 0; j < 1400; j++) if (mVoll[j] !== mTeil[j]) mab++;
pruefe(mab === 0, `Filtermaske der ersten 1400 Tage unabhängig von späteren Kursen (Abweichungen: ${mab})`);
pruefe(mVoll.slice(0, 1400).some(Boolean) && mVoll.slice(0, 1400).some(x => !x), 'Maske trennt (nicht durchgehend wahr oder falsch)');

// ── 2. Unabhängige Nachrechnung ─────────────────────────────────────────────────────────────────────────────────────
console.log('Nachrechnung je Tag:');
const ret = [], vol = [];
for (let i = 0; i < closes.length; i++) {
  if (i < P) { ret.push(null); vol.push(null); continue; }
  const d = [];
  for (let j = i - P + 1; j <= i; j++) d.push(Math.log(closes[j] / closes[j - 1]));
  const m = d.reduce((a, b) => a + b, 0) / d.length;
  ret.push(closes[i] / closes[i - P] - 1);
  vol.push(Math.sqrt(d.reduce((a, b) => a + (b - m) * (b - m), 0) / d.length) * Math.sqrt(252));
}
const rang = (arr, bis) => { let kleiner = 0, anzahl = 0; for (let j = P; j <= bis; j++) { anzahl++; if (arr[j] < arr[bis]) kleiner++; } return [kleiner / anzahl, anzahl]; };
const soll = closes.map((_, i) => {
  if (i < P) return null;
  const [rp, anzahl] = rang(ret, i), [vp] = rang(vol, i);
  if (anzahl < I.REGIME_MIN_REFERENZ) return null;
  return rp > 0.60 && vp < 0.70 ? 'Bull' : (rp < 0.33 || vp > 0.75) ? 'Bear' : 'Sideways';
});
let nab = 0;
for (let i = 0; i < closes.length; i++) if (soll[i] !== voll[i]) nab++;
pruefe(nab === 0, `alle ${closes.length} Tage gleich der Nachrechnung (Abweichungen: ${nab})`);
const arten = new Set(voll.filter(Boolean));
pruefe(arten.has('Bull') && arten.has('Bear') && arten.has('Sideways'), 'alle drei Regime kommen vor');

// ── 3. Letzter Tag = frühere Rechnung über die ganze Reihe ──────────────────────────────────────────────────────────
console.log('Letzter Tag:');
const n = closes.length - 1;
const gr = (arr) => { let kleiner = 0, anzahl = 0; for (let j = P; j <= n; j++) { anzahl++; if (arr[j] < arr[n]) kleiner++; } return kleiner / anzahl; };
const rpL = gr(ret), vpL = gr(vol);
const alt = rpL > 0.60 && vpL < 0.70 ? 'Bull' : (rpL < 0.33 || vpL > 0.75) ? 'Bear' : 'Sideways';
pruefe(voll[n] === alt, `letzter Tag ${voll[n]} = Rechnung über die ganze Reihe (${alt})`);

// ── 4. Mindestmenge ─────────────────────────────────────────────────────────────────────────────────────────────────
console.log('Mindestmenge:');
pruefe(I.REGIME_MIN_REFERENZ === 252, 'REGIME_MIN_REFERENZ = 252');
const erster = voll.findIndex(x => x !== null);
pruefe(erster === P + 251, `erstes Regime am Index ${erster} (Soll ${P + 251})`);
pruefe(I.calcRegime(closes.slice(0, 200), P).every(x => x === null), 'Reihe mit 200 Tagen: kein Regime');
const kurz = I.applyFilter(closes.slice(0, 200), f);
pruefe(kurz.every(x => x === false), 'Filter ohne Regime ist für jede Bedingung falsch');

console.log(fehler ? `\nROT: ${fehler} Fehler` : '\nGRÜN');
process.exit(fehler ? 1 : 0);
