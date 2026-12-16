# Audit replay, 2026-12-16

360 hand-labelled cited sentences, audit model `claude-haiku-4-5-20251001`. Gold is the human label; *flagged* means any label other than SUPPORTED.

| config | exact agreement | supported-vs-not agreement | false flags (gold SUPPORTED) | bad citations caught | cost |
|---|---|---|---|---|---|
| hybrid + MiniLM (before) | 0.783 | 0.786 | 63 | 8 / 22 | $0.38 |
| bm25 (now) | 0.786 | 0.792 | 61 | 8 / 22 | $0.38 |

## Supported-vs-not agreement per source

| config | chatbot (n=122) | pipeline (n=150) | single_agent (n=88) |
|---|---|---|---|
| hybrid + MiniLM (before) | 0.893 | 0.680 | 0.818 |
| bm25 (now) | 0.869 | 0.693 | 0.852 |

## Is the difference more than noise?

- Passages identical in both configs: 144 sentences, label changed on 15 (10.4%). Retrieval can't explain these; it's the model's variance.
- Passages differ: 216 sentences, label changed on 35 (16.2%).

Label changes where passages differ (before → now, human label):

- SUPPORTED → PARTIAL (gold SUPPORTED): 11
- PARTIAL → SUPPORTED (gold SUPPORTED): 9
- UNSUPPORTED → SUPPORTED (gold SUPPORTED): 4
- SUPPORTED → UNSUPPORTED (gold SUPPORTED): 3
- UNSUPPORTED → PARTIAL (gold SUPPORTED): 2
- PARTIAL → CONTRADICTED (gold SUPPORTED): 2
- CONTRADICTED → PARTIAL (gold SUPPORTED): 1
- PARTIAL → SUPPORTED (gold PARTIAL): 1
- PARTIAL → UNSUPPORTED (gold SUPPORTED): 1
- SUPPORTED → PARTIAL (gold UNSUPPORTED): 1

## Rows where a config disagrees with the human label

<details><summary><b>hybrid + MiniLM (before)</b> (77)</summary>

