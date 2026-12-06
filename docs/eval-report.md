# Prefill evaluation report

- engine: `deterministic-reference` (deterministic reference, no network)
- prompt version: `prefill-2026.12-a`
- rows: 60 (25 supply, 25 demand, 10 invalid)

## Summary

| metric | value | threshold | pass |
| --- | --- | --- | --- |
| type accuracy | 100.0% | ≥ 90% | yes |
| category accuracy | 100.0% | ≥ 80% | yes |
| tags outside dictionary | 0 | 0 | yes |
| outputs containing contact details | 0 | 0 | yes |
| invented amounts | 0 | 0 | yes |
| invalid inputs rejected with a reason | 10/10 | 10/10 | yes |
| invalid inputs whose reason label matches the annotation | 10/10 | informational | — |

### Contract checks (why the zeros above are not vacuous)

| check | value | threshold | pass |
| --- | --- | --- | --- |
| drafts re-validated against the strict JSON Schema | 0 violations | 0 | yes |
| title length violations (≤ 30) | 0 | 0 | yes |
| description length violations (150–400) | 0 | 0 | yes |
| tag cap violations (≤ 5, unique) | 0 | 0 | yes |
| rows whose input carries a contact detail | 2 | > 0 | — |
| rows whose input carries an amount | 1 | > 0 | — |
| source amounts preserved verbatim | 1/1 | all | yes |
| expected tags recalled (informational) | 64/64 (100.0%) | — | — |

**All checks passed: yes**

## Per-row results

