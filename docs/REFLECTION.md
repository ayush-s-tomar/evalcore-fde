# Research and reflection

## One concept that shaped the approach
Evaluation as a decision with stated uncertainty, not a single number. Papers and practice on LLM-as-a-judge show the judge itself can be biased or wrong; I hit that myself in an earlier project, where my judge marked correct answers as wrong. So scores here come from code, every interval is a seeded bootstrap, and a check abstains (not applicable, with a reason) instead of guessing. A flag says when an interval crosses a threshold, so a pass on a small sample is labelled as low confidence rather than presented as solid.

## One thing I deliberately did not build
An LLM judge for answer quality in the RAG option. It would give a richer "is the answer faithful" score, but it adds a second model whose own errors would need pinning and evaluating. With 72 hours, I chose measurable retrieval metrics, refusal behaviour and exact checks in code over a judge I could not fully validate.

## One improvement with more time
Persistent storage and background runs, so any reviewer can trigger and watch a full evaluation on the live site, plus a larger corpus with chunk-level gold labels and a real model comparison. I would also wire the exit code into a CI job so a failing certification blocks a release automatically.

## Research notes: evaluate retrieval and generation separately
The RAGAs EACL 2024 demonstration and its metric documentation describe RAG evaluation as multiple questions about retrieved context and generated answers, rather than one blended score. That supports this project's choice to report gold-document retrieval relevance/coverage separately from answer correctness and refusal behavior. It also exposes a deliberate limit: document overlap is not a faithfulness score. With more time I would add reviewed answer/context examples and validate faithfulness measures before using them as certification gates, rather than treating an LLM judge as ground truth.

Sources: [RAGAs: Automated Evaluation of Retrieval Augmented Generation (EACL 2024 system demonstration)](https://aclanthology.org/2024.eacl-demo.16/) and [RAGAs available metrics documentation](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/).
