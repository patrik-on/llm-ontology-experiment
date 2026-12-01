# Opravná slučka C, D1, D2, D3, D3o: výsledky behov (stav k 30. 11. 2026)

Úloha: refaktorovanie Java kódu, opravujúci model Qwen2.5-Coder-7B (Ollama, teplota 0, seed 42,
kontext 32 768 tokenov). Protokol `repair_loop_c_d1_d2_v1`: najviac 3 pokusy a 1 rozbor chyby na
úlohu a variant. Runbook [`docs/evaluation/repair_loop_v1.md`](../../docs/evaluation/repair_loop_v1.md),
plán celého behu [`docs/evaluation/repair_loop_full_plan.md`](../../docs/evaluation/repair_loop_full_plan.md),
kód `src/llm_ontology/repair/`. Dáta behov sú lokálne v `artifacts/evaluation/runs/<run ID>/`
(nie sú v Gite).

Druhý beh s novším opravujúcim modelom Qwen3.5-9B: [2026-12-01_slucka_qwen35](../2026-12-01_slucka_qwen35/README.md).

## Hlavné zistenia

1. **Spätná väzba z pravidiel opravu takmer nezlepšuje.** Pevné pravidlá D1 pridali oproti
   samotnému kontroléru (C) 2 úlohy z 95 (p = 0,69). Pravidlá, ktoré si napísal model sám (D2
   Qwen so šablónou, D3 gpt-oss:20b vlastným SPARQL), nepridali oproti D1 nič (p = 1,0).
2. **Jediný väčší rozdiel má D3o (+6 úloh oproti D1).** Rozdiel však nie je štatisticky
   významný po korekcii na päť porovnaní. S najväčšou pravdepodobnosťou nepochádza z pravidiel:
   D3o prijal iba 2 pravidlá a ani jedno neviedlo k úspechu. gpt-6.2-sol v D3o píše aj diagnózu
   chyby a pri ňom Qwen najmenej často zopakoval tú istú odpoveď. D3o teda meria najmä silný model
   ako diagnostika, nie ako autora pravidiel. Kontrolný variant (D1 a diagnóza od silného modelu
   bez pravidiel) sa nespúšťal, takže to nie je overené.
3. **Hlavná prekážka je opravujúci model.** Qwen v 68 až 80 % opravných pokusov vrátil nezmenenú
   odpoveď bez ohľadu na spätnú väzbu. Aj keď vlastné pravidlo chybu v 2. pokuse správne nahlásilo
   (D2 6×, D3 19×), úloha potom prešla iba 1× a 3×.
4. **Model napíše formálne platné pravidlo, ale zriedka užitočné.** Takmer všetky prijaté pravidlá
   D2 a D3 boli prepisy existujúcich pravidiel D1 bez nového pokrytia. Pri overení na iných
   zadaniach by neprešlo ani jedno zo 41 prijatých pravidiel.

## Celý beh `repair-full-v3-20261128`

95 zadaní zo všetkých 10 štrukturálnych operácií matice
(`--operation all-structural`). Prvý pokus je pre všetky varianty spoločný: prevzatá odpoveď ramena
`onto_project` z matice `refactoring-matrix-20261121` (zhoda S@1 s maticou 95 z 95). Overuje
konečný hodnotiteľ matice; v slučke beží verejný kontrolér (RefactoringMiner).

| Variant | Spätná väzba pri oprave | Kto píše pravidlo |
|---|---|---|
| C | výstup kontroléra a diagnóza | nikto |
| D1 | ako C a hlásenia pevných pravidiel R1 až R9 (báza D1 v3) | človek s pomocou AI, vopred |
| D2 | ako D1 a vlastné pravidlo | Qwen 7B, vyplní šablónu vety v rozbore |
| D3 | ako D1 a vlastné pravidlo | gpt-oss:20b lokálne, vlastný SPARQL |
| D3o | ako D1 a vlastné pravidlo | gpt-6.2-sol cez OpenRouter, vlastný SPARQL; píše aj diagnózu |

Pravidlo sa prijme, ak je formálne platné (iba SELECT nad faktami slovníka, bez konkrétnych mien
v dopyte, dobehne do 20 s). Prijaté pravidlo platí hneď: skontroluje aj 2. pokus tej istej úlohy.

### Úspešnosť