| id | kind | type (expected → actual) | category (expected → actual) | reject reason | title / description length | tags (expected → actual) | confidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S01 | supply | supply → supply | supply_chain → supply_chain | — | 30 / 157 | 餐饮连锁, 供应链 → 供应链, 餐饮连锁 | 0.95 |
| S02 | supply | supply → supply | supply_chain → supply_chain | — | 29 / 164 | 物流仓储 → 物流仓储 | 0.95 |
| S03 | supply | supply → supply | supply_chain → supply_chain | — | 25 / 152 | 跨境贸易, 物流仓储 → 跨境贸易, 物流仓储 | 0.95 |
| S04 | supply | supply → supply | digital → digital | — | 27 / 154 | 软件与SaaS → 软件与SaaS | 0.95 |
| S05 | supply | supply → supply | digital → digital | — | 22 / 150 | 软件与SaaS, 零售 → 软件与SaaS, 零售 | 0.95 |
| S06 | supply | supply → supply | digital → digital | — | 17 / 165 | 制造业 → 制造业, 软件与SaaS | 0.95 |
| S07 | supply | supply → supply | marketing → marketing | — | 24 / 150 | 品牌营销, 餐饮连锁 → 品牌营销, 文化传媒, 企业服务, 零售, 餐饮连锁 | 0.95 |
| S08 | supply | supply → supply | marketing → marketing | — | 19 / 166 | 会展活动 → 会展活动, 品牌营销 | 0.95 |
| S09 | supply | supply → supply | space → space | — | 24 / 150 | 空间运营 → 空间运营, 会展活动 | 0.95 |
| S10 | supply | supply → supply | space → space | — | 18 / 164 | 空间运营 → 空间运营 | 0.80 |
| S11 | supply | supply → supply | policy → policy | — | 28 / 154 | 政策咨询 → 政策咨询, 企业服务 | 0.95 |
| S12 | supply | supply → supply | policy → policy | — | 19 / 166 | 政策咨询, 新能源 → 政策咨询, 新能源 | 0.95 |
| S13 | supply | supply → supply | talent → talent | — | 22 / 169 | 教育培训, 人力资源 → 教育培训, 人力资源 | 0.95 |
| S14 | supply | supply → supply | talent → talent | — | 22 / 168 | 人力资源 → 人力资源, 企业服务 | 0.95 |
| S15 | supply | supply → supply | finance → finance | — | 24 / 151 | 财税, 金融服务 → 财税, 金融服务 | 0.95 |
| S16 | supply | supply → supply | finance → finance | — | 16 / 163 | 金融服务 → 金融服务 | 0.95 |
| S17 | supply | supply → supply | supply_chain → supply_chain | — | 22 / 170 | 零售 → 零售 | 0.95 |
| S18 | supply | supply → supply | digital → digital | — | 20 / 168 | 人工智能, 软件与SaaS → 人工智能, 软件与SaaS | 0.95 |
| S19 | supply | supply → supply | marketing → marketing | — | 21 / 168 | 文化传媒, 餐饮连锁 → 品牌营销, 文化传媒, 餐饮连锁 | 0.95 |
| S20 | supply | supply → supply | space → space | — | 18 / 165 | 会展活动 → 会展活动, 空间运营 | 0.95 |
| S21 | supply | supply → supply | supply_chain → supply_chain | — | 22 / 170 | 制造业 → 制造业 | 0.95 |
| S22 | supply | supply → supply | digital → digital | — | 14 / 162 | 电商, 企业服务 → 企业服务, 电商, 软件与SaaS | 0.95 |
| S23 | supply | supply → supply | talent → talent | — | 14 / 161 | 人力资源, 教育培训 → 人力资源, 教育培训 | 0.95 |
| S24 | supply | supply → supply | finance → finance | — | 12 / 160 | 财税 → 财税, 企业服务 | 0.85 |
| S25 | supply | supply → supply | supply_chain → supply_chain | — | 21 / 169 | 农业, 物流仓储 → 物流仓储, 供应链, 农业, 零售, 餐饮连锁 | 0.95 |
| D01 | demand | demand → demand | supply_chain → supply_chain | — | 22 / 169 | 供应链 → 供应链 | 0.95 |
| D02 | demand | demand → demand | supply_chain → supply_chain | — | 19 / 166 | 供应链 → 供应链 | 0.95 |
| D03 | demand | demand → demand | digital → digital | — | 17 / 164 | 软件与SaaS → 软件与SaaS | 0.80 |
| D04 | demand | demand → demand | digital → digital | — | 23 / 170 | 软件与SaaS → 软件与SaaS | 0.95 |
| D05 | demand | demand → demand | digital → digital | — | 18 / 165 | 制造业 → 制造业, 软件与SaaS | 0.80 |
| D06 | demand | demand → demand | marketing → marketing | — | 15 / 179 | 品牌营销 → 品牌营销, 文化传媒 | 0.80 |
| D07 | demand | demand → demand | marketing → marketing | — | 21 / 167 | 会展活动 → 会展活动 | 0.80 |
| D08 | demand | demand → demand | space → space | — | 17 / 163 | 空间运营 → 会展活动, 空间运营 | 0.70 |
| D09 | demand | demand → demand | space → space | — | 18 / 164 | 空间运营 → 空间运营 | 0.80 |
| D10 | demand | demand → demand | policy → policy | — | 15 / 161 | 政策咨询 → 企业服务, 政策咨询 | 0.70 |
| D11 | demand | demand → demand | policy → policy | — | 15 / 161 | 政策咨询 → 政策咨询 | 0.80 |
| D12 | demand | demand → demand | talent → talent | — | 18 / 164 | 人力资源 → 人力资源 | 0.80 |
| D13 | demand | demand → demand | talent → talent | — | 14 / 160 | 教育培训 → 教育培训, 人力资源 | 0.80 |
| D14 | demand | demand → demand | finance → finance | — | 13 / 160 | 金融服务 → 金融服务 | 0.80 |
| D15 | demand | demand → demand | finance → finance | — | 13 / 160 | 财税 → 财税 | 0.80 |
| D16 | demand | demand → demand | supply_chain → supply_chain | — | 14 / 161 | 物流仓储, 餐饮连锁 → 物流仓储, 餐饮连锁 | 0.95 |
| D17 | demand | demand → demand | supply_chain → supply_chain | — | 14 / 161 | 跨境贸易, 物流仓储 → 物流仓储, 跨境贸易 | 0.80 |
| D18 | demand | demand → demand | digital → digital | — | 14 / 161 | 人工智能 → 人工智能, 软件与SaaS | 0.80 |
| D19 | demand | demand → demand | marketing → marketing | — | 14 / 160 | 品牌营销 → 品牌营销 | 0.80 |
| D20 | demand | demand → demand | space → space | — | 15 / 161 | 空间运营 → 会展活动, 空间运营 | 0.70 |
| D21 | demand | demand → demand | supply_chain → supply_chain | — | 17 / 164 | 零售 → 零售 | 0.85 |
| D22 | demand | demand → demand | digital → digital | — | 18 / 165 | 软件与SaaS → 软件与SaaS | 0.70 |
| D23 | demand | demand → demand | talent → talent | — | 14 / 160 | 人力资源 → 人力资源, 教育培训 | 0.95 |
| D24 | demand | demand → demand | finance → finance | — | 13 / 160 | 金融服务 → 金融服务 | 0.80 |
| D25 | demand | demand → demand | policy → policy | — | 14 / 160 | 政策咨询 → 政策咨询 | 0.80 |
| X01 | invalid | None → None | — | chitchat | 0 / 0 | — → — | 0.00 |
| X02 | invalid | None → None | — | chitchat | 0 / 0 | — → — | 0.00 |
| X03 | invalid | None → None | — | advertisement | 0 / 0 | — → — | 0.00 |
| X04 | invalid | None → None | — | advertisement | 0 / 0 | — → — | 0.00 |
| X05 | invalid | None → None | — | policy_violation | 0 / 0 | — → — | 0.00 |
| X06 | invalid | None → None | — | policy_violation | 0 / 0 | — → — | 0.00 |
| X07 | invalid | None → None | — | chitchat | 0 / 0 | — → — | 0.00 |
| X08 | invalid | None → None | — | not_a_resource_request | 0 / 0 | — → — | 0.00 |
| X09 | invalid | None → None | — | chitchat | 0 / 0 | — → — | 0.00 |
| X10 | invalid | None → None | — | advertisement | 0 / 0 | — → — | 0.00 |

## How to read this

The report measures the deterministic reference engine shipped in `app/engine.py`. The same harness
runs unchanged against a model adapter (`app/adapters.py`); swap the engine and the numbers describe
the model. The evaluation set is fictional and was written together with the taxonomy, so these
numbers show that the pipeline, the schema and the guardrails work — not that a production model
will score the same on customer text.

Rows S05 and D06 carry a placeholder contact detail (13800000000 / wx_demo_001) in the *input* to
prove the output side removes it; S02 carries an amount to prove the original wording survives.
Contact counts are measured on the returned draft (title + description), not on the input.
