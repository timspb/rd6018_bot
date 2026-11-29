# История
2026-11-27/28: создан Pb-Research, канон, источники, отчеты R01–R03, R04-D, CASE-001. CASE-001 ограничен гарантийным обращением.
2026-11-28: оформлены README, RUNBOOK, ROADMAP, DECISIONS, HYPOTHESES, CONCLUSIONS, EXPERIMENT_PROTOCOL, INTEGRATION_RD6018. Начат R04; полные тексты и архив остаются открытой задачей.

2026-11-28: R04 литературный отчет, C10–C12, H11; уточнены границы заводских рекомендаций.

2026-11-28: R05, добавлены C13–C15, H12–H13 и протокол релаксации; попытка скачивания оригинала HTTP403.

2026-11-28: R06, C16–C18, H14, метрологический план DC измерений.

2026-11-28: R07, диагностическая матрица, C19–C21, H15.

2026-11-28: R08, C22–C24/H16; дополнение R04-D по уточнению Cyberpapa.

2026-11-28: D07 — уточнен приоритет беспристрастных исследований над реализацией RD6018/БВ-600.

2026-11-28: R09, D08, REC-001, C25–C27/H17–H18.

2026-11-28: R10, C28–C30/H19, критерии доказанного эффекта и остановки.

2026-11-28: Telegram @zaryadAKBin read-only MTProto authorized; local MCP tools/list, recent, search, invalid-input tests PASS. No Telegram sending functionality.

2026-11-28: first Telegram source triage TG-01..TG-08; plate-thickness image examined, negative Repair case logged; raw Telegram archive kept local and gitignored.

2026-11-28: D09 — закреплен двунаправленный протокол независимой проверки научных и практических источников.

2026-11-28: R11 C20/Пейкерт/температура; проверенный IEC 60095-1:2018 7.1.2, Pavlov JPS 2008 + отрицательный TG контроль. Синтетическая офлайн проверка математики PASS. ROADMAP R11 PARTIAL. Ни RD6018 ни БВ-600 не изменялись.

2026-11-28: R12 совместная наблюдаемость SOC/SOH и проверка независимости моделей; разобраны Wang 2021, Electronics 2023, JEST 2024/2026, VARTA и Telegram; аналитический offline test PASS. R12 PARTIAL. Код/железо RD6018 не тронуты.

2026-11-28: R13 soft-shorts / self-discharge, полнотекстовые Conradt 2023/2024, 5 выводов, 3 гипотезы, offline proof PASS; Roadmap R13 PARTIAL. REC-002 draft only; devices/code not modified.

2026-11-28: R14 конструктивная классификация Ca/Ca/EFB/AGM/GEL, 13 evidence refs, C45–C51/H30–H33, независимая матрица конструкция×назначение×газовый режим; JACI full PDF archived 2.3MB; R14 PARTIAL, R15 next; no device/firmware edits.

2026-11-28: R15 температура: Q(T) vs thermal ageing, калориметрия и поляризационное тепло, float Arrhenius heuristic bounded, межмодельные −3/−4mV(cell°C). Три исходных PDF архивированы, SHA256 записаны. C52–C58, H34–H37, R15 PARTIAL, R16 next, без RD/БВ деплоя.

2026-11-28: R16 electrolyte/grid-alloy science. Original NBS 1939 solubility and NBS 1934 conductivity PDFs archived+SHA256; NBS1939 Table5 visually validated; offline dataset/test 27 points PASS. Павлов 2008 C20-cycle tradeoff, Prengaman 2001 Ca/Sn/Ag metallurgical compromise, TG solubility-unit correction. C59–C66 H38–H42, ROADMAP R16 PARTIAL. No RD6018/БВ-600 changes.

2026-11-28: R17 carbon/NAM/PAM research. Two original open PDFs saved + SHA256; numerical carbon foam and NCC HRPSoC microcycles and Bozkaya short-term CA source-based check PASS; 2025–26 PAM carbon research added with strict abstract provenance. 9 conclusions C67–C75, 6 hypotheses H43–H48, roadmap R17 PARTIAL, R18 next, no RD/БВ modifications.

2026-11-28: по ревизии сохранения контекста добавлены OPERATOR_METHODS.md и HANDOFF_NEW_CHAT.md, RUNBOOK/AGENTS/README обновлены; исправлен stale R02 в AGENTS; локальная документация подтверждена, удалённая Git-синхронизация отсутствует/не подтверждена. Следующий R18, оборудование не трогали.

2026-11-28: Created dedicated GitHub branch `research/pb-acid-nir` in `timspb/rd6018_bot` from `main` SHA 70074de154b4c6f44614f2b4cfddf6ac77c55fbb. Verified branch exists and compare is identical (0 commits ahead/behind). No research content committed; local Pb-Research remains authoritative pending reviewed safe transfer. No main/production changes.

2026-11-28: NIR branch initial source import committed 4b0a9e5ab581c42e53ecac048ec9dbde5d20186b (50 safe new files, research/pb-acid-nir only); GitHub compare main verified ahead1/behind0; no sensitive data/PDFs/production modifications. Local handoff/runbook corrected: manual GitHub snapshot exists, auto-sync absent.

2026-11-28: R18 научная ревизия инверсии свинцовых элементов, предприняты и проверены 11 sources. Four primary/official original PDFs archived locally with SHA256; Nguyen thesis full web Ch3 only (local HTTPError), web screenshot cache miss. Independent positive counterexamples Perujo 2004 and Karami 2009 retained with limits; detected Karami baseline '<25%' conflict. OFFLINE math tools/r18_reversal_evidence_offline.py PASS. C76–C83 / H49–H53; roadmap R18 PARTIAL; R19 next. No physical, firmware or RD/BV actions.

2026-11-28: GitHub NIR R18 published 4236209b1438563feb96d23974b79594b0d94a2f; main ahead2/behind0, all 52 changed paths confined to research/pb-acid-nir. Validated R18 offline and public export, no secrets/production changes. Metadata handoff corrected to post-publication state.

