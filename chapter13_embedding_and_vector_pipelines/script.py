# Chapter 13: Embedding and Vector Pipelines
# Code cells of the chapter, in order. Run this file from anywhere: python script.py
import os, sys, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
sys.path.insert(0, HERE)
WORK = os.path.join(HERE, "work")          # everything the chapter writes goes here
os.makedirs(WORK, exist_ok=True)
for _d in []:      # folders the cells expect next to them
    shutil.copytree(os.path.join(HERE, _d), os.path.join(WORK, _d), dirs_exist_ok=True)
for _f in os.listdir(os.path.join(HERE, "..", "shared")):   # shared helpers, next to the data
    if _f.endswith(".py"):
        shutil.copy(os.path.join(HERE, "..", "shared", _f), os.path.join(WORK, _f))
os.chdir(WORK)

# %% cell c01
import os, time, hashlib
import numpy as np
import pandas as pd
from wordllama import WordLlama                  # a small embedding model, no download
import make_docs, docpipe as dp

model = WordLlama.load(disable_download=True)
MODEL_ID = "wordllama-l2-supercat-256"                # which model made the vectors
DIM = 256

def embed(texts):
    # each text becomes a list of 256 numbers, scaled to length 1
    v = model.embed(list(texts)).astype("float32")
    n = np.linalg.norm(v, axis=1, keepdims=True)
    return v / np.where(n == 0, 1, n)                 # an all zero vector stays zero

one = embed(["lamp"])[0]
print(MODEL_ID, "gives", len(one), "numbers for one text")
print("lamp =", np.round(one[:6], 2), "...")
words = ["lamp", "lighting", "bulb", "cabinet", "refund", "return", "knife", "knives"]
V = embed(words)
sim = pd.DataFrame(V @ V.T, index=words, columns=words).round(2)
print(sim.to_string())

# %% cell c02
make_docs.write_all("docs")
index = dp.DocIndex()
index.refresh()
table = pd.DataFrame(index.chunks.values())
table = dp.drop_shared(table)                         # the Chapter 12 choices
table = table[dp.public(table)].reset_index(drop=True)
t0 = time.time()
chunk_vectors = embed(table["text"].tolist())
print(f"{len(table)} chunks embedded in {time.time() - t0:.2f} s,"
      f" matrix {chunk_vectors.shape}, {chunk_vectors.nbytes/1e3:.0f} KB")

tfidf = dp.Search(table)                              # keyword search from Chapter 12

def keyword_scores(question):
    return dp.linear_kernel(tfidf.vec.transform([question]), tfidf.matrix)[0]

def meaning_scores(question):
    return chunk_vectors @ embed([question])[0]       # cosine: all lengths are 1

def hybrid_scores(question, w=0.5):
    k, m = keyword_scores(question), meaning_scores(question)
    scale = lambda x: (x - x.min()) / (x.max() - x.min() + 1e-9)
    return w * scale(k) + (1 - w) * scale(m)

PARAPHRASES = [
 ("Can I send my purchase back and how long do I have?", "within 30 days of delivery"),
 ("What does a rush shipment cost?", "costs $9.99"),
 ("Do you ship abroad to Japan?", "canada, germany, japan"),
 ("How long does cover last on desk lights?", "3 year warranty"),
 ("Is there an expiry date on vouchers?", "never expire"),
 ("Can I alter my purchase after paying?", "within 1 hour of placing"),
 ("What credit cards do you take?", "visa, mastercard"),
 ("Will you beat a cheaper price elsewhere?",
  "match the price of any listed competitor"),
 ("My parcel arrived broken, how fast must I tell you?", "within 48 hours of delivery"),
 ("How do I look after wooden outdoor chairs?", "warm soapy water"),
 ("How many people does the Cove wardrobe need?", "45 minutes"),
 ("When can I phone someone for help?", "9 am to 6 pm"),
 ("How long do you hold on to my purchase history?", "7 years"),
 ("Who covers the cost of posting a return back?", "$6.50"),
 ("Is there tax to pay on overseas orders?", "import duties"),
 ("How should I clean the blades in my kitchen?", "by hand")]
