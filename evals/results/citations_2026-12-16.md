# Citation precision, 2026-12-16

Share of cited report sentences whose cited pages state the sentence, hand-labelled per `evals/datasets/citations/GUIDE.md`. Random stratum only (the `flagged` stratum is for the Critic eval). Brackets are 95% Wilson intervals.

Random rows labelled: pipeline (`citations.jsonl`) 106/174; single agent (`single_agent.jsonl`) 88/88; chatbot (`chatbot.jsonl`) 122/122.

## Same topics only (9 topics every labelled system covers)

| system | n | strict: SUPPORTED only | lenient: PARTIAL counted as supported |
|---|---|---|---|
| pipeline | 106 | 0.95 (0.89–0.98) | 0.98 (0.93–0.99) |
| single agent | 88 | 0.99 (0.94–1.00) | 0.99 (0.94–1.00) |
| chatbot | 122 | 0.91 (0.85–0.95) | 0.93 (0.88–0.97) |

## All labelled rows

| system | n | strict: SUPPORTED only | lenient: PARTIAL counted as supported |
|---|---|---|---|
| pipeline | 106 | 0.95 (0.89–0.98) | 0.98 (0.93–0.99) |
| single agent | 88 | 0.99 (0.94–1.00) | 0.99 (0.94–1.00) |
| chatbot | 122 | 0.91 (0.85–0.95) | 0.93 (0.88–0.97) |

## Label counts (all labelled rows)

| system | SUPPORTED | PARTIAL | UNSUPPORTED | CONTRADICTED |
|---|---|---|---|---|
| pipeline | 101 | 3 | 2 | 0 |
| single agent | 87 | 0 | 1 | 0 |
| chatbot | 111 | 3 | 7 | 1 |

## Per topic (strict)

| topic | pipeline n | pipeline | single agent n | single agent | chatbot n | chatbot |
|---|---|---|---|---|---|---|
| Avatar is the highest grossing film of all time. | 10 | 0.90 | 3 | 0.67 | 16 | 0.94 |
| Electric cars produce more lifetime emissions than petrol cars | 16 | 1.00 | 7 | 1.00 | 9 | 0.89 |
| India has overtaken Japan as the world's forth-largest economy | 9 | 1.00 | 8 | 1.00 | 14 | 0.93 |
| Lionel Messi has won the most trophies in football history | 5 | 1.00 | 10 | 1.00 | 17 | 0.76 |
| The EU AI Act bans facial recognition in public spaces | 16 | 1.00 | 14 | 1.00 | 15 | 1.00 |
| The Great Wall of China is visible from space with the naked eye | 5 | 1.00 | 11 | 1.00 | 16 | 0.94 |
| The Nile is the longest river | 10 | 1.00 | 14 | 1.00 | 16 | 1.00 |
| the Great Barrier Reef bleaching | 31 | 0.87 | 14 | 1.00 | 5 | 0.80 |
| vietnam is the biggest coffee export country | 4 | 1.00 | 7 | 1.00 | 14 | 0.86 |

## Not SUPPORTED: pipeline (5)

- cit-007 PARTIAL: "Southern cover dipped from 26.9% to 26.4%, within the margin of error, and remains below the long-term average of 29.3%."
- cit-025 PARTIAL: "Mortality began at lower heat stress than the earlier guideline of more than 8 DHW."
- cit-027 PARTIAL: "Central cover rose from 28.6% to 31.6%, a relative increase of 10.2%; AIMS said the rise was within the margin of error, and cover remains a..."
- cit-037 UNSUPPORTED: "A later draft decision, unveiled on a Friday night in Paris (DW article dated 4 July 2026), left the reef off the list of World Heritage in ..."
- cit-049 UNSUPPORTED: "One source says the original Avatar remains the highest-grossing film in history with about $2.9 billion worldwide, while a Box Office Mojo ..."

## Not SUPPORTED: single agent (1)

- sa-cit-054 UNSUPPORTED: "In the inflation-adjusted ranking, which Statista says is only available for the North American box office, Avatar is 15th."

## Not SUPPORTED: chatbot (11)

- bot-cit-003 PARTIAL: "Vietnam shipped 28.5 million bags (19.5%)."
- bot-cit-004 UNSUPPORTED: "By volume, Brazil exported 37.9 million bags of coffee in 2025/26 (2.27 million tonnes), 26% of world trade."
- bot-cit-009 PARTIAL: "Reef managers are preparing for a strong El Niño, with the bleaching risk highest from January to March."
- bot-cit-030 UNSUPPORTED: "Box Office Mojo reported that in 47 days Avatar had grossed $601.1 million domestically, while Titanic made $600.8 million in its entire run..."
- bot-cit-031 UNSUPPORTED: "Yahoo gives a different date: it says his latest Copa América win overtook Alves and put him on 45 titles."
- bot-cit-034 UNSUPPORTED: "Sports Illustrated says 48 trophies."
- bot-cit-041 UNSUPPORTED: "Reports of Messi passing Alves date from 2023, when Inter Miami won the Leagues Cup and Messi's collection reached 44."
- bot-cit-042 PARTIAL: "MessiStat counts 47 senior team titles: 35 Barcelona, 3 PSG, 4 Inter Miami and 5 Argentina."
- bot-cit-063 CONTRADICTED: "He did so with a telephoto lens."
- bot-cit-088 UNSUPPORTED: "**EVs start with a "carbon debt."** One study found that during the first two years of operation, EVs produce 30% higher CO₂ emissions than ..."
- bot-cit-123 UNSUPPORTED: "Morgan Stanley forecasts India becoming the third-largest economy by 2028."