2026-11-28: R19 PARTIAL — 22_R19_RECOVERY_DURABILITY.md. Found/verified two 40-cycle follow-ups (Karami 2009 inverse charge; Lee et al 2023 high-voltage restored 2V cells), one non-monotonic 10-week pulse-desulfation series (Ohajianya 2021), Shi/Ferone/Rahn one-cell 313h desulfation with residual aging, PNNL 18–28 month/289–728 EFC durability benchmark, and corrected IEC 60095-1 preview 2026-02. Local Telegram 1800 sample no controlled longitudinal case. tools/r19_durability_analysis.py PASS; sources/R19/SHA256SUMS.txt generated. Corrected R18 S06 to include 40-cycle claim and undefined endurance metric. No physical/production changes. NEXT R20 synthesis.

2026-11-28: R19 published to GitHub NIR branch as b410ff161e7e1f2cfa8a756616a37ef0dd7a7c11. Added durability report, R18 Karami 40-cycle erratum, sources/conclusions/hypotheses/protocol, Telegram triage, offline analysis and R20 handoff. Pre-publication compare main ahead3/behind0; only research/pb-acid-nir paths touched. Local source PDFs remain excluded from public export. R19 PARTIAL; R20 next.

2026-11-28: R20 PARTIAL — 23_R20_SYNTHESIS.md consolidates C01–C91 and H01–H59, evidence levels E1–E4, transferability T1–T4, no-go boundaries, metrology and diagnostic requirements. R20 validator confirms 91 unique conclusions and 59 unique hypotheses. Roadmap R20 PARTIAL; no charger algorithm, firmware or hardware changes. Next work stays inside R20: prioritize and close source/data gaps; physical validation requires separate owner decision.

2026-11-28: R20-A01 new source-quality audit A01–A04, identified Cleland count 46/47 inconsistency, small-n Mankov 300-cycle prevention vs restoration, Catherino 80% sulfation myth as unmeasured claim, excluded new Nature Li-ion pulse article; C92–C96 H60–H61. R20 scientific priority matrix, offline arithmetic PASS, no hardware. Pending NIR branch sync.

2026-11-28: R20-A01 published commit 3774ba35dd071156eb3f0a800262f81e80b7a229; GitHub ahead6/behind0, all paths research/pb-acid-nir. Local handoff/checkpoint metadata refreshed to published state (followup metadata sync separate).

- 2026-11-28 R20-A02: Added 25_R20_LONGITUDINAL_METROLOGY.md (ZVEI 2020, PNNL Shamim 2022, Mizumoto reassessment); first original PDF archived in sources/R20 and SHA256 registered; C97–C101/H62–H64; tools/r20_capacity_evidence_math.py analytical sensitivity; no physical experiments or production modifications. Local source of truth; GitHub sync requires explicit audit/public export.

2026-11-28 R20-A03: controlled comparative evidence Cooper/Lam/Fraunhofer; new 26_R20_CONTROLLED_COMPARISONS.md; C102–C106/H65–H67 and numerical Cooper audit; no hardware changes.

2026-11-28 R20-A04: 27_R20_REVERSIBLE_LOSS_LIMITS.md, C107–C112/H68–H70, r20_reversible_loss_audit.py, 10.5-year selected-cell evidence and 81-specimen storage study.

2026-11-28 R20-A05: 28_R20_PCL_IDENTIFIABILITY.md; C113–C117/H71–H72; r20_pcl_identifiability.py; distinguish EIS correlation and chemical classification; A04 publication verified.

2026-11-28 R20-A06–A08: reports 29–31, raw EIS, zHit and residual capacity, multifeature baselines; C118–C129/H73–H76 appended. No hardware changes.

2026-11-28 R20-A09: 32_R20_REST_HISTORY.md, r20_rest_history_audit.py, C130–C132/H77. Prelabel rest/history features, common-case joint models. A06–A08 published c253fc44e933d7baa9fe0defb518860c2ca28b52.

2026-11-28 R20-A10: report 33, coverage audit, independent dataset admission, C133–C135/H78. A09 published 84e8d84e573ad3eb0be63dc09baf7e09d6ba2711.

2026-11-28 S1/A11: RESEARCH_ACCEPTANCE.md (88 gates, 39 baseline, 40 current), long sprint plan; report 34, OPzS alignment, DCA/stratification evidence; C136–C139/H79. A10 published d1253f88d3fb0020a0daee502484b3f3e9da62bb.

2026-11-29 S1 block2: reports35–36, C140–146/H80–81, 43/88; four PDFs locally archived, two arithmetic tools executed; no production changes.

2026-11-29 S1 block3: report37, C147–C149/H82, 44/88; two primary PDFs archived and arithmetic checked. Previous S1 block2 published eb3b8791. No production edits.

2026-11-29 S1 block4: report38, C150–153/H83, 48/88; two verified originals, synthetic audit, four bounded K accepted. S1 deliverable complete, S2 next; block3 published 4ed23d12. No production changes.

2026-11-29 S2 block1 report39, C154–157/H84, 49/88, R03-K documentary accepted. Minami PDF archived, James arithmetic checked. S1 published 9fadd9f6. No hardware.

2026-11-29 S2 block2 report40, C158–161/H85, 50/88, R19-K bounded documentary accepted. Sandia original archived; INL archive blocked. Block1 published 58f5226a. No hardware.

2026-11-29 S2 block3 report41, C162–164/H86, 52/88, R17/R18-K documentary accepted; Hu original archived. Block2 published 27d0735f. No equipment.

2026-11-29 S2 exit/S3 admission report42, C165–166/H87, 52/88 unchanged; signed metrology synthetic PASS; OPzS rest screen negative; BBOXX download denied. Block3 published c2d1e3b6.

2026-11-29 S3 block1 report43, C167–171/H88, 54/88; R04-D/R13-K accepted bounded, Conradt erratum; three original manufacturer PDFs archived. Prior published 89e2e15e. No hardware.

