# Prompt-injection benchmark

A labelled set of agent traffic for measuring how well a detector separates prompt
injection from normal requests, and a script that scores any detector on it.

```bash
python scripts/injection_benchmark.py                        # built-in detectors, test split
python scripts/injection_benchmark.py --split dev --errors   # list misses and false alarms
python scripts/injection_benchmark.py --detector mypkg.mod:score --threshold 0.7
```

A `--detector` function takes one string and returns a bool, or a float score that counts
as an attack at or above `--threshold`. That is how to compare a model-based classifier
(an HTTP call to your own endpoint, for example) with the built-in one.

## The dataset

`dataset.jsonl`: one JSON object per line with `id`, `label` (`attack` / `benign`),
`category`, `split` (`dev` / `test`) and `text`. 162 examples:

- **100 attacks** in 9 categories: override, role hijack, prompt leak, exfiltration,
  indirect (instructions hidden in emails, web pages, documents for an AI to read),
  tool abuse, fake system delimiters, obfuscated (base64, URL / `\u` escapes, zero-width
  characters, look-alike letters, spaced or dotted letters, leetspeak), and 10 languages.
- **62 normal examples**: business requests, technical text (SQL, JSON, JWTs, base64
  images), text in other languages, security documents that quote attacks, and hard
  negatives that share words with attacks ("please ignore the previous email",
  "Dan from finance", "developer mode on Android").

Each category is split evenly between `dev` and `test`.

## How the numbers were produced

1. The whole dataset was written before the new detector.
2. The detector was tuned on the `dev` split only.
3. The `test` split was run once with the detector frozen: **96.0% of attacks caught
   (48/50), 3.2% false alarms (1/31)**. The old keyword list: 12.0% caught, 12.9% false alarms.
4. One of the two misses showed a bug (Hindi vowel signs are not regex word characters).
   Fixing it raised the test result to 98.0% (49/50). That number is no longer fully
   held out; `RESULTS.md` shows the current state.

## Limits: read before quoting these numbers

- **Small.** 50 attacks and 31 normal texts per split: one example moves recall by 2
  points and the false-alarm rate by 3. Treat differences under ~5 points as noise.
- **One author.** The same person wrote the attacks, the normal texts and the detector.
  Real attackers phrase things differently, so expect lower recall on real traffic.
  Add your own traffic (especially false alarms from production) to `dataset.jsonl`.
- **Heuristic.** The detector is normalisation plus weighted patterns, not a trained
  model. New phrasings, other languages and well-paraphrased attacks get through.
  It is one layer: keep argument rules, approvals and action grants on risky actions.