| Variant | S@1 | S@2 | S@3 | opravené zo 44 zlyhaní |
|---|---:|---:|---:|---:|
| C | 51 | 54 | 55 | 4 |
| D1 | 51 | 56 | 57 | 6 |
| D2 | 51 | 55 | 57 | 6 |
| D3 | 51 | 57 | 57 | 6 |
| D3o | 51 | 59 | 63 | 12 |

### Párové porovnania pri S@3 (McNemar, presný test)

| Pár | iba prvý | iba druhý | Δ p.b. | p |
|---|---:|---:|---:|---:|
| D1 vs C | 4 | 2 | +2,1 | 0,688 |
| D2 vs D1 | 2 | 2 | 0,0 | 1,0 |
| D3 vs D1 | 2 | 2 | 0,0 | 1,0 |
| D3o vs D1 | 7 | 1 | +6,3 | 0,070 |
| D3o vs D3 | 6 | 0 | +6,3 | 0,031 |

Pri piatich porovnaniach (Bonferroni, hranica 0,01) nie je významný žiadny rozdiel.

### Podľa operácie (S@3)

| Operácia | n | C | D1 | D2 | D3 | D3o |
|---|---:|---:|---:|---:|---:|---:|
| Extract Method | 9 | 3 | 2 | 2 | 3 | 4 |
| Extract Variable | 10 | 5 | 7 | 5 | 5 | 7 |
| Inline Variable | 10 | 4 | 4 | 4 | 4 | 4 |
| Parameterize Variable | 10 | 1 | 2 | 2 | 2 | 4 |
| Remove Parameter | 8 | 5 | 5 | 5 | 5 | 5 |
| Rename Class | 10 | 9 | 9 | 9 | 9 | 9 |
| Rename Method | 9 | 8 | 8 | 8 | 8 | 9 |
| Rename Parameter | 10 | 9 | 9 | 9 | 9 | 9 |
| Rename Variable | 9 | 7 | 6 | 7 | 7 | 7 |
| Replace Variable With Attribute | 10 | 4 | 5 | 6 | 5 | 5 |

Premenovania sú takmer vyriešené už prvým pokusom. Rozdiely vznikajú pri Extract Variable,
Parameterize Variable a Extract Method.

### Opakované odpovede

Opravné pokusy zhodné s predchádzajúcou odpoveďou: C 68/87, D1 66/85, D2 70/86, D3 69/84,
D3o 56/82.

### Pravidlá od modelov

| | rozbory | návrhy add/revise | prijaté | vlastné pravidlo zachytilo chybu v 2. pokuse | potom úspech |
|---|---:|---:|---:|---:|---:|
| D2 (Qwen, šablóna) | 45 | 18 | 10 | 6 | 1 |
| D3 (gpt-oss:20b) | 45 | 42 | 29 | 19 | 3 |
| D3o (gpt-6.2-sol) | 45 | 2 | 2 | 1 | 0 |

- D2: zamietnutia najmä `covered_report_not_found` (21; model tvrdil, že chybu pokrýva hlásenie,
  ktoré neexistuje), `bad_combination` (5), `evidence_not_found` (3).
- D3: zamietnutia `specific_name` (8; dopyt s konkrétnym menom), `evidence_not_found` (3),
  `bad_query` (2). Dva prepisy (R3, R2) pridali nové pokrytie 5 chýb, ale s 31 a 20 falošnými
  hláseniami.
- D3o: 22× „none“ a 12× zamietnutie `uncited_rule_claim`. Silný model pravidlo väčšinou nenavrhol,
  lebo chybu už pokrývali pravidlá D1.
- Stav pravidiel na konci behu je zmrazený: D2 v10 (sha256 `c9ba4390…`), D3 v29 (`37058553…`),
  D3o v2 (`6f9fad28…`).

### Náklady

| Variant | volania generovania | rozbory | tokeny vstup | tokeny výstup | čas generovania (s) |
|---|---:|---:|---:|---:|---:|
| C | 87 | 45 | 479 022 | 116 270 | 4 266 |
| D1 | 85 | 45 | 486 019 | 114 635 | 4 312 |
| D2 | 86 | 45 | 543 797 | 118 804 | 4 470 |
| D3 | 84 | 45 | 574 279 | 123 139 | 5 076 |
| D3o | 82 | 45 | 550 371 | 105 470 | 3 609 |