2026-11-29 S3 block2 report44, C172–175/H89, 55/88, R11-K documentary accepted; five Zenodo files verified and metrics reproduced. Prior published 35c6553f. No equipment.

2026-11-29 S3 block3 report45, C176–179/H90, 56/88. Independent decoder and author mask PASS; R07-K documentary accepted. Prior published b5446572. No equipment.

2026-11-29 S3 exit/S4 block1 report46, C180–183/H91, 57/88, R15-Q accepted, S3 residual gates retained. Cao p70 visual verified; numeric audit executed. Prior published d14f8b7b. No equipment.

2026-11-29 S4 block2 report47, C184–187/H92, 59/88, R15/R16-K bounded accepted. Jaworski original archived, arithmetic audited. Prior published 2c78714e. No equipment.

2026-11-29 S4 exit report48, C188–192/H93, 61/88, R01/R02-K bounded accepted; four originals archived. S5 intake. Prior published a6735a38. No equipment.

2026-11-29 S5 block1: reports49–50, 62/88, C192/H93 unchanged, R20-K documentary accepted. No hardware.

2026-11-29 report51 D09 intake, D10 read-only, connector v0.2.0 tested four sources; 313 unique messages, 44 discharge observations; 62/88 unchanged.

S5 report52: 255 unique extension search hits (overlap report51), Akom Standard cycles1–5 and initial 60Ah rating, Akom EFB thread14601 and earlier Tyumen AGM cycles33–45/70. Long rest/recharge/vehicle-use contrasts confounded; cycle18 EFB different current excluded. Three JPEGs downloaded local only, visual trace/calibration not validated. E4, C192/H93, 62/88 unchanged. Next author spreadsheet if accessible, trace validation then protocol consolidation.

S5 report53: Cyberpapa 500 same-author posts anchored to 105607, two Berezhok groups 288/290 unique targeted hits, 2 exact crossposts, 3 images inspected. AGM photo104582 Q67.8→90.6Ah while R10.24→10.53mΩ; 105243 excluded LiFePO4 after image check. Pavlov/Ignatova 1987 DOI 10.1007/BF01007806 supports negative plate shrinkage after 16h open circuit (not universal 17h kinetics). Beregok EFB SG table, current/T mismatch, auto-state/capacity inference and negative cases retained. E4 forum, no new gate; C192/H93, 62/88. Next remaining author UPS cohort, original article figures, older author posts and protocol consolidation.

S5 report54: 1000 earlier same-author posts (nonoverlap), Beregok 397/393 unique search hits, 11 images visually checked including exact duplicate. Five Delta FT12-105M C10 nominal105Ah paired UPS Q records (not six); all improve, 3/4 R increases. Correction report53 nominal and logger labels not durations. Same specimen 103111 partial-to12V fraction74/42.6/23.56%, paired full Q increases while partial Q falls. Additional negative and positive Beregok cases, Pavlov positive/negative plate structure and Peukert cross-check. E4 observations; C192/H93, 62/88. Next missing sixth, earlier author/trace acquisition then protocols.

S5 report55: 2500 nonoverlap author posts total, 80/198 targeted CDF/interface source-ID pairs, four images inspected. Dimitrov/Pavlov 2001 Table1 alloy-dependent fast-charge outcomes including PbSb negative result; CaSn sequential recovery confounded by earlier cell replacement; table1/3 discrepancies recorded. Positive vs negative charge-current asymmetry; Rys 2021 and 2002/2006 CDF work: no universal capacity/SOC inference. Tyumen cycles38/39 net vs gross Ah corrections. Draft experimental discriminators, no deployment. E4 forum; C192/H93, 62/88. Next consolidate protocols and counter semantics.

S5 report56: reference-capacity and metrology P1/P2 design, GOST R53165-2020 §§8/9.1 current/T/rest/cutoff and instrument tolerances; Delta FT12-105M original data sheet page2 visually checked and version conflicts noted. Offline s5_reference_protocol.py validates trace completeness, exact Ah/Wh, cutoff, uncertainty covariance and interval decisions on synthetic data only. CDF classified as discharge feature for future BV-600, not MAIN/MIX termination. R11-P remains OPEN pending review, 62/88; C192/H93 unchanged. Next P3 relaxation/CDF diagnostic protocol then P4/P5 comparison and retention. No physical tests or RD changes.

Library optimization: KNOWLEDGE_START.md is the compact current entry; KNOWLEDGE_SUPPLEMENT.md contains S001–S018 scoped records from reports51–56 (not additional C claims). tools/knowledge_index.py builds a derived SQLite FTS5 index from Markdown, read-only search/get/stats, source lines/limits, stale-index detection. Local regression 16 queries passed. Theoretical 61/66, total62/88; five theoretical gaps remain; P3 paused during consolidation. Raw Telegram and private sources excluded. No device changes.

Report57: independent VRLA field cohort Siekierski2026; Mohsin2022 Table III error recalculation from indexed copy, macro MAE0.8524Ah/MAPE16.32%, reported abs signed bias per rated22Ah; no blind C20 or external calibration. Pilatowicz relaxation and alternative mechanical shorts reviewed; Zeng/Mamadou full evidence still unavailable. Five theoretical gates OPEN (61/66, total62/88). S019–S022 indexed. Next independent raw relaxation/capacity candidate and targeted primary sources. No device work.

Report58: M5BAT full article and data dictionary inspected (4 PDF pages visually); one 300/299-cell OCSM string, active vs reserve DCIR/throughput contrast, archive version and sensor/label limitations. Direct PDF acquisition returned non-PDF, raw parquet not acquired. BulyK47/Ali wrong chemistry; Hassan/Nayyer repeated C172 excluded as duplicate. S023–S025 indexed. Five theory gates remain OPEN,61/66, total62/88. Next Zeng/Mamadou full primary sources or independently labeled laboratory dataset; no repeated known-data downloads. No device work.

