# Critic calibration, 2026-12-30

150 claims from `critic_citations_2026-12-30.jsonl`, 142 supported (95%).
Learned methods are scored with 5-fold cross-validation, shuffled 20 times: mean (min-max). Bins, labels and the diagram use each claim's average probability over the shuffles.

| P(supported) from | ECE | Brier | AUC |
|---|---|---|---|
| raw | 0.047 | 0.066 | 0.629 |
| label only | 0.017 (0.017-0.017) | 0.052 (0.052-0.052) | 0.434 (0.434-0.434) |
| fitted | 0.015 (0.007-0.018) | 0.051 (0.049-0.052) | 0.590 (0.556-0.639) |

![Reliability diagram](calibration_critic_citations_2026-12-30.svg)

## By label

| Critic label | claims | actually supported | mean raw | mean fitted |
|---|---|---|---|---|
| SUPPORTED | 141 | 0.96 | 0.97 | 0.96 |
| PARTIAL | 7 | 0.86 | 0.22 | 0.84 |
| UNSUPPORTED | 1 | 1.00 | 0.25 | 0.60 |
| CONTRADICTED | 1 | 0.00 | 0.10 | 0.83 |

## Bins: raw

| P(supported) | claims | mean predicted | actually supported |
|---|---|---|---|
| 0.0-0.1 | 2 | 0.10 | 0.50 |
| 0.1-0.2 | 1 | 0.15 | 0.00 |
| 0.2-0.3 | 6 | 0.26 | 1.00 |
| 0.9-1.0 | 141 | 0.97 | 0.96 |

## Bins: fitted

| P(supported) | claims | mean predicted | actually supported |
|---|---|---|---|
| 0.6-0.7 | 1 | 0.60 | 1.00 |
| 0.8-0.9 | 7 | 0.83 | 0.86 |
| 0.9-1.0 | 142 | 0.96 | 0.95 |