ORIGINAL = [(q, p) for q, p, _ in dp.QUESTIONS]

def hits(questions, scorer):
    h1 = h3 = 0
    for question, phrase in questions:
        order = np.argsort(-scorer(question))[:3]
        found = [phrase in dp.norm(table["text"][i]) for i in order]
        h1 += found[0]; h3 += any(found)
    return f"{h1}/{len(questions)}", f"{h3}/{len(questions)}"

rows = {}
for name, scorer in [("keywords (TF-IDF)", keyword_scores),
                     ("meaning (embeddings)", meaning_scores),
                     ("both together", hybrid_scores)]:
    rows[name] = {"orig@1": hits(ORIGINAL, scorer)[0],
                  "orig@3": hits(ORIGINAL, scorer)[1],
                  "para@1": hits(PARAPHRASES, scorer)[0],
                  "para@3": hits(PARAPHRASES, scorer)[1]}
print(pd.DataFrame(rows).T.to_string())

# %% cell c03
# questions that the help centre cannot answer: a good system should say "I don't know"
UNANSWERABLE = [
 "What is the price of the Cove cabinet?", "Do you sell mattresses?",
 "Where is your nearest shop in Paris?", "Do you offer student discounts?",
 "How do I reset my password?", "Can I pay with cryptocurrency?",
 "What is the capital of France?", "Do you wrap gifts?"]

def top_score(question):
    return float(meaning_scores(question).max())     # best cosine among all chunks

good = np.array([top_score(q) for q, _ in ORIGINAL + PARAPHRASES])
nothing = np.array([top_score(q) for q in UNANSWERABLE])
print(f"top score, questions with an answer:   from {good.min():.2f} to"
      f" {good.max():.2f}, middle {np.median(good):.2f}")
print(f"top score, questions with no answer:   from {nothing.min():.2f} to"
      f" {nothing.max():.2f}, middle {np.median(nothing):.2f}")

# try every threshold: answer only if the best score reaches it
print(f"\n{'threshold':>9} {'answered':>9} {'refused':>9} {'right calls':>12}")
for t in [0.30, 0.40, 0.50, 0.60]:
    answered = int((good >= t).sum())                # questions we do answer
    refused = int((nothing < t).sum())               # questions we rightly refuse
    right = (answered + refused) / (len(good) + len(nothing))
    print(f"{t:>9.2f} {f'{answered}/{len(good)}':>9} {f'{refused}/{len(nothing)}':>9}"
          f" {right:>11.0%}")

# %% cell c04
import hnswlib

rng = np.random.default_rng(13)                      # seed, so numbers repeat
n, dim = 200_000, 256                                # a big collection: 200,000 chunks
centres = rng.normal(size=(800, dim)).astype("float32")   # 800 topics
topic = rng.integers(0, 800, n)
big = centres[topic] + 1.2 * rng.normal(size=(n, dim)).astype("float32")
big /= np.linalg.norm(big, axis=1, keepdims=True)    # length 1, like our real vectors
qt = rng.integers(0, 800, 500)
queries = centres[qt] + 1.2 * rng.normal(size=(500, dim)).astype("float32")
queries /= np.linalg.norm(queries, axis=1, keepdims=True)
print(f"{n:,} synthetic vectors of {dim} numbers: {big.nbytes/1e6:.0f} MB in memory")

# exact search: compare the question with EVERY vector
t0 = time.time()
truth = np.array([np.argsort(-(big @ q))[:10] for q in queries])
exact_ms = (time.time() - t0) / len(queries) * 1000

# approximate search: a graph that visits only a small part of the vectors
t0 = time.time()
graph = hnswlib.Index(space="ip", dim=dim)           # inner product = cosine here
graph.init_index(max_elements=n, ef_construction=200, M=16)
graph.add_items(big, np.arange(n))
build_s = time.time() - t0
print(f"exact search: {exact_ms:.1f} ms per question, nothing to build")
print(f"building the graph took {build_s:.0f} s\n")