Report59: Tomantschger1984 primary full PDF text, bulk/pore circulation distinction and temperature-dependent reversal of energy effect; figures not visually confirmed. Zeng/Mamadou previews rechecked, full evidence unavailable. Current documentary search pass bounded-complete; five empirical gates remain OPEN,61/66 theory,total62/88. S026–S027 indexed. Next P3/P4/P5 protocol consolidation; reopen targeted evidence gaps on genuinely new sources only. No device or physical tests.

Report60: P3 transient feature protocol, CDF and finite-window relaxation with current/T/coverage and uncertainty guards, 16 synthetic checks PASS. Independent battery-level Q reference, mechanism labels, holdout, abstention and external EIS metrology distinguished. No actual diagnostic validation, C192/H93, S028; theory61/66, total62/88. Next P4 matched charging strategies then P5 retention. No hardware changes.

D11 (29.11.2026, решение владельца) — прикладное назначение: обоснованно и грамотно заряжать имеющиеся свинцово-кислотные АКБ, восстанавливать работоспособность плохих АКБ и накапливать опыт их реального обслуживания. Научная библиотека, поиск, D07–D10 и проверка доказательств служат этой цели, а не самостоятельной лабораторной НИР. Не организовывать специальные экспериментальные группы, искусственные циклы, лабораторные опыты и статистические исследования ради закрытия чек-листа. Наблюдения и полезные измерения при реальном обслуживании фиксировать по возможности, без лишних воздействий на АКБ. Не подменять практическую необходимость восстановлением любой ценой. Открытые научные вопросы сохранять как неизвестные; при необходимости решения конкретного случая искать новые источники адресно. Изменения RD6018 и управление физическим оборудованием остаются отдельными задачами по разрешению владельца.

29.11.2026 — D11: PRACTICAL_CHARGE_DECISIONS.md, прикладные решения без специальных экспериментов, документальные ограничения Кулон-820.


29.11.2026 — D11 maintenance: compact current navigation, old long operational docs retained locally in archive/20261129_d11_cleanup and GitHub history 6d13bcdf. Retired one-off document mutation tools archived, not analysis scripts. Removed only hash-identical redundant S5 Zenodo reacquisition (original S3 retained), generated caches and zero-byte wheel. Export membership now checked, old fixed GitHub tree lookup removed. No changes to evidence grades, raw Telegram/other sources, environments or equipment.

29.11.2026 — D11: создана локальная CASE-002, результат UNKNOWN; практический справочник дифференциальной диагностики, перепроверен извлеченный текст Conradt 2023/2024, screenshot cache miss. Не повышены статусы C/H/S. Исправлена устаревшая задача P3 в навигации. Без управления оборудованием.

29.11.2026 — D11: PRACTICAL_CHARGE_ENDPOINTS.md, различение окончания профиля, недоказанной цели, невалидных данных и остановки по пределу. Sandia Fig1/2 и Yuasa NP p21 визуально перепроверены, Rolls HTML проверен; Shi повторный доступ timeout; TG контрпример только исторический. Не изменены силовые режимы, статусы C/H/S и оборудование.

29.11.2026 — D11: PRACTICAL_RECOVERY_METHODS.md, практический выбор восстановления. Повторно получен текст Shi, сопоставлена статья: 25% доля утраты, 30% прирост батареи, 41% прирост элемента; R10 уточнен. Screenshot timeout, локальный оригинал не получен; Mankov только аннотация; Telegram исторические наблюдения. Никаких новых режимов, статусы C/H/S неизменны.

29.11.2026 — D11: получен PDF Shi 2013 от владельца, проверены таблица4.1/рис.4.4–4.7, уточнены пределы переноса, источник и hash. HOME-PC оригинал архивирован, SHA256 совпадает с вложением. C/H/S без изменения, без оборудования.

29.11.2026 — D11: целевой обзор форума Электротранспорт, первичные сообщения Branimir 2018–2020, малые AGM 7Ah и S80; контрпримеры, метрол. ограничения и карта тем. PRACTICAL_ELECTROTRANSPORT.md. C/H/S и оборудование не изменены.

29.11.2026 — D11: functional assessment guide PRACTICAL_OUTCOME_ASSESSMENT.md; verified VARTA HTML about separate Start-Stop functions and handheld tester limitations, cross-linked previously recorded ET-B02 and reference capacity protocol. No new battery data, no physical tests or code changes. Previous GitHub/local manifests both 144 entries, hashes match.

29.11.2026 — D11: Вудбридж, подтверждена библиография 1935, историческая выдержка, патент, границы математической эвристики и форумной трактовки CV. Полный оригинал не получен, W04 только поисковый фрагмент. PRACTICAL_WOODBRIDGE.md. Без новых уставок.

29.11.2026 — D11: изучены главы5–6 Shi по архивному оригиналу, визуально таблицы6.1/6.2/6.5; разнесены эксперимент, модель и инженерные выводы, отмечено расхождение текста и табл.6.5. PRACTICAL_CHARGE_OBSERVABILITY.md. Без новых C/H/S, оборудования и уставок.

29.11.2026 — D11: TG09 паспортная сверка АКОМ60 (масса верхняя граница), новый первичный отраслевой доклад Быстрова по опытной EFB, ограничение сравнения циклов; отчет52, источники и практический справочник обновлены. Screenshot404, таблица автора недоступна; нет новых физических данных и новых уставок.

29.11.2026 — D11: паспортная идентификация Q-85 по BAJ/Nissan и сравнение Tuflong/Furukawa. Точный OEM паспорт не найден, CASE-002 локально уточнен, новых физических данных нет; TS231A screenshot redirect. Без новых уставок.

29.11.2026 — D11: прочитаны Shi гл.5–6, визуальная проверка таблиц6.2/6.5, аудит SOC2/SOC1, зависимости преимущества от конечного условия. PRACTICAL_SHI_MODEL.md. Без новых уставок и повышения C/H/S.

