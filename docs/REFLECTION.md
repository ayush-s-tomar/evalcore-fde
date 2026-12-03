# Research and reflection

## One concept that shaped the approach
Evaluation as a decision with stated uncertainty, not a single number. Papers and practice on LLM-as-a-judge show the judge itself can be biased or wrong; I hit that myself in an earlier project, where my judge marked correct answers as wrong. So scores here come from code, every interval is a seeded bootstrap, and a check abstains (not applicable, with a reason) instead of guessing. A flag says when an interval crosses a threshold, so a pass on a small sample is labelled as low confidence rather than presented as solid.

## One thing I deliberately did not build
An LLM judge for answer quality in the RAG option. It would give a richer "is the answer faithful" score, but it adds a second model whose own errors would need pinning and evaluating. With 72 hours, I chose measurable retrieval metrics, refusal behaviour and exact checks in code over a judge I could not fully validate.

## One improvement with more time
Persistent storage and background runs, so any reviewer can trigger and watch a full evaluation on the live site, plus a larger corpus with chunk-level gold labels and a real model comparison. I would also wire the exit code into a CI job so a failing certification blocks a release automatically.
