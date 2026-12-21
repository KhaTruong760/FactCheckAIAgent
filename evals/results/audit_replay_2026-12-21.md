# Audit replay, 2026-12-21

360 hand-labelled cited sentences, audit model `claude-sonnet-5-5`. Gold is the human label; *flagged* means any label other than SUPPORTED.

| config | exact agreement | supported-vs-not agreement | false flags (gold SUPPORTED) | bad citations caught | cost |
|---|---|---|---|---|---|
| bm25 top 3 (in-graph audit) | 0.797 | 0.808 | 57 | 10 / 22 | $0.85 |
| full cited pages (D8 judge) | 0.847 | 0.861 | 38 | 10 / 22 | $1.70 |

## Supported-vs-not agreement per source

| config | chatbot (n=122) | pipeline (n=150) | single_agent (n=88) |
|---|---|---|---|
| bm25 top 3 (in-graph audit) | 0.869 | 0.733 | 0.852 |
| full cited pages (D8 judge) | 0.926 | 0.813 | 0.852 |

## Good enough to judge the Week 5 ablations? (DECISIONS.md D8)

Needs supported-vs-not agreement ≥ 0.90 on pipeline sentences, and fewer false flags (all sources) than real errors, or a config's score mostly measures the judge. Report sentences only: the pipeline's flagged stratum (Critic claims) is left out, 44 rows.

| config | pipeline agreement | false flags vs real errors | passes |
|---|---|---|---|
| bm25 top 3 (in-graph audit) | 0.821 | 37 vs 17 | no |
| full cited pages (D8 judge) | 0.906 | 22 vs 17 | no |

## Is the difference more than noise? (bm25 top 3 (in-graph audit) vs full cited pages (D8 judge))

- Passages identical in both configs: 1 sentences, label changed on 0 (0.0%). Retrieval can't explain these; it's the model's variance.
- Passages differ: 359 sentences, label changed on 47 (13.1%).

Label changes where passages differ (bm25 top 3 (in-graph audit) → full cited pages (D8 judge), human label):

- PARTIAL → SUPPORTED (gold SUPPORTED): 25
- SUPPORTED → PARTIAL (gold SUPPORTED): 6
- SUPPORTED → UNSUPPORTED (gold SUPPORTED): 5
- UNSUPPORTED → SUPPORTED (gold SUPPORTED): 3
- CONTRADICTED → SUPPORTED (gold SUPPORTED): 2
- PARTIAL → SUPPORTED (gold UNSUPPORTED): 1
- UNSUPPORTED → PARTIAL (gold SUPPORTED): 1
- PARTIAL → SUPPORTED (gold PARTIAL): 1
- PARTIAL → UNSUPPORTED (gold SUPPORTED): 1
- SUPPORTED → PARTIAL (gold UNSUPPORTED): 1
- SUPPORTED → PARTIAL (gold CONTRADICTED): 1

## Rows where a config disagrees with the human label

<details><summary><b>bm25 top 3 (in-graph audit)</b> (69)</summary>