print(f"{'ef':>5} {'ms per question':>16} {'recall@10':>10}")
for ef in [10, 30, 100, 300]:
    graph.set_ef(ef)                                 # how hard the graph search tries
    t0 = time.time()
    found = np.array([graph.knn_query(q, k=10)[0][0] for q in queries])
    ms = (time.time() - t0) / len(queries) * 1000
    recall = np.mean([len(set(a) & set(b)) / 10 for a, b in zip(found, truth)])
    print(f"{ef:>5} {ms:>16.2f} {recall:>10.1%}")

# %% cell c05
# smaller numbers per vector: how much memory do we save, and what do we lose?
scale = 127 / np.abs(big).max()                      # one scale for the whole matrix
formats = {"float32": big,
           "float16": big.astype("float16").astype("float32"),
           "int8": np.round(big * scale).astype("int8").astype("float32") / scale}
bytes_per = {"float32": 4, "float16": 2, "int8": 1}

rows = []
for name, mat in formats.items():
    found = np.array([np.argsort(-(mat @ q))[:10] for q in queries[:100]])
    recall = np.mean([len(set(a) & set(b)) / 10 for a, b in zip(found, truth[:100])])
    big_gb = 10_000_000 * 1536 * bytes_per[name] / 1e9      # a 10 million chunk store
    rows.append({"format": name, "bytes each": 256 * bytes_per[name],
                 "200k vectors MB": round(n * 256 * bytes_per[name] / 1e6),
                 "recall@10": f"{recall:.1%}", "10M x 1536 dims GB": round(big_gb, 1)})
print(pd.DataFrame(rows).to_string(index=False))

# %% cell c06
import sqlite3

