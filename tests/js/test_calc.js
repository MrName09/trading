// Testează site/js/calc.js pe tests/cases.json. Rulare: node tests/js/test_calc.js
"use strict";
const path = require("path");
const fs = require("fs");
const calc = require(path.join(__dirname, "..", "..", "site", "js", "calc.js"));

const data = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "cases.json"), "utf8"));
const tol = data.tolerance;
let failed = 0;

function close(a, b) {
  if (a === null || b === null) return a === b;
  return Math.abs(a - b) <= Math.max(tol, tol * Math.abs(b));
}

for (const c of data.cases) {
  if (c.expected_error) {
    try {
      calc.calculate(c.input);
      console.log(`EȘEC ${c.id}: aștepta eroarea ${c.expected_error}`);
      failed++;
    } catch (e) {
      if (e.code !== c.expected_error) {
        console.log(`EȘEC ${c.id}: eroare ${e.code}, aștepta ${c.expected_error}`);
        failed++;
      }
    }
    continue;
  }
  const r = calc.calculate(c.input);
  for (const [k, v] of Object.entries(c.expected)) {
    if (!close(r[k], v)) {
      console.log(`EȘEC ${c.id} ${k}: ${r[k]} != ${v}`);
      failed++;
    }
  }
}

// F5: probabilitatea minimă (break-even)
for (const c of data.breakeven_cases || []) {
  const r = calc.breakEven(c.input);
  for (const [k, v] of Object.entries(c.expected)) {
    const ok = (typeof v === "string" || v === null) ? r[k] === v : close(r[k], v);
    if (!ok) { console.log(`EȘEC ${c.id} ${k}: ${r[k]} != ${v}`); failed++; }
  }
}

// daysUntil
if (calc.daysUntil("2026-01-31", "2026-01-01T15:00:00Z") !== 30) { console.log("EȘEC daysUntil"); failed++; }

if (failed) {
  console.log(`${failed} verificări au eșuat`);
  process.exit(1);
}
console.log(`TOATE CAZURILE AU TRECUT (${data.cases.length} cazuri + ${(data.breakeven_cases || []).length} break-even)`);