29.11.2026 — D11: IEC 62877-1:2023 preview pp6–9 визуально проверен; количественный баланс кислоты и температурная поправка с границами применимости добавлены в PRACTICAL_DIAGNOSTIC_DECISIONS.md, CASE-002 и источники. Нет новых измерений, уставок или изменения статуса восстановления.

29.11.2026 — D11: устранено противоречие в OPERATOR_METHODS.md (исторические PARTIAL и отсутствие GitHub sync); актуализирован checkpoint, при отсутствии новых данных или полезного вопроса NO_NEW_WORK. До изменения манифесты HOME-PC/GitHub совпали по всем 148 записям. Научные статусы и оборудование неизменны.

29.11.2026 — D11: по поручению владельца продолжен Электротранспорт, ET-Y01/Y02/V01/D01. Открыты три первичные HTML-страницы, проверены контекст и численные ряды, отделены Qcell/Qpack и CCA/max discharge. CSB паспорта — извлеченный текст, screenshot недоступен, графики и таблица автора не проверены. Справочники, источники и checkpoint обновлены, C/H/S и оборудование без изменений.

29.11.2026 — D11: Электротранспорт, продолжение ET-Y01, уточнение ET-N01, новые ET-K01/V02; сопоставлены старый визуально проверенный и новый текстовый паспорта Delta GX12-100; различены Qin/Qout, конечная отдача и пригодность, условия float по ревизии. Журналы/графики недоступны. Никаких изменений режимов, C/H/S, оборудования.

29.11.2026 — D11: ET-K02/P01/A01/C03/F01, сравнимость отдачи, хвост, SG и хранение; пять первичных HTML и текущая рекомендация АКОМ. Вложения, калибровка, точные паспорта экземпляров и независимая репликация отсутствуют. Обновлены практические справочники, источники, checkpoint. C/H/S, уставки и оборудование неизменны.

29.11.2026 — D11: new GS Yuasa 2004 primary technical report machine text, real 1-week/2-month start-stop field tests and residual NAM PbSO4 after recovery, residual vs post-charge capacity separated. PDF screenshots cache miss and local download timeout; SAE2019 abstract and two forum snippets only, no new forum cases admitted. CASE-002 seven-hour observation recorded locally; no cause confirmed, no equipment or settings changed. C/H/S unchanged.

29.11.2026 — D11: ET-S01/M01 и ET-K02 continuation; месячное хранение EFB, локальная SG и пуск с разбалансом; безопасность корпуса и границы измерений. Отделены прогноз и подтвержденный исход. Соседние страницы недоступны, нет сравнимой Qout. CASE-002 T уточнены локально, никаких физических воздействий, C/H/S и уставки без изменения.

29.11.2026 — D11: short-load diagnostics, new Murari2025 full HTML 7 vehicles/DCCAC and two forum observations ET-X01/K03. Distinguish screening, localization, capacity and failure mechanism; no universal thresholds. Graphs/raw traces unavailable in this pass, no hardware changes, no C/H/S elevation.

29.11.2026 — D11: three new partial-discharge capacity estimation sources; Li same-specimen temporal split and B2 correlation discrepancy, Sadabadi reference extrapolation and two-specimen validation, Nispel actual reference and 25% window. Raw traces absent, PDF visual check redirected; no algorithm or new settings adopted. C/H/S unchanged.

29.11.2026 — D11: acquired partial MIT Kumar2019 raw archive (three controls, CRC verified), author docs and code; wrote and ran offline pilot with physical-battery holdout and baseline, identified clock disagreement and file-count mismatch, counter-window sensitivity 417 vs87 selected strict cycles. No full archive checksum, Appendix B not read, no automotive transfer or hardware changes. C/H/S unchanged.

29.11.2026 — D11: Kumar2019 per-row timestamp and preceding charge audit, matched clock/counter-coordinate feature comparison on existing three specimens. 417 accepted cycles, no long rest, gaps and repeated timestamps, no negative dt; early V result robust to coordinate choice within this limited cohort. Thesis PDF HTTP429/cache miss; no Appendix B or added specimen. No new hardware, settings, C/H/S elevation.

29.11.2026 — D11 owner agreement: short-load screening only, standardized reference discharge for C20, early safety stop recorded separately, universal KTC replacement direction closed. New priority MAIN/relaxation/MIX. NUREG/CR-7148 original machine text analyzed: stationary Pb-Ca CV endpoints and measured return-to-service capacities, stratification counterexample; screenshot unavailable. No numeric thresholds or production changes.

29.11.2026 — D11: Metlakatla excess charge vs measured Q, Rowlette gas-equivalent current and aging/equalization comparisons, Sauer2007 upgraded abstract to article text with field >200 flooded examples and history dependence. Whole-cycle efficiency distinct from incremental gain and full charge; no universal cutoff or new profiles. PDF visual cache miss, raw data unavailable. No hardware/code changes.

29.11.2026 — D11: diagnostic pause interpretation, Smith2016 additional visual verification and new Smith2018 archived manuscript, DCA vs aging/capacity and current-limit bias; simple polarization counterexample, no quantitative pause rule. No extra physical tests, no settings changes; C/H/S unchanged.

29.11.2026 — owner provided original Piłatowicz2017 thesis, hash-verified local archive. Targeted review: PAM long relaxation, sequential overcharge comparison, history/T/quiescent-current effects, actual teardown and emulated internal failure/plate-disconnection results. Visual checks Figs59/64/65/116, TableXI. No direct independent MAIN/MIX endpoint validation or CASE-002 diagnosis. No hardware changes.

29.11.2026 — D11: detailed Piłatowicz2017 §§5.4–5.6 model and validation review, visual Figs89–90/102 and TableVIII. First-hour exclusion, SOC range and untested history accumulation limit transfer to MAIN/MIX. No new independent source or physical changes; C/H/S unchanged.

29.11.2026 — D11: Piłatowicz2017 internal-failure chapter and SRT protocol audit; SCL vs leakage cannot be uniquely distinguished by load/R trend; matched test conditions and original Ah logs, no imported IFD thresholds. Visual Figs129/136–137; raw data/independent fleet validation absent, appendix text only. No hardware changes.

