<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/amenur/amenur/main/assets/hero-dark.svg?v=2026-12-05" />
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/amenur/amenur/main/assets/hero-light.svg?v=2026-12-05" />
    <img alt="amenur terminal profile" src="https://raw.githubusercontent.com/amenur/amenur/main/assets/hero-dark.svg?v=2026-12-05" width="100%" />
  </picture>
</p>

<p align="center">
  <a href="https://amenur.github.io">
    <img src="https://img.shields.io/badge/Blog-amenur.github.io-1f6feb?style=for-the-badge&logo=astro&logoColor=white&labelColor=0d1117" alt="Blog — amenur.github.io" />
  </a>
  <a href="https://amenur.github.io/rss.xml">
    <img src="https://img.shields.io/badge/RSS-Feed-f26522?style=for-the-badge&logo=rss&logoColor=white&labelColor=0d1117" alt="RSS Feed" />
  </a>
  <a href="#zero-rollback-leaderboard">
    <img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/amenur/amenur/main/data/badge.json&style=for-the-badge&labelColor=0d1117" alt="Zero-Rollback PRs" />
  </a>
</p>

### Hey, I'm amenur 👋

🛠️ **Builder of things** · 🛡️ **Allergic to rollbacks** · 📐 **Boring `main` by design**

Engineer focused on building practical things that work and keep working—backed by strict deterministic verification so shipping stays fast and `main` stays boring (in the best possible way). I also keep engineering notes on my [open-notebook blog](https://amenur.github.io).

---

### What I'm building

**Open source**
- 🦀 [**`AIL_Helper`**](https://github.com/amenur/AIL_Helper) — tells you if your GPU can *actually* run that local LLM (`tok/s` from memory bandwidth, FLOPS & MoE active params) and sets up `llama.cpp` + Open WebUI.
- 🧱 [**`terraform_modules`**](https://github.com/amenur/terraform_modules) — reusable Terraform IaC building blocks.
- ☸️ [**`k8s`**](https://github.com/amenur/k8s) & [**`packer`**](https://github.com/amenur/packer) — Kubernetes experiments and immutable machine images.

**In the wild *(private repos — names & audited PR counts only)***
- 🔒 `facturey` · `CONTROL` · `software-factory` · `SecretArIo` · `gcp_terraform` · `control-horario-espana`

---

### Zero-Rollback Leaderboard

Because shipping fast only counts if you don't have to undo it at 2 a.m. Updated daily by GitHub Actions across my owned repos—**any repo with even a single revert or rollback gets kicked off the board**.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/amenur/amenur/main/assets/zero-rollback-dark.svg?v=2026-12-04" />
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/amenur/amenur/main/assets/zero-rollback-light.svg?v=2026-12-04" />
    <img alt="Zero-Rollback PR Delivery Leaderboard" src="https://raw.githubusercontent.com/amenur/amenur/main/assets/zero-rollback-dark.svg?v=2026-12-04" width="100%" />
  </picture>
</p>

<details>
<summary>How the audit works (no magic, no private leaks)</summary>

- [`scripts/update_stats.py`](./scripts/update_stats.py) (zero dependencies, Python 3 stdlib) runs daily via GitHub Actions on all owned non-fork repos with at least 1 merged PR.
- Any repo with a `Revert`/`rollback`/`backout` PR, revert label, or revert commit on the default branch is **excluded** from the clean ranking (code references like `db.rollback()` are ignored).
- Private repos are read with a read-only token and **only aggregate counts** land in [`data/stats.json`](./data/stats.json)—zero private code, commit messages, or links are ever published.

</details>

---

### How my factory ships (in 10 seconds)

<p align="center">
  <img alt="How My Factory Ships" src="https://raw.githubusercontent.com/amenur/amenur/main/assets/how-my-factory-ships-v2.jpg" width="100%" />
</p>

---

### GitHub Activity

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/amenur/amenur/main/assets/activity-dark.svg?v=2026-12-04" />
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/amenur/amenur/main/assets/activity-light.svg?v=2026-12-04" />
    <img alt="GitHub Contribution Matrix" src="https://raw.githubusercontent.com/amenur/amenur/main/assets/activity-dark.svg?v=2026-12-04" width="100%" />
  </picture>
</p>

---

<p align="center">
  <samp>
    <a href="https://amenur.github.io">blog</a> ·
    <a href="https://github.com/amenur/AIL_Helper">oss</a> ·
    <a href="#zero-rollback-leaderboard">zero-rollback stats</a> ·
    <a href="#github-activity">activity</a> ·
    <a href="./scripts/update_stats.py">audit script</a> ·
    <a href="https://github.com/amenur?tab=repositories">repos</a>
  </samp>
</p>