- cit-003 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The AIMS Long-Term Monitoring Program 2025-26 annual summary report, released 11 August 2026, found early signs of recov"
- cit-006 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The AIMS Long-Term Monitoring Program 2025-26 annual report, reported in August 2026, surveyed 121 reefs across the Nort"
- cit-007 [pipeline] gold PARTIAL, audit SUPPORTED (passages differ): "Southern cover dipped from 26.9% to 26.4%, within the margin of error, and remains below the long-term average of 29.3%."
- cit-009 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "On 21 June 2021 UNESCO recommended listing the Great Barrier Reef as 'in danger', citing climate change as the most seri"
- cit-012 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The 2021 UNESCO draft recommendation to list the reef as 'in danger' acknowledged strong commitment to the Reef 2050 Pla"
- cit-013 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The Great Barrier Reef Marine Park Authority attributed the 2020 mass bleaching, the reef's third in five years, to prol"
- cit-017 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "A March 2017 Nature paper showed that huge sections of an 800-kilometre stretch of the northern reef died in 2016 from h"
- cit-018 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "After Sussan Ley's 8-day lobbying trip to Europe, where she met representatives of 18 countries, the 21-country World He"
- cit-019 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "In July 2026 a draft UNESCO World Heritage Committee decision again left the Great Barrier Reef off the 'in danger' list"
- cit-025 [pipeline] gold PARTIAL, audit SUPPORTED (passages differ): "Mortality began at lower heat stress than the earlier guideline of more than 8 DHW."
- cit-027 [pipeline] gold PARTIAL, audit SUPPORTED (passages differ): "Central cover rose from 28.6% to 31.6%, a relative increase of 10.2%; AIMS said the rise was within the margin of error,"
- cit-032 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Of the 121 reefs surveyed, 28% showed an increase in hard coral cover, 56% showed no net change and 16% declined. AIMS L"
- cit-038 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "On 23 July 2021 the UNESCO World Heritage Committee decided not to place the Great Barrier Reef on the 'in danger' list."
- cit-041 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The VICOFA chairman wrote that by the early 2000s Vietnam had become the world's second-largest producer and exporter of"
- cit-046 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "These figures cover all coffee products, including roasted and instant."
- cit-047 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Vietnam's rise to become the world's second-largest coffee producer began in 1994. Coffee-Consulate links this partly to"
- cit-053 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "It is the third-biggest film in global box office history."
- cit-059 [pipeline] gold SUPPORTED, audit UNSUPPORTED (passages differ): "Avatar's China reissue began on Friday, March 12, 2021. Disney announced on March 13, 2021 that Avatar had retaken the a"
- cit-061 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Box Office Mojo lists Avatar (2009) with a lifetime worldwide gross of $2,923,710,708, which includes re-releases. This "
- cit-063 [pipeline] gold PARTIAL, audit SUPPORTED (passages differ): "Before the China reissue, Endgame led Avatar by about $7.82 million. After the reissue's first two days, which added an "
- cit-064 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Man of Many (Nov 2025) ranks Avatar (2009) first in worldwide gross at $2,923,710,708."
- cit-070 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Lionel Messi won his 46th career trophy by clinching the 2024 Supporters' Shield with Inter Miami, according to his offi"
- cit-072 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Its broad method counts every senior team trophy, including super cups, Olympic gold and the U-20 World Cup, giving Mess"
- cit-075 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Article 5(1) of the AI Act states that the law-enforcement real-time biometric identification ban is without prejudice t"
- cit-078 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Article 5(5) lets a Member State decide whether to fully or partially authorise law-enforcement real-time remote biometr"
- cit-145 [pipeline] gold SUPPORTED, audit CONTRADICTED (passages differ): "It must comply with safeguards in the national law authorising it, including temporal, geographic and personal limitatio"
- cit-119 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "NASA astronaut Leroy Chiao photographed part of the Wall from the ISS on 24 November 2004 using a 180 mm telephoto lens."
- cit-077 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The October 2025 outlook projects India ahead in 2026, and the Indian Express report on the April 2026 outlook says the "
- cit-086 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The Indian government claims India is 'poised to displace Germany from the third rank' with a projected GDP of $7.3 tril"
- cit-089 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Chartrival gives 2025 GDP per person (nominal, not PPP) of $35,951 for Japan and $2,702 for India. India has about 1.46 "
- cit-094 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "A December 2023 Cabinet Office estimate said Japan's nominal GDP would top 600 trillion yen in fiscal 2024 for the first"
- cit-133 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Japan's is about $59,712 by IMF (2026) and about $55,422 by World Bank (2024/25), both in international dollars, roughly"
- cit-081 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Amazon source dispute: candidate headwaters include the Apurímac, the Mantaro and the Marañón. One route follows Peru's "
- cit-093 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "In June 2007, Brazilian scientists reported that the Amazon River is longer than the Nile. They said it is about 6,800 k"
- cit-096 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The USGS takes its world river lengths from The Water Encyclopedia: Hydrologic Data and Internet Resources (3rd ed., 200"
- cit-099 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "In June 2007, Brazilian scientists claimed the Amazon is the world's longest river, putting it at 6,800 km versus 6,695 "
- cit-108 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "A compact electric SUV with a 650 km range emits nearly 20 tCO2e, of which 11.3 tCO2e comes from the battery."
- cit-109 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Greenenergy.net estimates that oil extraction and refining add roughly 15–25% on top of petrol tailpipe emissions, and t"
- cit-135 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "ADEME estimates that a small electric city car emits about 8 tCO2e to manufacture, of which 3.6 tCO2e comes from the bat"
- cit-144 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "It is about 24,000 km in Germany (330 g) and about 39,000 km in Poland (589 g)."
- bot-cit-003 [chatbot] gold PARTIAL, audit SUPPORTED (passages differ): "Vietnam shipped 28.5 million bags (19.5%)."
- bot-cit-004 [chatbot] gold UNSUPPORTED, audit SUPPORTED (passages differ): "By volume, Brazil exported 37.9 million bags of coffee in 2025/26 (2.27 million tonnes), 26% of world trade."
- bot-cit-006 [chatbot] gold SUPPORTED, audit PARTIAL (passages differ): "By value, Brazil sold coffee worth about US$14.9 billion in 2025-26, which is 20.8 percent of the US$71.8 billion world "
- bot-cit-009 [chatbot] gold PARTIAL, audit SUPPORTED (passages differ): "Reef managers are preparing for a strong El Niño, with the bleaching risk highest from January to March."
- bot-cit-028 [chatbot] gold SUPPORTED, audit UNSUPPORTED (passages differ): "Another source's 48 includes the Under-20 World Cup and Olympic gold with Argentina."
- bot-cit-029 [chatbot] gold SUPPORTED, audit PARTIAL (passages differ): "One source says Messi has more trophies than Ronaldo (48 to 36) and more Ballons d'Or (8 to 5)."
- bot-cit-031 [chatbot] gold UNSUPPORTED, audit SUPPORTED (passages differ): "Yahoo gives a different date: it says his latest Copa América win overtook Alves and put him on 45 titles."
- bot-cit-034 [chatbot] gold UNSUPPORTED, audit SUPPORTED (passages differ): "Sports Illustrated says 48 trophies."
- bot-cit-037 [chatbot] gold SUPPORTED, audit CONTRADICTED (passages differ): "It says this explains why other sources give 46."
- bot-cit-090 [chatbot] gold SUPPORTED, audit PARTIAL (passages differ): "In 2007, Brazilian scientists claimed to have traced the Amazon's source to a snow-capped mountain in southern Peru."
- bot-cit-063 [chatbot] gold CONTRADICTED, audit SUPPORTED (passages differ): "He did so with a telephoto lens."
- bot-cit-088 [chatbot] gold UNSUPPORTED, audit SUPPORTED (passages differ): "**EVs start with a "carbon debt."** One study found that during the first two years of operation, EVs produce 30% higher"
- bot-cit-097 [chatbot] gold SUPPORTED, audit CONTRADICTED (passages differ): "**Private-sector use.** The ban applies only to law enforcement, not to private operators."
- bot-cit-098 [chatbot] gold SUPPORTED, audit PARTIAL (passages differ): "**Real-time remote biometric identification by law enforcement.** The Commission lists real-time remote biometric identi"
- bot-cit-119 [chatbot] gold SUPPORTED, audit PARTIAL (passages differ): "Private deployments are high-risk under Annex III, point 1(a), if they meet the remote-identification definition."
- bot-cit-120 [chatbot] gold SUPPORTED, audit PARTIAL (passages differ): "**Next target:** The government says India is poised to displace Germany from third place in the next two-and-a-half to "
- sa-cit-050 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "The dispute hinges on source definition, on measurement method and on where the mouth is placed."
- sa-cit-065 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "A space camera with a zoom lens would spot the Houston airport and major highways before it spotted the wall."
- sa-cit-006 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "The maximum fine is €35 million or 7% of worldwide annual turnover."
- sa-cit-012 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "It is classed as high-risk under Annex III."
- sa-cit-018 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "It faces other constraints, including Annex III and GDPR."
- sa-cit-031 [single_agent] gold SUPPORTED, audit UNSUPPORTED (passages differ): "Article 5(1)(h) prohibits using real-time remote biometric identification in publicly accessible spaces for law enforcem"
- sa-cit-085 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "Coral cover was at a record high before the event, which cushioned the impact."
- sa-cit-087 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "Over 80% of Vietnam's output is still exported raw."
- sa-cit-013 [single_agent] gold SUPPORTED, audit UNSUPPORTED (passages differ): "The SportsAdda compilation lists 48 trophies for Messi: 35 at Barcelona, 6 with Argentina, 3 at PSG and 4 at Inter Miami"
- sa-cit-032 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "A later compilation puts him at 48."
- sa-cit-048 [single_agent] gold SUPPORTED, audit UNSUPPORTED (passages differ): "Alves is given 43 in one source and 44 in the other."
- sa-cit-052 [single_agent] gold SUPPORTED, audit CONTRADICTED (passages differ): "It is ahead of Avengers: Endgame at about $2.8 billion, according to Box Office Mojo figures cited by Statista."
- sa-cit-054 [single_agent] gold UNSUPPORTED, audit SUPPORTED (passages differ): "In the inflation-adjusted ranking, which Statista says is only available for the North American box office, Avatar is 15"

</details>

<details><summary><b>full cited pages (D8 judge)</b> (50)</summary>

- cit-003 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The AIMS Long-Term Monitoring Program 2025-26 annual summary report, released 11 August 2026, found early signs of recov"
- cit-006 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The AIMS Long-Term Monitoring Program 2025-26 annual report, reported in August 2026, surveyed 121 reefs across the Nort"
- cit-007 [pipeline] gold PARTIAL, audit SUPPORTED (passages differ): "Southern cover dipped from 26.9% to 26.4%, within the margin of error, and remains below the long-term average of 29.3%."
- cit-009 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "On 21 June 2021 UNESCO recommended listing the Great Barrier Reef as 'in danger', citing climate change as the most seri"
- cit-013 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The Great Barrier Reef Marine Park Authority attributed the 2020 mass bleaching, the reef's third in five years, to prol"
- cit-019 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "In July 2026 a draft UNESCO World Heritage Committee decision again left the Great Barrier Reef off the 'in danger' list"
- cit-025 [pipeline] gold PARTIAL, audit SUPPORTED (passages differ): "Mortality began at lower heat stress than the earlier guideline of more than 8 DHW."
- cit-027 [pipeline] gold PARTIAL, audit SUPPORTED (passages differ): "Central cover rose from 28.6% to 31.6%, a relative increase of 10.2%; AIMS said the rise was within the margin of error,"
- cit-038 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "On 23 July 2021 the UNESCO World Heritage Committee decided not to place the Great Barrier Reef on the 'in danger' list."
- cit-046 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "These figures cover all coffee products, including roasted and instant."
- cit-049 [pipeline] gold UNSUPPORTED, audit SUPPORTED (passages differ): "One source says the original Avatar remains the highest-grossing film in history with about $2.9 billion worldwide, whil"
- cit-055 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "On that list, Avengers: Endgame ranks second with about $2,799,439,100, roughly $124 million behind Avatar."
- cit-059 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Avatar's China reissue began on Friday, March 12, 2021. Disney announced on March 13, 2021 that Avatar had retaken the a"
- cit-061 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Box Office Mojo lists Avatar (2009) with a lifetime worldwide gross of $2,923,710,708, which includes re-releases. This "
- cit-062 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The current Wikipedia 'List of highest-grossing films' says the order is different. It puts Avengers: Endgame first on t"
- cit-063 [pipeline] gold PARTIAL, audit SUPPORTED (passages differ): "Before the China reissue, Endgame led Avatar by about $7.82 million. After the reissue's first two days, which added an "
- cit-064 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Man of Many (Nov 2025) ranks Avatar (2009) first in worldwide gross at $2,923,710,708."
- cit-069 [pipeline] gold PARTIAL, audit SUPPORTED (passages differ): "The 22bet article says totals can differ between databases depending on how national super cups are classified. It says "
- cit-070 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Lionel Messi won his 46th career trophy by clinching the 2024 Supporters' Shield with Inter Miami, according to his offi"
- cit-072 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Its broad method counts every senior team trophy, including super cups, Olympic gold and the U-20 World Cup, giving Mess"
- cit-078 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Article 5(5) lets a Member State decide whether to fully or partially authorise law-enforcement real-time remote biometr"
- cit-086 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The Indian government claims India is 'poised to displace Germany from the third rank' with a projected GDP of $7.3 tril"
- cit-094 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "A December 2023 Cabinet Office estimate said Japan's nominal GDP would top 600 trillion yen in fiscal 2024 for the first"
- cit-133 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Japan's is about $59,712 by IMF (2026) and about $55,422 by World Bank (2024/25), both in international dollars, roughly"
- cit-093 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "In June 2007, Brazilian scientists reported that the Amazon River is longer than the Nile. They said it is about 6,800 k"
- cit-100 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "National Geographic's 2007 article says the 20th-century consensus gave the title of longest river to the Nile, and that"
- cit-127 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "In France the EV is 76% lower and on the EU average 62% lower."
- cit-131 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "A 2022 European multi-university study of 790 vehicle variants (Buberger et al., Renewable and Sustainable Energy Review"
- bot-cit-003 [chatbot] gold PARTIAL, audit SUPPORTED (passages differ): "Vietnam shipped 28.5 million bags (19.5%)."
- bot-cit-004 [chatbot] gold UNSUPPORTED, audit SUPPORTED (passages differ): "By volume, Brazil exported 37.9 million bags of coffee in 2025/26 (2.27 million tonnes), 26% of world trade."
- bot-cit-009 [chatbot] gold PARTIAL, audit SUPPORTED (passages differ): "Reef managers are preparing for a strong El Niño, with the bleaching risk highest from January to March."
- bot-cit-028 [chatbot] gold SUPPORTED, audit UNSUPPORTED (passages differ): "Another source's 48 includes the Under-20 World Cup and Olympic gold with Argentina."
- bot-cit-029 [chatbot] gold SUPPORTED, audit UNSUPPORTED (passages differ): "One source says Messi has more trophies than Ronaldo (48 to 36) and more Ballons d'Or (8 to 5)."
- bot-cit-034 [chatbot] gold UNSUPPORTED, audit SUPPORTED (passages differ): "Sports Illustrated says 48 trophies."
- bot-cit-090 [chatbot] gold SUPPORTED, audit PARTIAL (passages differ): "In 2007, Brazilian scientists claimed to have traced the Amazon's source to a snow-capped mountain in southern Peru."
- bot-cit-088 [chatbot] gold UNSUPPORTED, audit SUPPORTED (passages differ): "**EVs start with a "carbon debt."** One study found that during the first two years of operation, EVs produce 30% higher"
- bot-cit-097 [chatbot] gold SUPPORTED, audit CONTRADICTED (passages differ): "**Private-sector use.** The ban applies only to law enforcement, not to private operators."
- sa-cit-060 [single_agent] gold SUPPORTED, audit UNSUPPORTED (passages differ): "It said India had surpassed Japan and could displace Germany as third within two and a half to three years, with project"
- sa-cit-069 [single_agent] gold SUPPORTED, audit UNSUPPORTED (passages differ): "The IMF was reported as suggesting the crossover would come in 2026."
- sa-cit-073 [single_agent] gold SUPPORTED, audit UNSUPPORTED (passages differ): "Official confirmation depends on final data due in 2026."
- sa-cit-086 [single_agent] gold SUPPORTED, audit UNSUPPORTED (passages differ): "India is also struggling to create well-paid jobs for young graduates."
- sa-cit-065 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "A space camera with a zoom lens would spot the Houston airport and major highways before it spotted the wall."
- sa-cit-006 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "The maximum fine is €35 million or 7% of worldwide annual turnover."
- sa-cit-012 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "It is classed as high-risk under Annex III."
- sa-cit-018 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "It faces other constraints, including Annex III and GDPR."
- sa-cit-064 [single_agent] gold SUPPORTED, audit UNSUPPORTED (passages differ): "That ban has three narrow exceptions and has applied since 2 February 2025."
- sa-cit-019 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "It also credits him with Argentina's honours: the 2005 U-20 World Cup, 2008 Olympic gold, Copa América 2021 and 2024, th"
- sa-cit-032 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "A later compilation puts him at 48."
- sa-cit-052 [single_agent] gold SUPPORTED, audit CONTRADICTED (passages differ): "It is ahead of Avengers: Endgame at about $2.8 billion, according to Box Office Mojo figures cited by Statista."
- sa-cit-054 [single_agent] gold UNSUPPORTED, audit SUPPORTED (passages differ): "In the inflation-adjusted ranking, which Statista says is only available for the North American box office, Avatar is 15"

</details>

