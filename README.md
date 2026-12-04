<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/hero-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="./assets/hero-light.svg" />
    <img alt="amenur terminal profile" src="./assets/hero-dark.svg" width="100%" />
  </picture>
</p>

### Hey, I'm amenur 👋

🤖 **Agent wrangler** · 🛡️ **Allergic to rollbacks** · 🦀 **Rust, Python & Cloud**

I build practical AI apps and force coding agents through absurdly strict deterministic CI gates—so `main` stays boring (in the best possible way).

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
    <source media="(prefers-color-scheme: dark)" srcset="./assets/zero-rollback-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="./assets/zero-rollback-light.svg" />
    <img alt="Zero-Rollback PR Delivery Leaderboard" src="./assets/zero-rollback-dark.svg" width="100%" />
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

```text
spec.md  ──▶  builder PR  ──▶  gate.py (complexity <= 10, no bypass)
                                      │
  production bug (GlitchTip) ◀── main ◀── independent evaluator bot
       │
       └──▶  auto regression-test PR  ──▶  back through the gate
```

---

### GitHub Activity

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/activity-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="./assets/activity-light.svg" />
    <img alt="GitHub 30-day commit activity" src="./assets/activity-dark.svg" width="100%" />
  </picture>
</p>

---

<p align="center">
  <samp>
    <a href="https://github.com/amenur/AIL_Helper">oss</a> ·
    <a href="#zero-rollback-leaderboard">zero-rollback stats</a> ·
    <a href="#github-activity">activity</a> ·
    <a href="./scripts/update_stats.py">audit script</a> ·
    <a href="https://github.com/amenur?tab=repositories">repos</a>
  </samp>
</p>