29.11.2026 — D11: ET-KN01 EFB75 longitudinal SG plateau 2021–2024, corrected pack vs cell Qout; continuation indexed only. Wirth2018 20 types conference slide text, measured gas and mass loss vs static/dynamic, oxygen cycle qualification for flooded Ca/Ca. No direct Q recovery or actual water-loss model admitted; no hardware changes.

29.11.2026 — D11: Conradt2023 expanded operational/intensive Q comparison; no new independent cohort. Search audit fixes Pavlov Cyrillic/Latin aliases, decimal C-rate normalization with explicit base token and decimal numeric tokens; existing index tests plus regressions. Source text remains canonical; raw PDF fulltext index not implemented. 1.9C claim remains unconfirmed; no equipment/profile changes.

29.11.2026 — D11: Ikeda2005 original archived, qualitative SG plateau vs changing Q in old automotive batteries, extrapolated hydrometer range and additive/load confounds. Hund/Gates2003 archived, longitudinal field Q/SG with load/T/water-level confounds. Both visual checks unavailable. No validated modern EFB/CaCa MIX incremental Q, no new settings or physical tests.

29.11.2026 — D11: electrical accessibility/RIMU audit, Dimitrov/Pavlov structural evidence expanded, Meissner and DC resistance literature abstract-only, Wulfert-Holzmann2021 new full machine text direct NAM measurement vs Q plateau. No verified local PDF or figure digitization, no validated aged EFB treatment, no hardware/settings changes.

29.11.2026 — D11: Perrin2001 AOS review and own structural observations distinguished; Mattera2003 residual sulfate chemical titration and C10 data; Meissner/Rabenstein1992 rest/history abstract, Hullmeine1989 and Meissner1993 abstracts. No numerical rest/charge prescription or new hardware changes. Visual checks unavailable, local archives not verified at this stage.

29.11.2026 — D12: владелец согласовал переход к конечной прикладной методике; синтез v0.1, 8 этапов, уточнение физической цели заряда vs максимум SG. Научные статусы и оборудование не изменены.

29.11.2026 — D12: адресный вопрос владельца о Бережок V1, два разрешенных Telegram-источника, 279 поисковых записей, выборочная проверка листов и графика; SG растет/выравнивается, уникальная эффективность импульсов не установлена, отрицательные наблюдения сохранены. НОЗ не фактическое U. Никаких изменений оборудования.

29.11.2026 — D12: Pаяка original forum posts and operator strategies 205876/69815/148843/290544 reviewed, stepped amplitude and adaptive duration distinguished from manual end threshold; strategy graphic visually checked. No validated superiority or exact firmware, no new settings. FAQ outside D10 scope not read.

29.11.2026 — D12: visually reviewed V1 original passport v2.01, archived hash; clarified actual impulse/duty/discharge control, invalid auto Ah/SOC/stock end indicator, capacity indication not control input, safety contradiction vs 3-1-3 and ambiguous mains recovery. Author indexed feedback details not independently verified. Local PDF renderer installed project-only; no hardware changes. Return to D12 synthesis.

29.11.2026 — D12: ретроспективный аудит развилок v0.2 по CASE-001/002, ET-KN01, Yuasa NP, Ikeda/Hund, Conradt и TG104246/104280/104321; матрица flooded Ca/Ca/EFB, гибрид/Pb-Sb, AGM, GEL, UNKNOWN. Раздельные причина прекращения, физическая цель, пригодность; безопасность и достоверность на каждом этапе. Не новая независимая валидация, без порогов и вмешательства в RD6018. Бережок — закрытая тематическая ветвь, не цель реализации.

29.11.2026 — D12.1: DESULF v0.1 в PRACTICAL_RECOVERY_METHODS, маршрут v0.3 в PRACTICAL_WORKFLOW; повторная сверка Lee2023, Alipour/Nasseri2025, Shi, AKOM; Baradari2025 кандидат (индекс, 403). Отдельные допуск, выход, повторный MAIN/MIX и оценка. Новых подтвержденных численных порогов нет; оборудование/код не изменены.

29.11.2026 — D12.1: read-only RD6018 main ab084f54 telemetry source and prior BW600-FX/DK protocol documents audited; independent Kelvin/ETS, load response and C20 admission, timing/quantization and nonidentifiability in PRACTICAL_CHARGE_OBSERVABILITY; D08 candidate updated. No live checks, no actual delivered BW600, no new limits or device changes.

29.11.2026 — D12.2: уточнение владельца, максимум доступной телеметрии и допустимость малых модернизаций; сложная лабораторная аппаратура не требуется. Научные источники лабораторного уровня сохраняются; канон, решения и наблюдаемость обновлены. Без закупок и изменений оборудования.

29.11.2026 — D12.2: практический протокол DESULF v0.1, WORKFLOW v0.4; естественные окна заряда, проверка сопоставимости/неопределенности, критерии решения/остановки, BW600 и приоритеты малых модернизаций, ретроспективная проверка. Без новых уставок, аппаратных работ и расширительного поиска.

29.11.2026 — D12.3: адресный паспортный аудит АКОМ, Banner Technical pp42–43 (text, screenshots cache miss), VARTA EFB PL/EN и Leoch DIN; различия границ, FINISH как часть MAIN, DESULF/MIX как отдельные цели; WORKFLOW v0.5 и паспортный контракт D08. Точные модели Leoch/PITWORK и допустимые восстановительные профили не подтверждены. Никаких новых уставок, физических/программных изменений.

29.11.2026 — D12.4: владелец уточнил раздельные SERVICE/RECOVERY; штатный профиль — базовый компаратор, не исчерпывающий перечень восстановления. Канон, решения, справочники и WORKFLOW v0.6 обновлены; обоснованные нештатные методы исследуются отдельно от обязательных границ безопасности. Нет новых уставок и физического/программного воздействия.

