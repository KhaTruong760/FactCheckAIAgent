# Retrieval eval, 2026-11-24

20 queries over 16 chunks (`evals/datasets/retrieval`). Embedder `BAAI/bge-small-en-v1.5`, reranker `Xenova/ms-marco-MiniLM-L-12-v2`.

| config | recall@1 | recall@5 | MRR@10 | p50 latency |
|---|---|---|---|---|
| bm25 | 0.75 | 0.95 | 0.829 | 0 ms |
| dense | 0.75 | 1.00 | 0.863 | 4 ms |
| hybrid | 0.80 | 0.95 | 0.875 | 4 ms |
| bm25 + rerank | 0.85 | 1.00 | 0.925 | 162 ms |
| hybrid + rerank | 0.85 | 1.00 | 0.925 | 358 ms |

## Queries where the top result was wrong

**bm25**
- q01 (RR 0.33) "How tall is the Eiffel Tower today?" -> top: "Eiffel's permit allowed the tower to stand for 20 years, after which ownership would pass ..."
- q02 (RR 0.17) "What was the Eiffel Tower's original height in 1889?" -> top: "The Eiffel Tower is a wrought-iron lattice tower on the Champ de Mars in Paris, France. It..."
- q12 (RR 0.33) "Which animal preys on the coral of the Great Barrier Reef?" -> top: "The Great Barrier Reef is the world's largest coral reef system. It lies in the Coral Sea ..."
- q19 (RR 0.25) "What change to mRNA stopped it from causing inflammation?" -> top: "Rising sea temperatures driven by climate change have caused mass coral bleaching events i..."
- q20 (RR 0.50) "When did the FDA first authorize an mRNA COVID-19 vaccine?" -> top: "The 2023 Nobel Prize in Physiology or Medicine was awarded jointly to Katalin Karikó and D..."

**dense**
- q02 (RR 0.25) "What was the Eiffel Tower's original height in 1889?" -> top: "The Eiffel Tower is a wrought-iron lattice tower on the Champ de Mars in Paris, France. It..."
- q06 (RR 0.50) "Which building overtook the Eiffel Tower as the world's tallest structure?" -> top: "The Eiffel Tower is a wrought-iron lattice tower on the Champ de Mars in Paris, France. It..."
- q12 (RR 0.50) "Which animal preys on the coral of the Great Barrier Reef?" -> top: "The Great Barrier Reef is the world's largest coral reef system. It lies in the Coral Sea ..."
- q18 (RR 0.50) "How much moon rock did the first Moon landing bring back?" -> top: "Apollo 11 launched on a Saturn V rocket from Launch Complex 39A at Kennedy Space Center on..."
- q19 (RR 0.50) "What change to mRNA stopped it from causing inflammation?" -> top: "The 2023 Nobel Prize in Physiology or Medicine was awarded jointly to Katalin Karikó and D..."

**hybrid**
- q02 (RR 0.17) "What was the Eiffel Tower's original height in 1889?" -> top: "The Eiffel Tower is a wrought-iron lattice tower on the Champ de Mars in Paris, France. It..."
- q12 (RR 0.50) "Which animal preys on the coral of the Great Barrier Reef?" -> top: "The Great Barrier Reef is the world's largest coral reef system. It lies in the Coral Sea ..."
- q19 (RR 0.33) "What change to mRNA stopped it from causing inflammation?" -> top: "The 2023 Nobel Prize in Physiology or Medicine was awarded jointly to Katalin Karikó and D..."
- q20 (RR 0.50) "When did the FDA first authorize an mRNA COVID-19 vaccine?" -> top: "The 2023 Nobel Prize in Physiology or Medicine was awarded jointly to Katalin Karikó and D..."

**bm25 + rerank**
- q02 (RR 0.50) "What was the Eiffel Tower's original height in 1889?" -> top: "The Eiffel Tower is a wrought-iron lattice tower on the Champ de Mars in Paris, France. It..."
- q12 (RR 0.50) "Which animal preys on the coral of the Great Barrier Reef?" -> top: "The Great Barrier Reef is the world's largest coral reef system. It lies in the Coral Sea ..."
- q20 (RR 0.50) "When did the FDA first authorize an mRNA COVID-19 vaccine?" -> top: "The 2023 Nobel Prize in Physiology or Medicine was awarded jointly to Katalin Karikó and D..."

**hybrid + rerank**
- q02 (RR 0.50) "What was the Eiffel Tower's original height in 1889?" -> top: "The Eiffel Tower is a wrought-iron lattice tower on the Champ de Mars in Paris, France. It..."
- q12 (RR 0.50) "Which animal preys on the coral of the Great Barrier Reef?" -> top: "The Great Barrier Reef is the world's largest coral reef system. It lies in the Coral Sea ..."
- q20 (RR 0.50) "When did the FDA first authorize an mRNA COVID-19 vaccine?" -> top: "The 2023 Nobel Prize in Physiology or Medicine was awarded jointly to Katalin Karikó and D..."

