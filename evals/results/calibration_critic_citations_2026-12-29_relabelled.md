# Critic calibration, 2026-12-30

150 claims from `critic_citations_2026-12-29.jsonl`, 142 supported (95%).
Learned methods are scored with 5-fold cross-validation, shuffled 20 times: mean (min-max). Bins, labels and the diagram use each claim's average probability over the shuffles.

| P(supported) from | ECE | Brier | AUC |
|---|---|---|---|
| raw | 0.126 | 0.131 | 0.676 |
| label only | 0.028 (0.028-0.028) | 0.052 (0.052-0.052) | 0.485 (0.485-0.485) |
| fitted | 0.032 (0.031-0.033) | 0.053 (0.052-0.054) | 0.623 (0.565-0.682) |

![Reliability diagram](calibration_critic_citations_2026-12-29_relabelled.svg)

## By label

| Critic label | claims | actually supported | mean raw | mean fitted |
|---|---|---|---|---|
| SUPPORTED | 126 | 0.96 | 0.97 | 0.96 |
| PARTIAL | 20 | 0.90 | 0.18 | 0.90 |
| UNSUPPORTED | 1 | 1.00 | 0.05 | 0.70 |
| CONTRADICTED | 3 | 0.67 | 0.05 | 0.74 |

## Bins: raw

| P(supported) | claims | mean predicted | actually supported |
|---|---|---|---|
| 0.0-0.1 | 8 | 0.06 | 0.75 |
| 0.1-0.2 | 8 | 0.16 | 0.88 |
| 0.2-0.3 | 8 | 0.25 | 1.00 |
| 0.8-0.9 | 1 | 0.85 | 1.00 |
| 0.9-1.0 | 125 | 0.97 | 0.96 |

## Bins: fitted

| P(supported) | claims | mean predicted | actually supported |
|---|---|---|---|
| 0.6-0.7 | 3 | 0.66 | 1.00 |
| 0.8-0.9 | 12 | 0.89 | 1.00 |
| 0.9-1.0 | 135 | 0.96 | 0.94 |