- cit-007 [pipeline] gold PARTIAL, audit SUPPORTED: "Southern cover dipped from 26.9% to 26.4%, within the margin of error, and remains below the long-term average of 29.3%."
- cit-009 [pipeline] gold SUPPORTED, audit CONTRADICTED (passages differ): "On 21 June 2021 UNESCO recommended listing the Great Barrier Reef as 'in danger', citing climate change as the most seri"
- cit-013 [pipeline] gold SUPPORTED, audit UNSUPPORTED (passages differ): "The Great Barrier Reef Marine Park Authority attributed the 2020 mass bleaching, the reef's third in five years, to prol"
- cit-017 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "A March 2017 Nature paper showed that huge sections of an 800-kilometre stretch of the northern reef died in 2016 from h"
- cit-018 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "After Sussan Ley's 8-day lobbying trip to Europe, where she met representatives of 18 countries, the 21-country World He"
- cit-019 [pipeline] gold SUPPORTED, audit PARTIAL: "In July 2026 a draft UNESCO World Heritage Committee decision again left the Great Barrier Reef off the 'in danger' list"
- cit-023 [pipeline] gold SUPPORTED, audit PARTIAL: "It said Australia was working to address impacts including climate change, water quality, sustainable fisheries manageme"
- cit-025 [pipeline] gold PARTIAL, audit SUPPORTED: "Mortality began at lower heat stress than the earlier guideline of more than 8 DHW."
- cit-032 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Of the 121 reefs surveyed, 28% showed an increase in hard coral cover, 56% showed no net change and 16% declined. AIMS L"
- cit-038 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "On 23 July 2021 the UNESCO World Heritage Committee decided not to place the Great Barrier Reef on the 'in danger' list."
- cit-040 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Robusta makes up about 97% of Vietnam's coffee output, and Arabica is only about 3% of national output."
- cit-041 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The VICOFA chairman wrote that by the early 2000s Vietnam had become the world's second-largest producer and exporter of"
- cit-043 [pipeline] gold SUPPORTED, audit UNSUPPORTED (passages differ): "In the same ICO 2023-24 data, Vietnam ranked second by volume with 28,600,300 bags (about 1.72 million tonnes). Colombia"
- cit-046 [pipeline] gold SUPPORTED, audit PARTIAL: "These figures cover all coffee products, including roasted and instant."
- cit-047 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Vietnam's rise to become the world's second-largest coffee producer began in 1994. Coffee-Consulate links this partly to"
- cit-049 [pipeline] gold UNSUPPORTED, audit SUPPORTED (passages differ): "One source says the original Avatar remains the highest-grossing film in history with about $2.9 billion worldwide, whil"
- cit-055 [pipeline] gold SUPPORTED, audit UNSUPPORTED (passages differ): "On that list, Avengers: Endgame ranks second with about $2,799,439,100, roughly $124 million behind Avatar."
- cit-056 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Wikipedia's list of highest-grossing films likewise describes Endgame as the highest-grossing film on the nominal earnin"
- cit-059 [pipeline] gold SUPPORTED, audit PARTIAL: "Avatar's China reissue began on Friday, March 12, 2021. Disney announced on March 13, 2021 that Avatar had retaken the a"
- cit-060 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Man of Many ranks Avatar: The Way of Water (2022) third at $2,334,484,620. That is about $589 million behind Avatar, by "
- cit-062 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The current Wikipedia 'List of highest-grossing films' says the order is different. It puts Avengers: Endgame first on t"
- cit-063 [pipeline] gold PARTIAL, audit SUPPORTED (passages differ): "Before the China reissue, Endgame led Avatar by about $7.82 million. After the reissue's first two days, which added an "
- cit-072 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Its broad method counts every senior team trophy, including super cups, Olympic gold and the U-20 World Cup, giving Mess"
- cit-075 [pipeline] gold SUPPORTED, audit UNSUPPORTED (passages differ): "Article 5(1) of the AI Act states that the law-enforcement real-time biometric identification ban is without prejudice t"
- cit-078 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Article 5(5) lets a Member State decide whether to fully or partially authorise law-enforcement real-time remote biometr"
- cit-079 [pipeline] gold SUPPORTED, audit UNSUPPORTED: "Under Article 5(3), each use must have prior authorisation from a judicial authority or an independent administrative au"
- cit-087 [pipeline] gold SUPPORTED, audit UNSUPPORTED (passages differ): "Article 5(1)(h) prohibits the use of 'real-time' remote biometric identification systems in publicly accessible spaces f"
- cit-111 [pipeline] gold SUPPORTED, audit PARTIAL: "Annex III point 1(a) classifies remote biometric identification systems as high-risk, except for 1-to-1 verification sys"
- cit-115 [pipeline] gold SUPPORTED, audit UNSUPPORTED (passages differ): "This applies to a criminal investigation, a prosecution or the execution of a criminal penalty."
- cit-145 [pipeline] gold SUPPORTED, audit UNSUPPORTED: "It must comply with safeguards in the national law authorising it, including temporal, geographic and personal limitatio"
- cit-074 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "It is built of materials that look very similar to the neighbouring terrain, so together with its narrow width it is not"
- cit-080 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Builders used local resources: stone in mountainous areas and rammed earth on the plains. Early walls were made mostly o"
- cit-114 [pipeline] gold SUPPORTED, audit PARTIAL: "At 400 km altitude, the human eye's resolution of about one arcminute corresponds to roughly 100–116 m on the ground. Th"
- cit-076 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The IMF's April 2025 World Economic Outlook was released on April 22, 2025. Alt News found that it does not state India "
- cit-077 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The October 2025 outlook projects India ahead in 2026, and the Indian Express report on the April 2026 outlook says the "
- cit-104 [pipeline] gold PARTIAL, audit SUPPORTED: "On 24 May 2025, after the 10th NITI Aayog Governing Council Meeting, NITI Aayog CEO B.V.R. Subrahmanyam said at a press "
- cit-123 [pipeline] gold UNSUPPORTED, audit SUPPORTED: "Financial Express, published May 25, 2025, reported that Subrahmanyam said at the press conference of the 10th NITI Aayo"
- cit-129 [pipeline] gold SUPPORTED, audit UNSUPPORTED (passages differ): "The October 2025 outlook projects India's GDP in 2028-29 at $5.462 trillion and Japan's in 2028 at $4.821 trillion, and "
- cit-133 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Japan's is about $59,712 by IMF (2026) and about $55,422 by World Bank (2024/25), both in international dollars, roughly"
- cit-081 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Amazon source dispute: candidate headwaters include the Apurímac, the Mantaro and the Marañón. One route follows Peru's "
- cit-099 [pipeline] gold SUPPORTED, audit UNSUPPORTED: "In June 2007, Brazilian scientists claimed the Amazon is the world's longest river, putting it at 6,800 km versus 6,695 "
- cit-100 [pipeline] gold SUPPORTED, audit UNSUPPORTED (passages differ): "National Geographic's 2007 article says the 20th-century consensus gave the title of longest river to the Nile, and that"
- cit-116 [pipeline] gold SUPPORTED, audit UNSUPPORTED (passages differ): "The southernmost source of the Nile is in Burundi, at one of the heads of the Ruvyironza River, which feeds into the Kag"
- cit-126 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "For nearly a century the Apurímac headwaters on Nevado Mismi were considered the Amazon basin's most distant source. A 2"
- cit-098 [pipeline] gold UNSUPPORTED, audit SUPPORTED (passages differ): "A 2025 ICCT update for Europe found battery electric cars sold today produce 73% less life-cycle GHG emissions than gaso"
- cit-109 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Greenenergy.net estimates that oil extraction and refining add roughly 15–25% on top of petrol tailpipe emissions, and t"
- cit-131 [pipeline] gold SUPPORTED, audit PARTIAL: "A 2022 European multi-university study of 790 vehicle variants (Buberger et al., Renewable and Sustainable Energy Review"
- cit-142 [pipeline] gold SUPPORTED, audit UNSUPPORTED (passages differ): "The same study found EVs are already less emission-intensive than fossil alternatives in 53 of 59 world regions, includi"
- bot-cit-003 [chatbot] gold PARTIAL, audit SUPPORTED (passages differ): "Vietnam shipped 28.5 million bags (19.5%)."
- bot-cit-004 [chatbot] gold UNSUPPORTED, audit SUPPORTED: "By volume, Brazil exported 37.9 million bags of coffee in 2025/26 (2.27 million tonnes), 26% of world trade."
- bot-cit-006 [chatbot] gold SUPPORTED, audit UNSUPPORTED (passages differ): "By value, Brazil sold coffee worth about US$14.9 billion in 2025-26, which is 20.8 percent of the US$71.8 billion world "
- bot-cit-018 [chatbot] gold SUPPORTED, audit UNSUPPORTED (passages differ): "Vietnam ranked second with US$6.04 billion, followed by Colombia at US$5.96 billion."
- bot-cit-028 [chatbot] gold SUPPORTED, audit UNSUPPORTED (passages differ): "Another source's 48 includes the Under-20 World Cup and Olympic gold with Argentina."
- bot-cit-029 [chatbot] gold SUPPORTED, audit PARTIAL (passages differ): "One source says Messi has more trophies than Ronaldo (48 to 36) and more Ballons d'Or (8 to 5)."
- bot-cit-031 [chatbot] gold UNSUPPORTED, audit SUPPORTED (passages differ): "Yahoo gives a different date: it says his latest Copa América win overtook Alves and put him on 45 titles."
- bot-cit-034 [chatbot] gold UNSUPPORTED, audit SUPPORTED (passages differ): "Sports Illustrated says 48 trophies."
- bot-cit-047 [chatbot] gold SUPPORTED, audit CONTRADICTED (passages differ): "His 2022 World Cup win, with Argentina beating France on penalties, is the most celebrated of them."
- bot-cit-063 [chatbot] gold CONTRADICTED, audit SUPPORTED: "He did so with a telephoto lens."
- bot-cit-088 [chatbot] gold UNSUPPORTED, audit SUPPORTED: "**EVs start with a "carbon debt."** One study found that during the first two years of operation, EVs produce 30% higher"
- bot-cit-097 [chatbot] gold SUPPORTED, audit PARTIAL (passages differ): "**Private-sector use.** The ban applies only to law enforcement, not to private operators."
- bot-cit-098 [chatbot] gold SUPPORTED, audit UNSUPPORTED (passages differ): "**Real-time remote biometric identification by law enforcement.** The Commission lists real-time remote biometric identi"
- sa-cit-030 [single_agent] gold SUPPORTED, audit PARTIAL: "That figure was measured in 2009 along the river's centerline using satellite imagery."
- sa-cit-050 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "The dispute hinges on source definition, on measurement method and on where the mouth is placed."
- sa-cit-022 [single_agent] gold SUPPORTED, audit PARTIAL: "Chris Hadfield, Buzz Aldrin and Yang Liwei have all said the wall can't be seen with the naked eye."
- sa-cit-051 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "William Stukeley made a version of it in 1754, and Henry Norman repeated it in 1895."
- sa-cit-029 [single_agent] gold SUPPORTED, audit UNSUPPORTED: "There are three exceptions:"
- sa-cit-035 [single_agent] gold SUPPORTED, audit PARTIAL: "It also needs a fundamental rights impact assessment, registration in the EU database, and notification to the market su"
- sa-cit-041 [single_agent] gold SUPPORTED, audit PARTIAL: "Those that do enable them must pass national legislation."
- sa-cit-048 [single_agent] gold SUPPORTED, audit UNSUPPORTED (passages differ): "Alves is given 43 in one source and 44 in the other."
- sa-cit-077 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "It puts Alves second on 43 and Hossam Ashour third on 39, all won at Al Ahly."
- sa-cit-080 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "A July 2024 report puts him at 45, ahead of Dani Alves."
- sa-cit-084 [single_agent] gold SUPPORTED, audit PARTIAL: "Argentina's win over Colombia in the 2024 Copa América final gave Messi his 45th professional trophy."
- sa-cit-038 [single_agent] gold SUPPORTED, audit PARTIAL: "In Europe the reduction is roughly 66–69%, in the US 60–68%, and in China 37–45%."
- sa-cit-061 [single_agent] gold SUPPORTED, audit PARTIAL: "In its scenario with a 100% clean grid and recycled battery materials, the reduction reaches up to 92%."
- sa-cit-081 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "The Great Plains Institute says battery production emissions can be offset within the first few years of EV use."
- sa-cit-052 [single_agent] gold SUPPORTED, audit PARTIAL: "It is ahead of Avengers: Endgame at about $2.8 billion, according to Box Office Mojo figures cited by Statista."
- sa-cit-054 [single_agent] gold UNSUPPORTED, audit SUPPORTED: "In the inflation-adjusted ranking, which Statista says is only available for the North American box office, Avatar is 15"

