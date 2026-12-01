# Podklady na písanie diplomovej práce

V tomto priečinku sú analýzy, finálne exporty a vysvetlenia, z ktorých sa čerpá
pri písaní práce. Nie je to pracovný adresár runnerov ani dataset.

## Súčasný experiment

Matica porovnáva 8 ramien na modeli Qwen2.5-Coder-7B-Instruct v dvoch úlohách,
testing (Methods2Test) a refaktoring, so 100 prípadmi na rameno
(najviac 800 generovaní na úlohu). Ramená zodpovedajú `ARMS` v
`src/llm_ontology/benchmarks/matrix_support.py` a `refactoring_matrix.py`:

| Rameno | Čo dostane model |
|---|---|
| `qwen_base` | základný model bez doplnkov |
| `onto_project` | základný model a blok projektovej ontológie |
| `skills` | základný model a SKILL.md |
| `skills_onto` | SKILL.md a blok ontológie |
| `rag_single` | retrieval z jednej kolekcie (`mixed`) |
| `ft_testing` / `ft_refactoring` | LoRA adaptér `b2_<úloha>_v3` |
| `ft_v3_onto` | adaptér `b2_<úloha>_v3` a blok ontológie |
| `ft_onto` | adaptér `b2_<úloha>_onto` a blok ontológie |

Finálne behy sú `testing-matrix-20261122-rag2` a `refactoring-matrix-20261121`.
Príkazy a protokoly sú v [docs/evaluation/](../docs/evaluation/README.md).

## Štruktúra

| Priečinok | Obsah |
|---|---|
| [2026-11-21_preco_ontologia_nepomohla](2026-11-21_preco_ontologia_nepomohla/README.md) | predbežné hypotézy, prečo ontológia ani skill nepriniesli zlepšenie |
| [2026-11-22_vysledky_evalu](2026-11-22_vysledky_evalu/README.md) | finálne reporty oboch matíc (testing, refaktoring) |
| [2026-11-22_hlbkova_analyza_evalu](2026-11-22_hlbkova_analyza_evalu/README.md) | typy chýb, nesúhlasné páry, podskupiny, RAG, štatistická sila |
| [2026-11-22_ontologia_podla_typu_pripadu](2026-11-22_ontologia_podla_typu_pripadu/README.md) | či ontológia pomohla pri niektorom type prípadu alebo refaktoringu |
| [2026-11-22_najcastejsie_chyby](2026-11-22_najcastejsie_chyby/README.md) | najčastejšie chyby základného modelu a FT ramien |
| [2026-11-22_adaptery_vo_vahovom_priestore](2026-11-22_adaptery_vo_vahovom_priestore/README.md) | podobnosť LoRA adaptérov s ontológiou a bez nej vo váhach |
| [2026-11-23_navrh_slucka_c_d](2026-11-23_navrh_slucka_c_d/README.md) | návrh opravnej slučky bez ontológie (C) a s ontológiou a SHACL (D), SHACL tvary a príklady |
| [2026-11-27_pilot_slucka_c_d1_d2](2026-11-27_pilot_slucka_c_d1_d2/README.md) | skúška mechanizmu slučky C, D1, D2 s náhradným modelom, bez výsledkov Qwen |
| [2026-11-30_slucka_c_d_vysledky](2026-11-30_slucka_c_d_vysledky/README.md) | výsledky opravnej slučky C, D1, D2, D3, D3o na 95 úlohách refaktorovania |
| [2026-12-01_slucka_qwen35](2026-12-01_slucka_qwen35/README.md) | druhý beh slučky s opravujúcim modelom Qwen3.5-9B (premýšľanie, teplota 0,6) a porovnanie s Qwen2.5 |
| [archive/](archive/README.md) | historické podklady: smoke reporty, návrh evaluácií z 13. 11. s ramenom `rag_multi`, handcrafted experiment |

## Ako sem ukladať ďalšie materiály

Každá nová analýza dostane priečinok `<dátum>_<téma>/` s `README.md`. V reporte
uviesť dátum, run ID, protokol, model, menovateľ a obmedzenia interpretácie.
Historické merania sa spätne neprepočítavajú bez samostatne označeného nového reportu.

Živé výsledky behov patria do `artifacts/evaluation/runs/<run-id>/`. Sem idú iba
ich označené finálne exporty a interpretácie.
