/*
 * Setări ale site-ului. Singurul lucru pe care s-ar putea să vrei să-l completezi este `repo`
 * (ex. "nume-utilizator/merger-arb-site"), folosit pentru linkurile „Editează în GitHub”.
 * Pe GitHub Pages (nume.github.io/repo) este detectat automat; pe Cloudflare Pages completează-l aici.
 */
window.MA_CONFIG = {
  repo: "",
  branch: "main",
  defaultTaxPct: 16,
  // F5: dacă true, impozitul reduce și pierderea (ca și cum ar fi deductibilă). Implicit false (prudent).
  // Păstrează aceeași valoare ca breakeven.tax_on_loss din config/settings.yaml.
  breakevenTaxOnLoss: false
};