</details>

<details><summary><b>bm25 (now)</b> (75)</summary>

- cit-007 [pipeline] gold PARTIAL, audit SUPPORTED: "Southern cover dipped from 26.9% to 26.4%, within the margin of error, and remains below the long-term average of 29.3%."
- cit-009 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "On 21 June 2021 UNESCO recommended listing the Great Barrier Reef as 'in danger', citing climate change as the most seri"
- cit-013 [pipeline] gold SUPPORTED, audit UNSUPPORTED (passages differ): "The Great Barrier Reef Marine Park Authority attributed the 2020 mass bleaching, the reef's third in five years, to prol"
- cit-017 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "A March 2017 Nature paper showed that huge sections of an 800-kilometre stretch of the northern reef died in 2016 from h"
- cit-018 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "After Sussan Ley's 8-day lobbying trip to Europe, where she met representatives of 18 countries, the 21-country World He"
- cit-019 [pipeline] gold SUPPORTED, audit PARTIAL: "In July 2026 a draft UNESCO World Heritage Committee decision again left the Great Barrier Reef off the 'in danger' list"
- cit-025 [pipeline] gold PARTIAL, audit SUPPORTED: "Mortality began at lower heat stress than the earlier guideline of more than 8 DHW."
- cit-027 [pipeline] gold PARTIAL, audit SUPPORTED (passages differ): "Central cover rose from 28.6% to 31.6%, a relative increase of 10.2%; AIMS said the rise was within the margin of error,"
- cit-031 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "AIMS chief executive Selina Stead said AIMS findings strongly demonstrate that ocean warming due to climate change is ca"
- cit-032 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Of the 121 reefs surveyed, 28% showed an increase in hard coral cover, 56% showed no net change and 16% declined. AIMS L"
- cit-038 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "On 23 July 2021 the UNESCO World Heritage Committee decided not to place the Great Barrier Reef on the 'in danger' list."
- cit-040 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Robusta makes up about 97% of Vietnam's coffee output, and Arabica is only about 3% of national output."
- cit-041 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The VICOFA chairman wrote that by the early 2000s Vietnam had become the world's second-largest producer and exporter of"
- cit-043 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "In the same ICO 2023-24 data, Vietnam ranked second by volume with 28,600,300 bags (about 1.72 million tonnes). Colombia"
- cit-045 [pipeline] gold SUPPORTED, audit UNSUPPORTED (passages differ): "Brazil's coffee exports (HS 0901) were US$14.9 billion in 2025, up 31.2% on 2024, according to TradeInt. Brazil ranks fi"
- cit-047 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Vietnam's rise to become the world's second-largest coffee producer began in 1994. Coffee-Consulate links this partly to"
- cit-049 [pipeline] gold UNSUPPORTED, audit SUPPORTED (passages differ): "One source says the original Avatar remains the highest-grossing film in history with about $2.9 billion worldwide, whil"
- cit-055 [pipeline] gold SUPPORTED, audit UNSUPPORTED (passages differ): "On that list, Avengers: Endgame ranks second with about $2,799,439,100, roughly $124 million behind Avatar."
- cit-056 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Wikipedia's list of highest-grossing films likewise describes Endgame as the highest-grossing film on the nominal earnin"
- cit-059 [pipeline] gold SUPPORTED, audit PARTIAL: "Avatar's China reissue began on Friday, March 12, 2021. Disney announced on March 13, 2021 that Avatar had retaken the a"
- cit-062 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The current Wikipedia 'List of highest-grossing films' says the order is different. It puts Avengers: Endgame first on t"
- cit-063 [pipeline] gold PARTIAL, audit SUPPORTED (passages differ): "Before the China reissue, Endgame led Avatar by about $7.82 million. After the reissue's first two days, which added an "
- cit-070 [pipeline] gold SUPPORTED, audit PARTIAL: "Lionel Messi won his 46th career trophy by clinching the 2024 Supporters' Shield with Inter Miami, according to his offi"
- cit-072 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Its broad method counts every senior team trophy, including super cups, Olympic gold and the U-20 World Cup, giving Mess"
- cit-075 [pipeline] gold SUPPORTED, audit UNSUPPORTED (passages differ): "Article 5(1) of the AI Act states that the law-enforcement real-time biometric identification ban is without prejudice t"
- cit-078 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Article 5(5) lets a Member State decide whether to fully or partially authorise law-enforcement real-time remote biometr"
- cit-079 [pipeline] gold SUPPORTED, audit UNSUPPORTED: "Under Article 5(3), each use must have prior authorisation from a judicial authority or an independent administrative au"
- cit-084 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Under Article 5(2), use under an exception requires a fundamental rights impact assessment (Article 27) and registration"
- cit-103 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Localising or identifying a suspect of an Annex II offence punishable by a custodial sentence of at least four years."
- cit-145 [pipeline] gold SUPPORTED, audit UNSUPPORTED: "It must comply with safeguards in the national law authorising it, including temporal, geographic and personal limitatio"
- cit-114 [pipeline] gold SUPPORTED, audit UNSUPPORTED: "At 400 km altitude, the human eye's resolution of about one arcminute corresponds to roughly 100–116 m on the ground. Th"
- cit-077 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The October 2025 outlook projects India ahead in 2026, and the Indian Express report on the April 2026 outlook says the "
- cit-094 [pipeline] gold SUPPORTED, audit PARTIAL: "A December 2023 Cabinet Office estimate said Japan's nominal GDP would top 600 trillion yen in fiscal 2024 for the first"
- cit-104 [pipeline] gold PARTIAL, audit SUPPORTED: "On 24 May 2025, after the 10th NITI Aayog Governing Council Meeting, NITI Aayog CEO B.V.R. Subrahmanyam said at a press "
- cit-123 [pipeline] gold UNSUPPORTED, audit SUPPORTED: "Financial Express, published May 25, 2025, reported that Subrahmanyam said at the press conference of the 10th NITI Aayo"
- cit-133 [pipeline] gold SUPPORTED, audit CONTRADICTED (passages differ): "Japan's is about $59,712 by IMF (2026) and about $55,422 by World Bank (2024/25), both in international dollars, roughly"
- cit-081 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Amazon source dispute: candidate headwaters include the Apurímac, the Mantaro and the Marañón. One route follows Peru's "
- cit-096 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "The USGS takes its world river lengths from The Water Encyclopedia: Hydrologic Data and Internet Resources (3rd ed., 200"
- cit-099 [pipeline] gold SUPPORTED, audit UNSUPPORTED: "In June 2007, Brazilian scientists claimed the Amazon is the world's longest river, putting it at 6,800 km versus 6,695 "
- cit-100 [pipeline] gold SUPPORTED, audit UNSUPPORTED (passages differ): "National Geographic's 2007 article says the 20th-century consensus gave the title of longest river to the Nile, and that"
- cit-116 [pipeline] gold SUPPORTED, audit UNSUPPORTED (passages differ): "The southernmost source of the Nile is in Burundi, at one of the heads of the Ruvyironza River, which feeds into the Kag"
- cit-098 [pipeline] gold UNSUPPORTED, audit SUPPORTED (passages differ): "A 2025 ICCT update for Europe found battery electric cars sold today produce 73% less life-cycle GHG emissions than gaso"
- cit-109 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "Greenenergy.net estimates that oil extraction and refining add roughly 15–25% on top of petrol tailpipe emissions, and t"
- cit-124 [pipeline] gold SUPPORTED, audit UNSUPPORTED (passages differ): "The ICCT's 2025 comparison of medium-size EU cars gives lifecycle emissions of 63 gCO2e/km for an electric car and 235 g"
- cit-135 [pipeline] gold SUPPORTED, audit PARTIAL: "ADEME estimates that a small electric city car emits about 8 tCO2e to manufacture, of which 3.6 tCO2e comes from the bat"
- cit-144 [pipeline] gold SUPPORTED, audit PARTIAL (passages differ): "It is about 24,000 km in Germany (330 g) and about 39,000 km in Poland (589 g)."
- bot-cit-003 [chatbot] gold PARTIAL, audit SUPPORTED (passages differ): "Vietnam shipped 28.5 million bags (19.5%)."
- bot-cit-004 [chatbot] gold UNSUPPORTED, audit SUPPORTED: "By volume, Brazil exported 37.9 million bags of coffee in 2025/26 (2.27 million tonnes), 26% of world trade."
- bot-cit-006 [chatbot] gold SUPPORTED, audit PARTIAL (passages differ): "By value, Brazil sold coffee worth about US$14.9 billion in 2025-26, which is 20.8 percent of the US$71.8 billion world "
- bot-cit-018 [chatbot] gold SUPPORTED, audit UNSUPPORTED (passages differ): "Vietnam ranked second with US$6.04 billion, followed by Colombia at US$5.96 billion."
- bot-cit-028 [chatbot] gold SUPPORTED, audit UNSUPPORTED (passages differ): "Another source's 48 includes the Under-20 World Cup and Olympic gold with Argentina."
- bot-cit-029 [chatbot] gold SUPPORTED, audit UNSUPPORTED (passages differ): "One source says Messi has more trophies than Ronaldo (48 to 36) and more Ballons d'Or (8 to 5)."
- bot-cit-034 [chatbot] gold UNSUPPORTED, audit SUPPORTED (passages differ): "Sports Illustrated says 48 trophies."
- bot-cit-047 [chatbot] gold SUPPORTED, audit CONTRADICTED (passages differ): "His 2022 World Cup win, with Argentina beating France on penalties, is the most celebrated of them."
- bot-cit-090 [chatbot] gold SUPPORTED, audit PARTIAL (passages differ): "In 2007, Brazilian scientists claimed to have traced the Amazon's source to a snow-capped mountain in southern Peru."
- bot-cit-063 [chatbot] gold CONTRADICTED, audit SUPPORTED: "He did so with a telephoto lens."
- bot-cit-088 [chatbot] gold UNSUPPORTED, audit SUPPORTED: "**EVs start with a "carbon debt."** One study found that during the first two years of operation, EVs produce 30% higher"
- bot-cit-062 [chatbot] gold SUPPORTED, audit PARTIAL: "Member States can introduce these exceptions by law, and use must be notified to the market surveillance authority and t"
- bot-cit-072 [chatbot] gold SUPPORTED, audit PARTIAL: "The 2026 Digital Omnibus (Regulation (EU) 2026/1744) deferred high-risk obligations for stand-alone Annex III systems to"
- bot-cit-097 [chatbot] gold SUPPORTED, audit CONTRADICTED (passages differ): "**Private-sector use.** The ban applies only to law enforcement, not to private operators."
- bot-cit-098 [chatbot] gold SUPPORTED, audit UNSUPPORTED (passages differ): "**Real-time remote biometric identification by law enforcement.** The Commission lists real-time remote biometric identi"
- bot-cit-120 [chatbot] gold SUPPORTED, audit PARTIAL (passages differ): "**Next target:** The government says India is poised to displace Germany from third place in the next two-and-a-half to "
- sa-cit-050 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "The dispute hinges on source definition, on measurement method and on where the mouth is placed."
- sa-cit-060 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "It said India had surpassed Japan and could displace Germany as third within two and a half to three years, with project"
- sa-cit-022 [single_agent] gold SUPPORTED, audit PARTIAL: "Chris Hadfield, Buzz Aldrin and Yang Liwei have all said the wall can't be seen with the naked eye."
- sa-cit-025 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "WorldAtlas says Ed Lu and Eugene Cernan reported the wall is visible from the lower parts of low Earth orbit."
- sa-cit-012 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "It is classed as high-risk under Annex III."
- sa-cit-029 [single_agent] gold SUPPORTED, audit UNSUPPORTED: "There are three exceptions:"
- sa-cit-035 [single_agent] gold SUPPORTED, audit PARTIAL: "It also needs a fundamental rights impact assessment, registration in the EU database, and notification to the market su"
- sa-cit-041 [single_agent] gold SUPPORTED, audit PARTIAL: "Those that do enable them must pass national legislation."
- sa-cit-057 [single_agent] gold SUPPORTED, audit PARTIAL (passages differ): "The other covers emotion inference in workplaces and education, with medical and safety exceptions."
- sa-cit-032 [single_agent] gold SUPPORTED, audit UNSUPPORTED (passages differ): "A later compilation puts him at 48."
- sa-cit-048 [single_agent] gold SUPPORTED, audit UNSUPPORTED (passages differ): "Alves is given 43 in one source and 44 in the other."
- sa-cit-052 [single_agent] gold SUPPORTED, audit CONTRADICTED: "It is ahead of Avengers: Endgame at about $2.8 billion, according to Box Office Mojo figures cited by Statista."
- sa-cit-054 [single_agent] gold UNSUPPORTED, audit SUPPORTED: "In the inflation-adjusted ranking, which Statista says is only available for the North American box office, Avatar is 15"

</details>

