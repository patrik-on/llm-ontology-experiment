# Opravná slučka s novším opravujúcim modelom Qwen3.5-9B (stav k 1. 12. 2026)

Nadväzuje na [výsledky slučky s Qwen2.5-Coder-7B](../2026-11-30_slucka_c_d_vysledky/README.md).
Run ID `repair-full-q35-20261130`, protokol `repair_loop_c_d1_d2_v1`, 95 úloh refaktorovania,
varianty C, D1, D2, D3, D3o. Runbook [`docs/evaluation/repair_loop_v1.md`](../../docs/evaluation/repair_loop_v1.md),
príkaz v [`docs/evaluation/repair_loop_full_plan.md`](../../docs/evaluation/repair_loop_full_plan.md).

## Prečo druhý beh

V behu `repair-full-v3-20261128` Qwen2.5-Coder-7B v 68 až 81 % opravných pokusov vrátil nezmenenú
odpoveď, nech dostal akúkoľvek spätnú väzbu. Druhý beh preto mení iba opravujúci model, za novší
a o niečo väčší model z rovnakej kategórie malých lokálnych modelov.

## Čo sa zmenilo a čo ostalo

| | Beh 1 (`repair-full-v3-20261128`) | Beh 2 (`repair-full-q35-20261130`) |
|---|---|---|
| Prvý pokus | odpoveď `onto_project` z matice (Qwen2.5) | rovnaká, S@1 zhoda 95 z 95 |
| Opravy (pokusy 2 a 3), rozbory C/D1/D2, pravidlá D2 | `qwen2.5-coder:7b` | `qwen3.5:9b` |
| Premýšľanie | nie (model ho nemá) | áno, 8192 tokenov navyše na volanie |
| Teplota | 0 (top_p 0,9) | 0,6 (top_p 0,95, top_k 20, odporúčanie výrobcu pre kód s premýšľaním) |
| Kontext | 32 768 | 40 960 (32 768 + rozpočet na premýšľanie) |
| D1, D3 (gpt-oss:20b), D3o (gpt-6.2-sol), pool, kontrolér | rovnaké | rovnaké (`dev_pool.json` bajtovo zhodný) |
| Validátor pravidiel | bez kontroly mien v texte hlásenia | s kontrolou mien v texte hlásenia (PR #44) |

Opravujúci model beží cez Ollama `/api/chat` (`--repair-model qwen3.5:9b --repair-think
--repair-model-temperature 0.6`). Adaptéry LoRA sa nepoužívajú v žiadnom z behov.

## Úspešnosť (konečný hodnotiteľ, S@3 z 95)

| Variant | Beh 1: S@1 / S@2 / S@3 | opravené zo 44 | Beh 2: S@1 / S@2 / S@3 | opravené zo 44 |
|---|---|---:|---|---:|
| C | 51 / 54 / 55 | 4 | 51 / 78 / 81 | 30 |
| D1 | 51 / 56 / 57 | 6 | 51 / 79 / 82 | 31 |
| D2 | 51 / 55 / 57 | 6 | 51 / 81 / 83 | 32 |
| D3 | 51 / 57 / 57 | 6 | 51 / 78 / 82 | 31 |
| D3o | 51 / 59 / 63 | 12 | 51 / 82 / 87 | 36 |

## Párové porovnania v behu 2 (S@3, McNemar, presný test)

| Pár | iba prvý | iba druhý | Δ p.b. | p |
|---|---:|---:|---:|---:|
| D1 vs C | 2 | 1 | +1,1 | 1,0 |
| D2 vs D1 | 3 | 2 | +1,1 | 1,0 |
| D3 vs D1 | 3 | 3 | 0,0 | 1,0 |
| D3o vs D1 | 7 | 2 | +5,3 | 0,180 |
| D3o vs D3 | 6 | 1 | +5,3 | 0,125 |

Porovnanie modelov (beh 1 oproti behu 2 pre ten istý variant) je tiež párové, lebo úlohy aj prvé
odpovede sú zhodné. Presné p treba vypočítať z výsledkov po úlohách (`cases/*/<variant>/completion.json`
oboch behov). Pri rozdiele 26 úloh v C je takmer isto významné, ale zatiaľ to nie je vypočítané.

## Podľa operácie (S@3, beh 2)

| Operácia | n | C | D1 | D2 | D3 | D3o |
|---|---:|---:|---:|---:|---:|---:|
| Extract Method | 9 | 8 | 8 | 7 | 8 | 8 |
| Extract Variable | 10 | 7 | 7 | 8 | 7 | 7 |
| Inline Variable | 10 | 10 | 10 | 10 | 10 | 10 |
| Parameterize Variable | 10 | 2 | 4 | 4 | 5 | 8 |
| Remove Parameter | 8 | 8 | 8 | 8 | 7 | 8 |
| Rename Class | 10 | 10 | 10 | 10 | 10 | 10 |
| Rename Method | 9 | 9 | 9 | 9 | 9 | 9 |
| Rename Parameter | 10 | 10 | 10 | 10 | 10 | 10 |
| Rename Variable | 9 | 9 | 9 | 9 | 9 | 9 |
| Replace Variable With Attribute | 10 | 8 | 7 | 8 | 7 | 8 |

Väčšina operácií je vyriešená vo všetkých variantoch. Rozdiely medzi variantmi sú takmer iba pri
Parameterize Variable, kde D3o (8/10) výrazne prevyšuje C (2/10).

## Opakované odpovede

| Variant | Beh 1 | Beh 2 |
|---|---:|---:|
| C | 68/87 | 10/64 |
| D1 | 66/85 | 9/62 |
| D2 | 70/86 | 6/60 |
| D3 | 69/84 | 6/62 |
| D3o | 56/82 | 3/59 |

## Pravidlá od modelov (beh 2)

| | rozbory | add/revise | prijaté | zamietnuté pre konkrétne meno | vlastné pravidlo zachytilo chybu v 2. pokuse / potom úspech |
|---|---:|---:|---:|---:|---|
| D2 (Qwen3.5, šablóna) | 45 | 11 | 2 | 5 | 0 / 0 |
| D3 (gpt-oss:20b) | 45 | 40 | 12 | 22 | 5 / 1 |
| D3o (gpt-6.2-sol) | 45 | 3 | 3 | 0 | 0 / 0 |

- Qwen3.5 v D2 navrhoval pravidlá zdržanlivo (15× „none“). Obe prijaté pravidlá majú presnosť 1,0,
  ale nepridávajú nové pokrytie oproti D1.
- Všetkých 12 prijatých pravidiel D3 sú prepisy R1 bez nového pokrytia.
- Pre konkrétne meno bolo zamietnutých 5 návrhov D2 a 22 návrhov D3 (meno v dopyte, alebo po novom
  aj v texte hlásenia; report tieto dva dôvody nerozlišuje).
- Niektorý rozbor vrátil návrh pravidla ako text namiesto objektu (v D3 sú 2 zamietnutia
  `invalid_proposal`); report na tom spadol a po oprave (PR #49) taký návrh nepočíta medzi add/revise.
- Zmrazené stavy: D2 v2 (sha256 `66af5d15…`), D3 v12 (`6eaf6ff7…`), D3o v3 (`8a745c86…`).

## Náklady (beh 2)

| Variant | volania gen. | tokeny výstup | čas gen. (s) |
|---|---:|---:|---:|
| C | 64 | 644 953 | 12 346 |
| D1 | 62 | 619 252 | 11 745 |
| D2 | 60 | 784 153 | 14 933 |
| D3 | 62 | 520 447 | 11 266 |
| D3o | 59 | 484 976 | 9 195 |

Oproti behu 1 je výstupných tokenov 4 až 6× viac (premýšľanie) a generovanie trvá asi 3× dlhšie na
variant. Beh trval od 30. 11. približne 21:40 do 1. 12. približne 16:00 na RTX 3080 Laptop (16 GB,
model asi 7,8 GB VRAM).

## Hlavné zistenia

1. **Silnejší opravujúci model je hlavná páka.** S rovnakou spätnou väzbou opraví Qwen3.5-9B 30 až 36
   zo 44 zlyhaní, Qwen2.5-Coder-7B 4 až 12. Nový model na spätnú väzbu reaguje (nezmenená odpoveď
   v 5 až 16 % pokusov namiesto 68 až 81 %).
2. **Pravidlá ani pri silnejšom modeli neprinášajú významné zlepšenie.** D1, D2 a D3 sú v rozmedzí ±1
   úlohy od C. D3o je opäť najlepší (+5 oproti D1, p = 0,18), opäť najmä pri Parameterize Variable.
3. **Poradie variantov sa medzi modelmi zachovalo** (C ≤ D1 ≈ D2 ≈ D3 < D3o), čo podporuje, že malý
   náskok D3o nie je náhoda jedného behu, hoci samostatne nie je významný.

## Obmedzenia

- **Zmenilo sa viac vecí naraz:** model, premýšľanie, teplota a kontext. Efekt patrí balíku „novší
  model s premýšľaním“, nie samotnému modelu.
- **Teplota 0,6:** jeden nedeterministický beh; opakovanie dá iné čísla. Beh 1 bol pri teplote 0.
- **Validátor sa medzi behmi zmenil** (kontrola mien v hláseniach); týka sa iba prijímania pravidiel.
- **Rozbory C/D1/D2 robí v behu 2 tiež Qwen3.5**, takže sa zlepšila aj diagnóza, nie iba oprava.
- **Prvý pokus ostáva od Qwen2.5**: S@1 je v oboch behoch 51 a beh 2 nemeria, ako by Qwen3.5 zvládol
  prvý pokus sám.
- **Pri štarte sa omylom spustil druhý proces** na asi 1 minútu. Nedokončil žiadne volanie modelu;
  úloha `marv-ad051aa…` (C) mala kontrolu prvého pokusu vytvorenú dvakrát s rovnakým výsledkom.
  `run.log` sa tým vyprázdnil, výsledky sú v `calls.jsonl` a `cases/`.
- Platia aj obmedzenia behu 1 (malá vzorka, D1 vytvorené z chýb matice, prijatie bez overenia, len
  refaktorovanie).
