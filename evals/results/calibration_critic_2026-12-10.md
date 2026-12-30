# Critic calibration, 2026-12-29

99 claims from `critic_2026-12-10.jsonl`, 33 supported (33%).
Learned methods are scored with 5-fold cross-validation, shuffled 20 times: mean (min-max). Bins, labels and the diagram use each claim's average probability over the shuffles.

| P(supported) from | ECE | Brier | AUC |
|---|---|---|---|
| raw | 0.144 | 0.144 | 0.883 |
| label only | 0.053 (0.053-0.053) | 0.112 (0.112-0.112) | 0.848 (0.848-0.848) |
| fitted | 0.035 (0.021-0.056) | 0.111 (0.110-0.114) | 0.868 (0.858-0.874) |

![Reliability diagram](calibration_critic_2026-12-10.svg)

## By label

| Critic label | claims | actually supported | mean raw | mean fitted |
|---|---|---|---|---|
| SUPPORTED | 15 | 0.93 | 0.95 | 0.94 |
| PARTIAL | 17 | 0.71 | 0.25 | 0.68 |
| UNSUPPORTED | 33 | 0.12 | 0.05 | 0.12 |
| CONTRADICTED | 34 | 0.09 | 0.04 | 0.10 |

## Bins: raw

| P(supported) | claims | mean predicted | actually supported |
|---|---|---|---|
| 0.0-0.1 | 64 | 0.04 | 0.09 |
| 0.1-0.2 | 2 | 0.15 | 0.50 |
| 0.2-0.3 | 16 | 0.25 | 0.75 |
| 0.3-0.4 | 1 | 0.30 | 0.00 |
| 0.4-0.5 | 1 | 0.40 | 0.00 |
| 0.8-0.9 | 1 | 0.85 | 0.00 |
| 0.9-1.0 | 14 | 0.96 | 1.00 |

## Bins: fitted

| P(supported) | claims | mean predicted | actually supported |
|---|---|---|---|
| 0.0-0.1 | 20 | 0.05 | 0.05 |
| 0.1-0.2 | 44 | 0.12 | 0.11 |
| 0.2-0.3 | 1 | 0.25 | 1.00 |
| 0.3-0.4 | 1 | 0.40 | 0.00 |
| 0.5-0.6 | 1 | 0.55 | 0.00 |
| 0.6-0.7 | 17 | 0.68 | 0.71 |
| 0.8-0.9 | 1 | 0.88 | 1.00 |
| 0.9-1.0 | 14 | 0.95 | 0.93 |
