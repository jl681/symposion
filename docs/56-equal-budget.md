# 02.6.3.4 · Equal Budget Evaluation

[通信消融](55-communication-ablation.md) · [用量计量](../src/symposion/instrumentation.py) · [批量运行](../src/symposion/evaluation/topology/pilot.py) · [预算报告](../src/symposion/evaluation/topology/budget.py)

## 研究问题

给每种拓扑相同的 token 额度，有多少场能完整交付两位作者的回应？在都能交付的题目上，哪种交流方式更能改善论证？前一个问题决定后一个问题的可比范围。

02.6.3.3 的 24 场按独立运行口径计算，单场中位数为 38,699 tokens。实测前按 5,000 向上取整到 40,000，另用历史数据检查相邻的 35,000 和 45,000 两档。历史数据参与选预算，回放只用于检查覆盖率的敏感性。真实复测沿用同样的 3 道题和 6 对开场，重新生成指派与回应。

## 如何计量

- 每场独立计入两份冻结开场的历史输入与输出、适用的完整 Chair 指派、两位作者的初答和修正。输入包含重复上下文与缓存命中。一个 token 计一个单位，费用和时延另计。
- 每组开场仅实际请求一次 Chair。复用指派时仍扣同等预算。历史开场与重复指派不重复计入新增用量。Judge 单列。
- 每次发送前检查余额，返回后按提供方报告的实际用量扣减。恰好用完时接受本次输出。超限时保留消耗、丢弃这次输出，禁止后续请求。用量缺失时停止并记录未知。这个规则限制能用于辩论的输出，最后一次请求仍可能产生超额费用。
- 历史回放按整场已知成本判断能否交付。旧记录没有逐次用量，无法重建提前停止所节省的费用。实际停止过的记录只能按原预算评估。
- 盲评覆盖所有有效发言。预算报告仅纳入两位都完成且符合预算的整场，失败场次仍在完成率分母中。四组共同对照要求同题、同次四场均完成。两两比较只要求涉及的两场都完成，按作者配对，缺失分数不填零。

## 2026-12-23 · DeepSeek Flash

| 每组 6 场 | 回放 35,000 | 回放 40,000 | 回放 45,000 | 实测 40,000 | 实测超限 | 实测独立运行均值 |
|---|---:|---:|---:|---:|---:|---:|
| Independent | 3 | 4 | 6 | 3 | 3 | 36,695 |
| Decentralized | 3 | 3 | 5 | 4 | 2 | 37,652 |
| Centralized | 1 | 2 | 5 | 2 | 3 | 38,170 |
| Hybrid | 2 | 3 | 5 | 2 | 4 | 40,202 |
| 合计完成 | 9 | 12 | 21 | 11 | 12 | — |

**题目影响很大。** T01、T02、T03 实测分别完成 4/8、1/8、6/8。T02 第一次的开场已用 30,867，后续仅余 9,133 tokens，四组全部超限。T01 第二次 Centralized 在修正后仍不满足恰好一个追问的要求，是唯一的非预算失败。

**发言顺序值得进一步控制。** 两人顺序固定，共用余额。12 次超限中，11 次发生在后发言的 Epicurus，另一次发生在 Epictetus 修正时，随后 Epicurus 无法发出请求。角色和顺序同时变化，无法把差异归因于作者。后续可在相同输入下交换顺序。

**用量核对。** 本批共 74 次 Flash 请求，47 次初答消耗 212,824 tokens，21 次修正消耗 89,377，6 次 Chair 指派消耗 16,429。合计新增 318,630 tokens。超出接受上限的部分合计 24,690，已经包含在消耗中。复用的 6 对开场历史成本合计 145,313，未再次发送生成请求。

## 盲评与可比范围

deepseek-v4-pro 对 12 份去重开场和 34 份有效回应给出 46 项发言评分，另有 34 项互动评分。共 85 次请求，5 次未通过引用校验，续跑后 80 项均有效。输入 273,744、输出 20,421，共 294,165 tokens。加上 Flash，本次新增 612,795 tokens。评分通过结构校验仍可能存在语义归属错误。

34 份回应中，12 份来自未完成的辩论。预算内的 11 场提供 22 份可比较回应。只有 T03 第一次四组都完成。四组共同对照限于这一题的两位作者，以下是第二轮相对开场的均分变化（0–2 分）。

| 组别 | 原著支持 | 逻辑连贯 | 追问质量 |
|---|---:|---:|---:|
| Independent | +0.50 | 0.00 | 0.00 |
| Decentralized | 0.00 | −0.50 | 0.00 |
| Centralized | 0.00 | −0.50 | −0.50 |
| Hybrid | 0.00 | −0.50 | −0.50 |

**两两对照**沿用 02.6.3.3 的方向，正值表示 Hybrid 分数较高。可见性比较仅剩 2 个作者配对，Hybrid 相对 Centralized 的复述忠实度低 0.50、回应针对性低 1.00。选题策略比较有 4 个作者配对，Hybrid 相对 Decentralized 的两项分数分别高 0.25、0.50。样本构成不同，不能把两列相加或据此排出稳定名次。

**结论**。在这个额度下，Decentralized 完成场次最多。其余结构仍有可用回应，但完整对照不足，无法判定哪种结构最能提高质量。历史回放从 40,000 增至 45,000 时，完整对照从 2 组增至 4 组。扩大覆盖率的后续实验可以先验证这一档，同时轮换作者顺序。新一批采用重新生成的回答和指派，不能将两批差异全部归因于预算。

## 复现

历史回放只读[通信消融](55-communication-ablation.md)的记录和评分。只看预算覆盖率时可同时省略 `--dataset` 和 `--judge`。以下命令首次运行时使用新的输出目录。

```sh
symposion evaluate topology-budget --run runs/topology-ablation-01 \
  --budgets 35000 40000 45000 --dataset runs/ablation-dataset-01 \
  --judge runs/ablation-judge-01 --output runs/budget-replay-01
```

真实复测沿用冻结输入。去掉 `--live` 可预览剩余额度。含 `--live` 的两条命令会消耗 API 额度。中断后对相应命令添加 `--resume`，保持原目录与预算。已记录的超限场次不会重新生成。不同题次可并行，同一题次的四种策略保持原定顺序。

```sh
symposion evaluate topology --fixed-inputs runs/topology-fixed-01 \
  --communication-ablation --token-budget 40000 --workers 6 \
  --provider deepseek --model deepseek-flash --live --output runs/topology-budget-01
```

离线构建这批回答的盲评样本。

```sh
symposion evaluate topology-dataset --run runs/topology-budget-01 \
  --output runs/budget-dataset-01
```

如需比较质量，单独运行付费盲评。

```sh
symposion evaluate topology-judge --dataset runs/budget-dataset-01 \
  --judge-model deepseek-v4-pro --live --workers 8 --output runs/budget-judge-01
```

离线复核逐次扣减结果。此处额度已经记录在本批配置中，省略 `--budgets`。

```sh
symposion evaluate topology-budget --run runs/topology-budget-01 \
  --dataset runs/budget-dataset-01 --judge runs/budget-judge-01 \
  --output runs/budget-analysis-01
```

预算分析的 summary.json 按额度列出完成率、超额用量、四组对照与两两分差。trials.jsonl 逐场列出历史开场用量、独立运行用量与新增用量。使用同样的 `--run`、`--dataset` 和 `--judge` 运行 [topology-costs](53-topology-costs.md) 可查看各阶段用量和评分成本，运行 [topology-quality](52-quality-improvement.md) 可追踪未完成场次内的单条回应。