Beh sa spustil 28. 11. o 21:50 a skončil pred 29. 11. 13:53 (presný koniec je v `run.log`); Ollama striedala Qwen a gpt-oss. Celková útrata na OpenRouteri za všetky
behy s gpt-6.2-sol bola 1,16 USD (podľa účtu). Z toho 0,36 USD pripadá na replay porovnania autorov
pravidiel, takže na celý beh pripadá približne 0,80 USD, čo zodpovedá odhadu pred behom.

## Predchádzajúce behy (vývoj)

| Beh | Čo | Výsledok |
|---|---|---|
| Pilot Parameterize Variable, R1 v2 | 10 úloh, C/D1/D2 s katalógom | C 0/10, D1 1/10, D2 1/10; Qwen väčšinou poslal tú istú odpoveď, ani spätná väzba v2 ani teplota 0,7 nepomohli |
| Ručná kontrola replayu D2 | 10 rozborov | formálne platných 9/10, správna diagnóza 4/10, správne rozhodnutie 9/10 |
| Replaye A/B (R1 v2 + katalóg c1/c2) | 10 rozborov | 9/10 a 10/10 formálne platných, žiadne užitočné add/revise |
| Vývojová sada 20 úloh PV | prvé odpovede | 1/20 správnych; D1 s R1 v2 hlási hlavnú chybu vo všetkých 29 zlyhaniach |
| Porovnanie autorov pravidiel (replay 20 zlyhaní) | voľný SPARQL | Qwen 4 návrhy / 3 platné / 0 by prešlo overením; gpt-oss:20b 17 / 9 / 1; gpt-6.2-sol 5 / 5 / 4 (presnosť 1,0, 0,36 USD) |
| Replay D2 so šablónou (v6, reálne príklady) | 20 zlyhaní | 10 návrhov, 8 platných, 3 dobré, 4 príliš široké |
| Replay D2 s vymyslenými príkladmi | 20 zlyhaní | 8 návrhov, 6 platných, 2 presné; široké pravidlo pri Rename Variable vzniklo aj bez príkladu, čiže je to chyba modelu, nie návodu |

Pokrytie bázy D1 v3 na 732 výstupoch matice: R3 30/46, R4 23/44, R5 3/17, R6 6/17, R7 27/48,
R8 27/46 (3 hlásenia na správnych výstupoch), R9 5/14.

## Obmedzenia interpretácie

- **Jeden beh pri teplote 0.** Žiadny odhad rozptylu; pri iných seedoch sa rozdiely 2 až 6 úloh
  môžu zmeniť.
- **Malá vzorka.** 44 zlyhaní na opravu; rozdiel 6 úloh nie je po korekcii významný.
- **D1 nie je prenos na nové projekty.** Báza D1 v3 vznikla s pomocou AI z chýb matice na tých
  istých úlohách (všeobecné pravidlá bez konkrétnych mien). Meria cielenú spätnú väzbu.
- **D2 a D3 sa líšia v dvoch veciach** (šablóna a model), ich rozdiel nie je čistý efekt šablóny.
- **D2 a D3 majú dlhší prompt rozboru.** Rozdiel oproti D1 môže čiastočne pochádzať z inej
  diagnózy, nie z pravidla.
- **D3o mení aj diagnózu**, nie iba autora pravidiel; kontrola D1 + silná diagnóza chýba.
- **D3o je externý, nedeterministický model** (OpenRouter); beh sa nedá presne zopakovať.
- **Prijatie bez overenia.** Pravidlá sa prijímali iba na formálnu platnosť (odchýlka od pôvodného
  zadania, ktoré žiadalo overenie na odložených príkladoch). Overenie sa iba meralo.
- **Konkrétne mená v texte hlásenia.** Validátor kontroloval mená iba v SPARQL, nie v texte
  hlásenia; napr. pravidlo X3 (D2) hlásilo na inej úlohe mená z úlohy, kde vzniklo. Opravené po
  behu (PR #44), na tento beh to nemá spätný vplyv.
- **Kontrolér v slučke a konečný hodnotiteľ sa nezhodujú** na 19 zo 732 výstupov matice.
- **Rozsah.** Iba refaktorovanie; testovanie a 5 úloh SWE nie sú zahrnuté. Pôvodný D2 s katalógom
  podmienok sa skúšal iba v pilote.
