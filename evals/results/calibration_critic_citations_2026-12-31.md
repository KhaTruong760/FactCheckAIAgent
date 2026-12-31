# Critic calibration, 2026-12-31

150 claims from `critic_citations_2026-12-31.jsonl`, 142 supported (95%).
Learned methods are scored with 5-fold cross-validation, shuffled 20 times: mean (min-max). Bins, labels and the diagram use each claim's average probability over the shuffles.

| P(supported) from | ECE | Brier | AUC |
|---|---|---|---|
| raw | 0.038 | 0.061 | 0.697 |
| label only | 0.020 (0.020-0.020) | 0.053 (0.053-0.053) | 0.311 (0.311-0.311) |
| fitted | 0.014 (0.009-0.020) | 0.051 (0.050-0.052) | 0.663 (0.622-0.712) |

![Reliability diagram](calibration_critic_citations_2026-12-31.svg)

## By label

| Critic label | claims | actually supported | mean raw | mean fitted |
|---|---|---|---|---|
| SUPPORTED | 143 | 0.96 | 0.97 | 0.96 |
| PARTIAL | 5 | 0.80 | 0.18 | 0.80 |
| CONTRADICTED | 2 | 0.50 | 0.05 | 0.56 |

## Bins: raw

| P(supported) | claims | mean predicted | actually supported |
|---|---|---|---|
| 0.0-0.1 | 3 | 0.06 | 0.33 |
| 0.1-0.2 | 2 | 0.15 | 1.00 |
| 0.2-0.3 | 2 | 0.25 | 1.00 |
| 0.9-1.0 | 143 | 0.97 | 0.96 |

## Bins: fitted

| P(supported) | claims | mean predicted | actually supported |
|---|---|---|---|
| 0.3-0.4 | 1 | 0.35 | 1.00 |
| 0.7-0.8 | 5 | 0.79 | 0.80 |
| 0.8-0.9 | 1 | 0.87 | 0.00 |
| 0.9-1.0 | 143 | 0.96 | 0.96 |
