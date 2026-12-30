# Critic calibration, 2026-12-29

150 claims from `critic_citations_2026-12-29.jsonl`, 140 supported (93%).
Learned methods are scored with 5-fold cross-validation, shuffled 20 times: mean (min-max). Bins, labels and the diagram use each claim's average probability over the shuffles.

| P(supported) from | ECE | Brier | AUC |
|---|---|---|---|
| raw | 0.112 | 0.122 | 0.734 |
| label only | 0.024 (0.024-0.024) | 0.061 (0.061-0.061) | 0.580 (0.580-0.580) |
| fitted | 0.028 (0.027-0.028) | 0.061 (0.061-0.062) | 0.704 (0.674-0.737) |

![Reliability diagram](calibration_critic_citations_2026-12-29.svg)

## By label

| Critic label | claims | actually supported | mean raw | mean fitted |
|---|---|---|---|---|
| SUPPORTED | 126 | 0.96 | 0.97 | 0.96 |
| PARTIAL | 20 | 0.80 | 0.18 | 0.82 |
| UNSUPPORTED | 1 | 1.00 | 0.05 | 0.65 |
| CONTRADICTED | 3 | 0.67 | 0.05 | 0.69 |

## Bins: raw

| P(supported) | claims | mean predicted | actually supported |
|---|---|---|---|
| 0.0-0.1 | 8 | 0.06 | 0.62 |
| 0.1-0.2 | 8 | 0.16 | 0.88 |
| 0.2-0.3 | 8 | 0.25 | 0.88 |
| 0.8-0.9 | 1 | 0.85 | 1.00 |
| 0.9-1.0 | 125 | 0.97 | 0.96 |

## Bins: fitted

| P(supported) | claims | mean predicted | actually supported |
|---|---|---|---|
| 0.6-0.7 | 3 | 0.62 | 1.00 |
| 0.8-0.9 | 21 | 0.82 | 0.76 |
| 0.9-1.0 | 126 | 0.96 | 0.96 |
