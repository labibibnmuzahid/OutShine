"""Rewriting attack with a locally hosted open-weights language model.

Every selected registered work is rewritten once by the model, which is told to
keep the behaviour (code) or the facts (news stories) and to make the result
look like independent work.  The model runs in llama.cpp:

    llama-server -m MODEL.gguf -c 20480 -np 4 -t 3 --port 8080 --reasoning-budget 0 --cache-ram 0
    python llm_rewrite.py NAME [n_code] [n_text]

Jobs are processed in random order, modules and stories in turn, and no new job
is started after MAX_MINUTES (environment variable), so an early stop leaves a
random sample.  Finished rewrites are kept and reused.

Outputs go to data/llm/NAME/ (they are derived from third-party texts and are
not redistributed); prompts, seeds and digests go to results/llm_NAME.json.
"""

from __future__ import annotations

import ast
import concurrent.futures as cf
import hashlib
import itertools
import json
import os
import random
import re
import sys
import time
import urllib.request

from common import DATA, SEED, save_json

URL = os.environ.get("LLAMA_URL", "http://127.0.0.1:8080/v1/chat/completions")
TEMPERATURE = 0.7

CODE_PROMPT = """Below is a Python module. Rewrite the whole module so that it does exactly the same thing but looks as if a different programmer had written it from scratch.

- Rename variables, parameters, functions, methods and classes.
- Restructure the control flow wherever you can: replace loops with comprehensions or the other way round, invert conditions, use early returns, split or merge functions.
- Change the order of the definitions.
- Write new comments and docstrings in your own words, or leave them out.
- Do not leave anything out and do not add new features.

Answer with the complete rewritten module in one Python code block and nothing else.

```python
{src}
```"""

TEXT_PROMPT = """Rewrite the news story below completely in your own words, as if another journalist had reported the same facts.

- Keep every fact, name and number.
- Change the sentence structure, the order of the information and the vocabulary.
- Never copy more than three consecutive words of the original, except names.

Answer with the rewritten story and nothing else.

{src}"""


def ask(prompt: str, seed: int, max_tokens: int) -> tuple[str, dict]:
    body = {"messages": [{"role": "user", "content": prompt}], "temperature": TEMPERATURE, "top_p": 0.95, "seed": seed,
            "max_tokens": max_tokens, "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3600) as r:
        d = json.load(r)
    return d["choices"][0]["message"]["content"], {"finish": d["choices"][0]["finish_reason"], **d.get("usage", {})}


def strip_code(s: str) -> str:
    s = re.sub(r"<think>.*?</think>", "", s, flags=re.S)
    m = re.search(r"```(?:python|py)?\s*\n(.*?)(?:\n```|\Z)", s, flags=re.S)
    return (m.group(1) if m else s).strip("\n") + "\n"


def select_code(n: int):
    from exp1_code import build
    reg = build(n_orig=0)[0]                          # the registry of Experiment 1a
    ok = [i for i, (_, s) in enumerate(reg) if len(s) <= 5000]   # short enough for one pass
    return [(f"r{i:04d}", reg[i][0], reg[i][1]) for i in sorted(random.Random(SEED + 77).sample(ok, min(n, len(ok))))]


def select_text(n: int):
    from exp1_text import build
    reg = build(n_orig=0)[0]                          # the registry of Experiment 1b
    ok = [i for i, (_, d) in enumerate(reg) if len(d) <= 2600]
    return [(f"d{i:04d}", reg[i][0], reg[i][1]) for i in sorted(random.Random(SEED + 78).sample(ok, min(n, len(ok))))]


def main():
    name = sys.argv[1]
    n_code, n_text = (int(x) for x in (sys.argv[2:4] + ["50", "100"][len(sys.argv) - 2:]))
    text, code = [("text", *x) for x in select_text(n_text)], [("code", *x) for x in select_code(n_code)]
    random.Random(SEED + 79).shuffle(text); random.Random(SEED + 80).shuffle(code)
    out_dir = os.path.join(DATA, "llm", name)
    done = lambda j: os.path.exists(os.path.join(out_dir, j[0], j[1] + (".py" if j[0] == "code" else ".txt") + ".json"))
    text.sort(key=lambda j: not done(j)); code.sort(key=lambda j: not done(j))
    open_text, open_code = [j for j in text if not done(j)], [j for j in code if not done(j)]
    turns = [j for pair in itertools.zip_longest(open_code, open_text) for j in pair if j is not None]
    jobs = [j for j in text + code if done(j)] + turns
    log, t0, limit = [], time.time(), 60 * float(os.environ.get("MAX_MINUTES", "1e6"))

    def work(job):
        kind, key, ref, src = job
        path = os.path.join(out_dir, kind, key + (".py" if kind == "code" else ".txt"))
        meta_path = path + ".json"
        if os.path.exists(meta_path):
            return json.load(open(meta_path))
        if time.time() - t0 > limit:
            return None
        os.makedirs(os.path.dirname(path), exist_ok=True)
        prompt = (CODE_PROMPT if kind == "code" else TEXT_PROMPT).format(src=src.strip("\n"))
        rec = {"kind": kind, "key": key, "source": ref, "source_sha256": hashlib.sha256(src.encode()).hexdigest()}
        for attempt in range(2):                      # one retry if the answer is cut off or does not parse
            text, info = ask(prompt, SEED + 1000 * attempt + int(key[1:]), 3600 if kind == "code" else 900)
            text = strip_code(text) if kind == "code" else re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip() + "\n"
            valid = info["finish"] == "stop"
            if kind == "code" and valid:
                try:
                    ast.parse(text)
                except (SyntaxError, ValueError):
                    valid = False
            rec.update({"attempts": attempt + 1, "valid": valid, **info})
            if valid:
                break
        rec["sha256"] = hashlib.sha256(text.encode()).hexdigest()
        rec["chars"], rec["source_chars"] = len(text), len(src)
        open(path, "w", encoding="utf-8").write(text)
        json.dump(rec, open(meta_path, "w"))
        return rec

    while True:                                       # the server answers 503 until the model is loaded
        try:
            urllib.request.urlopen(URL.split("/v1/")[0] + "/health", timeout=10).read()
            break
        except OSError:
            time.sleep(2)
    with cf.ThreadPoolExecutor(4) as ex:
        for i, rec in enumerate(ex.map(work, jobs)):
            if rec is None:
                continue
            log.append(rec)
            if i % 10 == 9 or i == len(jobs) - 1:
                print(f"{i + 1}/{len(jobs)} valid {sum(r['valid'] for r in log)} elapsed {time.time() - t0:.0f} s", flush=True)
    save_json(f"llm_{name}.json", {"model": name, "temperature": TEMPERATURE, "code_prompt": CODE_PROMPT, "text_prompt": TEXT_PROMPT,
                                   "selected": {"text": len(text), "code": len(code)}, "items": log})


if __name__ == "__main__":
    main()
