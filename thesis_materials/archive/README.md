# Archív historických podkladov

Tu sú podklady zo starších etáp projektu. Súčasnú maticu (8 ramien, testing
a refaktoring) neopisujú a jej výsledky nenahrádzajú. Necháva sa to tu kvôli
dohľadateľnosti a ako motivácia súčasného návrhu.

| Priečinok / súbor | Čo to je | Prečo je to historické |
|---|---|---|
| [reports/smoke_baseline_v1_2026-08.md](reports/smoke_baseline_v1_2026-08.md), [reports/smoke_baseline_v2_2026-08-21.md](reports/smoke_baseline_v2_2026-08-21.md) | reporty Direct/RAG/MultiRAG na 24 ručných smoke prípadoch s proxy metrikami | smoke evaluátor už neexistuje, metriky nie sú porovnateľné so súčasnými maticami |
| [reports/evaluation_design_2026-11-13.md](reports/evaluation_design_2026-11-13.md) | návrh evaluácií z 13. 11. 2026 | počíta s inou sadou ramien vrátane `rag_multi`, ktoré sa vo finálnych maticiach nepoužilo |
| [handcrafted_skills/](handcrafted_skills/README.md) | experiment so SKILL.md a AGENTS.md, smoke prípady, manifest dôkazov | starý experiment; výsledky sa nepripočítavajú k novým maticiam |

Surové dôkazy pod `handcrafted_skills/evidence/` sú ignorované Gitom a v checkoute
nie sú. Pri prenose projektu treba preniesť ich osobitne.