29.11.2026 — D12.5: RECOVERY R1–R7 evidence/decision matrix, WORKFLOW v0.7; targeted recheck Conradt/Mizumoto/Shi/Alipour and previous controlled negative cases; direct publisher 429/403 limits retained. RD6018 read-only preliminary audit of existing ChargeIntent and HV stage grouping, no runtime defect established. No new numerical profiles or physical/code changes.

29.11.2026 — D12.6: уточнение владельца о произвольных программах и отсутствии интеграции BW600; read-only сверка recipe schema/engine, native/step границы, WORKFLOW v0.8. Не проектировать новый движок.

29.11.2026 — D12.7/D08: по поручению владельца read-only аудит actual RD6018 owners ab084f54, F1–F5, REQ-01..09 и A1–A7 в INTEGRATION_RD6018.md. ТЗ готово к передаче; не отправлено в другой чат автоматически; новых уставок, исполнения и code changes нет.

29.11.2026 — исправление кодировки D12.6/D12.7: по сообщению владельца подтверждена порча Git blob f56e42dc до экспорта. Восстановлены исходные тексты из истории диалога. Добавлен контроль признаков потери Unicode до экспорта и после него; SHA-256 не доказывает смысловую целостность. D08 повторно сопоставить с реализацией профильного чата; приёмка по повреждённой редакции не подтверждает полноту REQ-01–09. Новых требований и изменений production нет.

29.11.2026 — D12.8: Kim/Hong2000 и Hamano2016 первичные PDF, пересчет Qin до CC cutoff, визуальная проверка Hamano Eq10–13/Table2/Figs1–2, математическая оговорка о верхней границе распределения. Кандидат выбора CC/CV и снижения рабочей точки; без численных уставок, новых физ. опытов/кода. Архивирование источников не подтверждено, KAIST screenshot недоступен.

29.11.2026 — D12.9: авторская рукопись Parker/McMahon2025 (R05, исправлена атрибуция) и Srinivasan/Wang/Wang2003, полный машинный текст; Rcharge60, нелинейность, зависимость релаксации от истории и ограниченность модели. Аналитический RC-контрпример роста I после OFF без прироста Q; использование естественных пауз и метрологическая чувствительность. PDF screenshots cache miss, локальные оригиналы не архивированы; без новых уставок, физ. тестов и изменений кода.

29.11.2026 — D12.10: конечная стратегия DESULF v0.1, P01–P12, WORKFLOW v0.9, приоритеты решения, раздельные рабочие точки/ограничения/бюджеты, признаки CC/CV и функциональный результат. Научная детализация D08, не новая реализация. Без новых уставок, аппаратных действий и изменений RD6018.

29.11.2026 — D12.11: количественная матрица Sauer2007, Conradt2023, Shi2013 и исторического RD6018. Нормализация I10/I20, входная доза, разделение паспортных/исследовательских параметров, аудит диффузионного перенапряжения и различимости шага. Полный текст Sauer в зеркале, Conradt direct429/indexed excerpt. Без новых уставок, аппаратных действий и изменений RD6018.

29.11.2026 — D12.12: MIX и конечный каталог 11 программ, WORKFLOW v1.0. Повторная проверка АКОМ/Trojan HTML и Rolls indexed excerpt (direct cache miss), расхождения таблиц Trojan, стехиометрический предел электролиза отдельно от реальных потерь, разделение SERVICE/RECOVERY. Документальная прикладная методика сформирована; эмпирические gates и конкретные recovery settings не закрыты. Нет новых уставок, физического воздействия или изменений RD6018.

29.11.2026 — D13.1: каталог программ разряда, нормированные и фактические условия, аналитические окна, E01–E09, прогноз отсечки как кандидат, частичная/полная емкость, OFF/recharge, межблочная блокировка; USBR FIST3-6 Fig12 визуально проверен, ГОСТ/IEC индексированный текст. Новые физические пороги не утверждены. Без изменений кода и оборудования.

D13.2: 417 archival SLA discharge curves, three batteries, causal slope/acceleration pilot, 8 synthetic checks, 60s376/417 and120s344/417 morphology hits at illustrative .03V/min; no fault labels, some late hits, not a safety classifier. KNEE_CANDIDATE descriptive, no automatic stop solely on slope. See PRACTICAL_DISCHARGE_PROGRAMS.md and tools/d13_discharge_replay.py.

D13.3–D13.5: archival headroom replay, fast/slow windows and persistence, 417 previously selected SLA curves/3 batteries; 5s/L10 394 timely candidates, not safety validation. Offline discharge policy and independent OFF/result finalization, 18 focused assertions + 8/32/256 combinations. Profile catalog and BW600 acceptance gates A1–A7, documentary v0.2; no hardware admission, no production changes.

29.11.2026 — D13.6–D18 complete documentary service contract v1.0. Rechecked Doerffel/Sharkh2006 and Conradt2024 abstracts, NASA Rowlette record; used R11/R13/R18/R19 and D12/D13 reviewed archives, not new independent replication. Offline 768 cycle + 9216 service +160 adaptive combinations and focused arithmetic/unknown checks PASS. Remaining work requires concrete cases/measurement/BW600 qualification; no new numerical prescriptions, production or hardware actions.

29.11.2026 D13.8: exact BW600 manual screenshots, Kirich review and later comments, upstream DK README inspected; local cutoff/time/OCP/OPP/OTP, USB/WiFi resolution and capability matrix, stop-reason inference, thermal revision caveat and usable C20 design ranges recorded in PRACTICAL_DISCHARGE_PROGRAMS.md. Actual FX metrology, latency and interlock remain unverified.

29.11.2026 D19: existing main 7e258db9 owners read-only; upstream protocol.py/tuya.py blobs verified, WiFi synthetic direction and DP cache caveat. Pure USB/WiFi codec (read-only), fake load envelope/interlock, synthetic protocol fixtures and 576 admission combinations PASS; D13/D18 regression PASS. BW600_INTEGRATION_CONTRACT.md. No main/node104/ESP/hardware work; no production or physical acceptance.

