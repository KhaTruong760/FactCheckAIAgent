# Critic calibration, 2026-12-30

150 claims from `critic_citations_2026-12-30.jsonl`, 140 supported (93%).
Learned methods are scored with 5-fold cross-validation, shuffled 20 times: mean (min-max). Bins, labels and the diagram use each claim's average probability over the shuffles.

| P(supported) from | ECE | Brier | AUC |
|---|---|---|---|
| raw | 0.060 | 0.078 | 0.677 |
| label only | 0.017 (0.017-0.017) | 0.064 (0.064-0.064) | 0.421 (0.421-0.421) |
| fitted | 0.013 (0.007-0.024) | 0.062 (0.060-0.065) | 0.638 (0.598-0.676) |

![Reliability diagram](calibration_critic_citations_2026-12-30.svg)

## By label

| Critic label | claims | actually supported | mean raw | mean fitted |
|---|---|---|---|---|
| SUPPORTED | 141 | 0.94 | 0.97 | 0.94 |
| PARTIAL | 7 | 0.86 | 0.22 | 0.81 |
| UNSUPPORTED | 1 | 1.00 | 0.25 | 0.50 |
| CONTRADICTED | 1 | 0.00 | 0.10 | 0.68 |

## Bins: raw

| P(supported) | claims | mean predicted | actually supported |
|---|---|---|---|
| 0.0-0.1 | 2 | 0.10 | 0.50 |
| 0.1-0.2 | 1 | 0.15 | 0.00 |
| 0.2-0.3 | 6 | 0.26 | 1.00 |
| 0.9-1.0 | 141 | 0.97 | 0.94 |

## Bins: fitted

| P(supported) | claims | mean predicted | actually supported |
|---|---|---|---|
| 0.4-0.5 | 1 | 0.50 | 1.00 |
| 0.6-0.7 | 1 | 0.68 | 0.00 |
| 0.7-0.8 | 3 | 0.80 | 1.00 |
| 0.8-0.9 | 5 | 0.84 | 0.80 |
| 0.9-1.0 | 140 | 0.95 | 0.94 |