class EmbedCache:
    # vectors are stored under (model, hash of the text), so a text is embedded once
    def __init__(self, path="store/embeddings.db"):
        os.makedirs("store", exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("create table if not exists emb (model text, key text,"
                        " vec blob, primary key (model, key))")
        self.hits = self.misses = 0

    def get(self, texts, model_id=None, embed_fn=None):
        model_id = model_id or MODEL_ID
        embed_fn = embed_fn or embed
        keys = [hashlib.sha256(t.encode()).hexdigest()[:16] for t in texts]
        out, todo = {}, []
        for k, t in zip(keys, texts):
            row = self.db.execute("select vec from emb where model=? and key=?",
                                  (model_id, k)).fetchone()
            if row: out[k] = np.frombuffer(row[0], dtype="float32"); self.hits += 1
            else: todo.append((k, t))
        if todo:                                     # only the new texts cost anything
            new = embed_fn([t for _, t in todo])
            for (k, _), v in zip(todo, new):
                self.db.execute("insert or replace into emb values (?,?,?)",
                                (model_id, k, v.tobytes()))
                out[k] = v
            self.misses += len(todo)
            self.db.commit()
        return np.stack([out[k] for k in keys])

def chunk_table(idx):
    t = pd.DataFrame(idx.chunks.values())
    t = dp.drop_shared(t)
    return t[dp.public(t)].reset_index(drop=True)

cache = EmbedCache()
def run(label, idx, **kw):
    cache.hits = cache.misses = 0
    t = chunk_table(idx)
    cache.get(t["text"].tolist(), **kw)
    print(f"{label:<34} {len(t):>3} chunks: {cache.misses:>3} embedded,"
          f" {cache.hits:>3} reused")

run("first build", index)
run("second build, nothing changed", index)

# a week later: one page edited, one deleted, one added (as in Chapter 12)
page = open("docs/delivery.html").read().replace("costs $9.99", "costs $11.99")
open("docs/delivery.html", "w").write(page)
os.remove("docs/payments.html")
open("docs/care_cushions.md", "w").write("# Caring for Cushion Covers\n\n## Washing\n\n"
    "Cushion covers can be washed at 30 degrees. Remove the zip pad first.\n")
index.refresh()
run("after the weekly refresh", index)

# a new model version: the old vectors are in another coordinate system, so none count
print(run("new model version", index, model_id="wordllama-l2-supercat-256-v2"))

# %% cell c07
# a retrained model has the same shape but different coordinates: a rotation is the same
table = chunk_table(index)
vectors_a = cache.get(table["text"].tolist())        # the index, made by model A
rotation = np.linalg.qr(np.random.default_rng(5).normal(size=(DIM, DIM)))[0]
def embed_b(texts):                                  # "model B": same kind, new run
    return (embed(texts) @ rotation).astype("float32")

def hit_rate(questions, vectors, query_embedder):
    h1 = h3 = 0
    for question, phrase in questions:
        order = np.argsort(-(vectors @ query_embedder([question])[0]))[:3]
        found = [phrase in dp.norm(table["text"][i]) for i in order]
        h1 += found[0]; h3 += any(found)
    return f"{h1}/{len(questions)}", f"{h3}/{len(questions)}"

print(f"{'index made by':<14}{'questions embedded by':<24}{'hit@1':>8}{'hit@3':>8}")
for label, vecs, qe, name in [("A", vectors_a, embed, "A (same model)"),
                              ("A", vectors_a, embed_b, "B (new model)"),
                              ("B", vectors_a @ rotation, embed_b, "B (all rebuilt)")]:
    h1, h3 = hit_rate(ORIGINAL, vecs, qe)
    print(f"{label:<14}{name:<24}{h1:>8}{h3:>8}")
print("the program raised no error in any of the three runs")

# %% cell c08
import quality as q

CANARY = ORIGINAL[:12]                               # questions that must always work

def check_vectors(vecs, models):
    # checks on an embedding index, in the style of Chapter 7
    frame = pd.DataFrame({"length": np.linalg.norm(vecs, axis=1), "model": models})
    found = hit_rate(CANARY, vecs, embed)[1]         # hit@3 on the canary questions
    share = int(found.split("/")[0]) / len(CANARY)
    return [q.result("rows match chunks", len(vecs) == len(table),
                     f"{len(vecs)} vectors, {len(table)} chunks"),
            q.result("vector size", vecs.shape[1] == DIM, f"{vecs.shape[1]} numbers"),
            q.result("no missing numbers", not np.isnan(vecs).any(), "checked"),
            q.in_range(frame, "length", 0.99, 1.01),   # an empty text gives length 0
            q.one_of(frame, "model", {MODEL_ID}),
            q.result("canary questions found (hit@3)", share >= 0.8, found)]

def report(title, results):
    bad = [r for r in results if not r["passed"]]
    print(f"{title}: {len(results) - len(bad)} of {len(results)} checks pass")
    for r in bad:
        print(f"   {r['level'].upper():<5} {r['check']}: {r['detail']}")

report("good index", check_vectors(vectors_a, [MODEL_ID] * len(table)))

# bad index 1: three chunks lost their text upstream, so their vectors are empty
broken = vectors_a.copy()
broken[:3] = embed([""] * 3)
report("three empty texts", check_vectors(broken, [MODEL_ID] * len(table)))

# bad index 2: half the chunks were re-embedded by a different model version
mixed = vectors_a.copy()
mixed[::2] = embed_b(table["text"][::2].tolist())
labels = ["wordllama-v2" if i % 2 == 0 else MODEL_ID for i in range(len(table))]
results = check_vectors(mixed, labels)
report("half from another model", results)
try:
    q.gate(results)
except ValueError as e:
    print("gate:", str(e)[:90], "...")

# %% cell c09
# the search functions must use the current table and vectors
chunk_vectors, tfidf = vectors_a, dp.Search(table)

# 1. which chunk does a question about "desk lights" find, and with what score?
question = "How long does cover last on desk lights?"
scores = meaning_scores(question)
best = np.argsort(-scores)[:3]
for i in best:
    print(f"{scores[i]:.2f}  {table['chunk_id'][i]:<18} {table['text'][i][:50]}")

# 2. does the 'both together' score beat meaning alone if keywords get less weight?
for w in [0.0, 0.2, 0.5]:
    print(w, hits(PARAPHRASES, lambda qn: hybrid_scores(qn, w)))