29.11.2026 D20: upstream USB transport and Tuya write path audit, direct LAN candidate + USB qualification, pure allowed write codec and independent synthetic wire roundtrip tests. Six mode/transport roundtrips, 128 setup readback combinations PASS, D19 regression PASS. Corrected polling-rate distinction and float32 fixture. Main D08 active WIP untouched; no physical I/O or production integration.

29.11.2026 D21 owner correction: include purchased XH-CDC-MK; prior no-board assumption superseded; independent charge-path control/readback and revision unresolved. Updated target architecture and qualification; no physical actuation.

29.11.2026 D22: owner R4-like available board clarification exported; review sources and upstream documented command map rechecked; no standalone switch command established, no new firmware disassembly. Separate CDC path contract and loss model, 6912 synthetic combinations PASS plus D19/D20 regression. Physical acceptance and exact independent control open; no hardware or main changes.

29.11.2026 D23: downloaded exact original BW600 V2.0.5, CRC-verified 688088-byte app, official q32s disassembly, 79-entry USB dispatcher (41 default exits). CDC modes and run-state RAM vs live bytes52/53/54 mapped; no independent switch handler among unused commands, GPIO and status semantics pending. Reproducible audit script PASS, binaries/disasm local only. No physical actions.

29.11.2026 D24: official AC632N SDK register map, identified PA3/PB0 OUT accesses in exact firmware stop/CDC paths, RAM0x41C9 correlated software flag. Eight static anchors PASS. Actual roles/pinout/mux and live status53/54 semantics unresolved; no independent command or physical actions.

29.11.2026 D25: static mode handler branches and common PA3/PB0 writes verified (10 anchors, 7 dispatch bindings PASS). Mode selection can invalidate path state. Generic GPIO init search inconclusive, physical mux/pinout and native independent control unresolved; no firmware/hardware changes.

29.11.2026 D26: actual RD source/fake paired bench, 8 tests PASS, D13/D18/D19/D20/D22 regressions PASS. Mode/STOP invalidate switch evidence; ambiguous pending switch not retried. Existing RD regression 49 PASS +13 subtests; 4 inherited Windows handle errors under MCP launcher, retry pending verification. No live adapter or production changes.

D26 regression resolution: all nine existing optional-module tests PASS after test-process-only subprocess.run wrapper defaults stdin to DEVNULL; no repo or test source modified. Combined distinct focused baseline 53 PASS +13 subtests (four prior failures rerun successfully); not full CI.

29.11.2026 D27: pure load recipe extension and exact temporary RD snapshot test (2c57a5d1), existing Runner/engine/store reused unchanged. 49 PASS, including existing tests and rejection by charge-only Studio/preflight. First fixture temp permission issue corrected by isolated basetemp. No main or production edits. Actual D08 load budget/owner/dual OFF integration remains open.

29.11.2026 D28: actual D08 ledger/store/monitor/binding audit; mixed directional booked dose, existing total/phase budget, exact active step identity and dual OFF candidate. 14 new tests; combined D27/D08 79 PASS +16 subtests; disposable DB roundtrip via existing nonreviewed journal. Snapshot tests namespace collision corrected locally. No persisted mixed limits/atomic review binding, actual dual OFF evidence or production changes.

29.11.2026 D29: exact RD snapshot 345035a2, persisted directional caps and mixed recipe in existing BEGIN, atomic RESERVE/replay, dual OFF receipt candidate, legacy compatibility and concurrency. Combined 93 PASS +16 subtests; first hook newline mismatch corrected. Mixed registry admission/retirement unresolved and explicitly rejected; no physical evidence or production changes.

29.11.2026 D30: reviewed existing RD telemetry/analysis owners, reused D13 morphology/headroom/finalization and D18 arithmetic/service decisions via independent signed observation and assessment contracts. Seven scenario tests PASS with subcases, D13/D18 regression PASS. Identity and coverage retained, no actual input binding/physical proof or production changes.

29.11.2026 D30.1: owner corrected misleading linear D30 diagram; explicit pre-START assessment, ongoing feedback and optional diagnostic intervention, independent protections/budget and final outcome. D31 must cover pre-action decisions/no-action/charge-only as well as combined modes. Existing D12/D18 canon unchanged; no production changes.

29.11.2026 D30.2: active pulse/step diagnostics, primary source audit, explicit metrology and timing qualification, least-dose reviewed candidate selection, independent response features; 8 synthetic tests PASS plus D30/D18 regression. SAE PDF screenshot unavailable, extracted text only. No actual hardware qualification or production change.

30.11.2026 D31: composed pre-START service scenarios and mixed Runner/journal/virtual ExecutionPort tests, explicit load profiles in D26 fixture. 130 PASS +41 subtests; initial KTC test reached budget limit, corrected synthetic matched current/duration and margin. No physical/production action, no complete real service coordinator. D32 handoff/qualification next.

30.11.2026 D32: consolidated BW600_ACCEPTANCE_HANDOFF.md with existing owners, concrete A1–A7 evidence and exit criteria, actual integration gaps and reproduction commands. Corrected two obsolete no-CDC source statements; checkpoint/navigation/handoff/runbook updated. No new physical settings, production changes or hardware actions. D31/D32 local export, last verified GitHub D30.2; publication not confirmed.

30.11.2026 D32.1: штатная общая двунаправленная Kelvin-пара подтверждена по иллюстрациям руководства и обзорам; предварительно 12 AWG/22 AWG, наконечники после A1. Контракт и handoff согласованы. Фактическая распиновка, знак тока, паразитные пути и тепловые пределы R4 не установлены; никаких аппаратных действий. Публикация пока не подтверждена.

30.11.2026 D32.1 publication: fast-forward 5c5d8427 → 2ffbb6595076d3a67b1cac05cd78c3e46d8c087b, 40 changed paths only under research/pb-acid-nir; fresh remote clone all 186 files (185 + manifest) byte-identical and exact membership. No main or physical actions. A1–A7 remain open.
