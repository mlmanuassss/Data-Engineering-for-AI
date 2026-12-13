# Chapter 12: Document Pipelines for RAG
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
import os, re, hashlib, collections
import numpy as np
import pandas as pd
import make_docs                                    # writes the help centre files

make_docs.write_all("docs")                         # 20 real files in 5 formats
files = sorted(os.listdir("docs"))
by_type = collections.Counter(f.rsplit(".", 1)[1] for f in files)
print(len(files), "files:", dict(by_type))
print("total size:", sum(os.path.getsize("docs/" + f) for f in files), "bytes")
print("\nfirst bytes of two of them, as a program sees them:")
print(open("docs/delivery.html").read()[:230])
print(open("docs/warranty.pdf", "rb").read()[:12])

# %% cell c02
from bs4 import BeautifulSoup
from pypdf import PdfReader
import docx

def extract_naive(path):
    # the first thing anyone writes: just get the text out
    kind = path.rsplit(".", 1)[1]
    if kind == "html":
        return BeautifulSoup(open(path).read(), "html.parser").get_text(" ", strip=True)
    if kind == "pdf":
        return "\n".join(p.extract_text() for p in PdfReader(path).pages)
    if kind == "docx":
        return "\n".join(p.text for p in docx.Document(path).paragraphs)
    return open(path).read()

for name in ["delivery.html", "contact.docx", "warranty.pdf", "size_guide_scan.pdf"]:
    text = extract_naive("docs/" + name)
    print(f"--- {name}: {len(text)} characters")
    print(text[:300].replace("\n", " / "))

# %% cell c03
from docx.table import Table
from docx.text.paragraph import Paragraph

def clean_html(path):
    soup = BeautifulSoup(open(path).read(), "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()                                   # navigation and footers
    out = []
    for el in (soup.find("main") or soup).find_all(["h1", "h2", "p"]):
        if el.get("class") == ["updated"]:
            continue                                      # the "last updated" line
        mark = {"h1": "# ", "h2": "## "}.get(el.name, "")
        out.append(mark + el.get_text(" ", strip=True))
    return "\n\n".join(out)

def clean_docx(path):
    d, out = docx.Document(path), []
    for block in d.element.body.iterchildren():        # paragraphs and tables, in order
        if block.tag.endswith("}p"):
            para = Paragraph(block, d)
            kind = para.style.name
            mark = "# " if kind == "Title" else ""
            if kind.startswith("Heading"):
                mark = "## "
            if para.text.strip():
                out.append(mark + para.text.strip())
        elif block.tag.endswith("}tbl"):
            for row in Table(block, d).rows:
                out.append(" | ".join(c.text for c in row.cells))
    return "\n\n".join(out)

def clean_pdf(path):
    # a PDF knows where every piece of text sits, so the header and footer bands can go
    pieces = []
    def visit(text, cm, tm, font, size):
        y = cm[5] + tm[5]                                  # height on the page
        if text.strip() and 50 < y < 780:                  # keep body, drop bands
            pieces.append((size, " ".join(text.split())))
    for page in PdfReader(path).pages:
        page.extract_text(visitor_text=visit)
    blocks, para = [], []
    for size, text in pieces:
        if size >= 12:                                     # big letters are a heading
            if para: blocks.append(" ".join(para)); para = []
            blocks.append("## " + text)
        else:
            para.append(text)                              # join the wrapped lines
    if para: blocks.append(" ".join(para))
    return "\n\n".join(blocks)

def extract_clean(path):
    kind = path.rsplit(".", 1)[1]
    return {"html": clean_html, "docx": clean_docx, "pdf": clean_pdf}.get(
        kind, lambda p: open(p).read())(path)

for name in ["delivery.html", "contact.docx", "warranty.pdf"]:
    print(f"--- {name}")
    print(extract_clean("docs/" + name)[:250])

# %% cell c04
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel
from docs_spec import DOCS, QUESTIONS

META = {d["id"]: d for d in DOCS}                    # title, status, audience, date
def doc_id(name): return name.rsplit(".", 1)[0]
def norm(s):                                          # compare without case or breaks
    return re.sub(r"\s+", " ", s.lower())

def build_chunks(extract, chunker):
    rows = []
    for name in files:
        did = doc_id(name)
        text = extract("docs/" + name)
        if not text.strip():
            continue                                  # nothing came out of this file
        m = META.get(did, {"title": did, "status": "current", "audience": "public",
                           "date": "2025-01-01"})
        for i, piece in enumerate(chunker(text, m["title"])):
            rows.append({"chunk_id": f"{did}#{i}", "doc_id": did, "text": piece,
                         "title": m["title"], "status": m["status"],
                         "audience": m["audience"], "date": m["date"]})
    return pd.DataFrame(rows)

class Search:
    def __init__(self, chunks):
        self.chunks = chunks.reset_index(drop=True)
        self.vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2),
                                   sublinear_tf=True)
        self.matrix = self.vec.fit_transform(self.chunks["text"])
    def top(self, question, k=3, where=None):
        scores = linear_kernel(self.vec.transform([question]), self.matrix)[0]
        if where is not None:                         # metadata filter, e.g. status
            scores = np.where(where(self.chunks).values, scores, -1)
        return self.chunks.iloc[np.argsort(-scores)[:k]]

def evaluate(chunks, where=None):
    s = Search(chunks)
    hit1 = hit3 = cut = 0
    for question, phrase, source in QUESTIONS:
        got = s.top(question, 3, where)
        found = [phrase in norm(t) for t in got["text"]]
        hit1 += found[0]; hit3 += any(found)
        mine = chunks[chunks["doc_id"] == source]["text"]
        cut += not any(phrase in norm(t) for t in mine)   # answer split or lost
    n = len(QUESTIONS)
    return {"chunks": len(chunks), "avg chars": int(chunks["text"].str.len().mean()),
            "hit@1": f"{hit1}/{n}", "hit@3": f"{hit3}/{n}", "answer cut": cut}

def fixed(size):                                      # cut every `size` characters
    return lambda text, title: [text[i:i + size] for i in range(0, len(text), size)]

rows = {"naive text, 300 characters": evaluate(build_chunks(extract_naive, fixed(300))),
        "clean text, 300 characters": evaluate(build_chunks(extract_clean, fixed(300))),
        "naive text, 800 characters": evaluate(build_chunks(extract_naive, fixed(800))),
        "clean text, 800 characters": evaluate(build_chunks(extract_clean, fixed(800)))}
print(pd.DataFrame(rows).T.to_string())

# which questions does each version miss completely, even with three tries?
for name, ex in [("naive", extract_naive), ("clean", extract_clean)]:
    s = Search(build_chunks(ex, fixed(800)))
    missed = [qq for qq, ph, src in QUESTIONS
              if not any(ph in norm(t) for t in s.top(qq, 3)["text"])]
    print(f"{name} text misses:", missed)

# %% cell c05
def whole(text, title):                               # one chunk for every document
    return [text]

def by_section(text, title):
    # one chunk for every section, with the page title in front so it keeps its context
    out = []
    for block in re.split(r"\n\n(?=## )", text):
        lines = [l for l in block.split("\n\n") if l.strip()]
        if not lines:
            continue
        heading = lines[0][3:] if lines[0].startswith("## ") else ""
        body = " ".join(lines[1:] if heading else lines)
        if not body.strip() or body.startswith("# "):   # a bare title has no content
            continue
        out.append(f"{title}. {heading}. {body}")
    return out

def sentence_windows(size=3, step=2):
    # overlapping windows of a few sentences, the page title in front of each
    def chunker(text, title):
        sentences = [s for s in re.split(r"(?<=[.!?])\s+|\n\n", text)
                     if s.strip() and not s.startswith("#")]
        return [f"{title}. " + " ".join(sentences[i:i + size])
                for i in range(0, max(1, len(sentences) - size + 1), step)]
    return chunker

clean = {}                                           # the clean text of every file
for name in files:
    clean[doc_id(name)] = extract_clean("docs/" + name)

rows = {"one chunk per document": evaluate(build_chunks(extract_clean, whole)),
        "300 characters": evaluate(build_chunks(extract_clean, fixed(300))),
        "800 characters": evaluate(build_chunks(extract_clean, fixed(800))),
        "by section, title in front": evaluate(build_chunks(extract_clean, by_section)),
        "3 sentence windows": evaluate(build_chunks(extract_clean, sentence_windows()))}
print(pd.DataFrame(rows).T.to_string())

# %% cell c06
chunks = build_chunks(extract_clean, by_section)
s = Search(chunks)

# which questions fail at rank 1, and what came first instead?
for question, phrase, source in QUESTIONS:
    first = s.top(question, 1).iloc[0]
    if phrase not in norm(first["text"]):
        print(f"Q: {question}")
        print(f"   top chunk: {first['chunk_id']:<26} {first['text'][:70]}...")

dups = chunks.groupby(chunks["text"].map(norm)).size()
print(f"\n{(dups > 1).sum()} texts occur more than once,"
      f" the most often {dups.max()} times")

# %% cell c07
def drop_shared(chunks, min_docs=3):
    # a paragraph that appears under three or more titles is furniture, not knowledge
    body = chunks["text"].map(lambda t: norm(t.split(". ", 2)[-1]))
    return chunks[chunks.groupby(body)["doc_id"].transform("nunique") < min_docs]

current = lambda c: c["status"] == "current"          # a metadata filter
public = lambda c: (c["status"] == "current") & (c["audience"] == "public")

base = build_chunks(extract_naive, fixed(800))
sections = build_chunks(extract_clean, by_section)
ladder = {
 "1 naive text, 800 characters": evaluate(base),
 "2 clean text, 800 characters": evaluate(build_chunks(extract_clean, fixed(800))),
 "3 clean sections with titles": evaluate(sections),
 "4 and shared paragraphs dropped": evaluate(drop_shared(sections)),
 "5 and only current versions": evaluate(drop_shared(sections), where=current),
 "6 and only public pages": evaluate(drop_shared(sections), where=public)}
print(pd.DataFrame(ladder).T.drop(columns=["avg chars", "answer cut"]).to_string())

# why the filters matter: what a customer would have been told before step 5 and 6
s = Search(drop_shared(sections))
q1 = "How many days do I have to return an item?"
for label, where in [("no filter", None), ("current only", current)]:
    top = s.top(q1, 1, where).iloc[0]
    print(f"{label:<13} -> {top['doc_id']} ({top['status']}): {top['text'][-70:]}")
q2 = "How much goodwill discount can I get?"
for label, where in [("no filter", None), ("public only", public)]:
    top = s.top(q2, 1, where).iloc[0]
    print(f"{label:<13} -> {top['doc_id']} ({top['audience']}): {top['text'][-70:]}")

# %% cell c08
import json, time, shutil

def file_hash(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:12]

class DocIndex:
    # a tiny index that knows which chunks came from which file
    def __init__(self):
        self.manifest = {}                           # file name -> hash, chunk ids
        self.chunks = {}                             # chunk id -> row

    def refresh(self, folder="docs"):
        now = {n: file_hash(f"{folder}/{n}") for n in sorted(os.listdir(folder))}
        added = [n for n in now if n not in self.manifest]
        changed = [n for n in now
                   if n in self.manifest and self.manifest[n]["hash"] != now[n]]
        removed = [n for n in self.manifest if n not in now]
        dropped = added_chunks = 0
        for name in changed + removed:               # forget the old chunks first
            for cid in self.manifest.pop(name)["chunk_ids"]:
                del self.chunks[cid]; dropped += 1
        for name in added + changed:                 # then read and chunk the new text
            text = extract_clean(f"{folder}/{name}")
            did = doc_id(name)
            m = META.get(did, {"title": did, "status": "current",
                               "audience": "public", "date": "2025-01-01"})
            ids = []
            pieces = by_section(text, m["title"]) if text.strip() else []
            for i, piece in enumerate(pieces):
                row = {"chunk_id": f"{did}#{i}", "doc_id": did, "text": piece,
                       "title": m["title"], "status": m["status"],
                       "audience": m["audience"], "date": m["date"]}
                self.chunks[row["chunk_id"]] = row; ids.append(row["chunk_id"])
            self.manifest[name] = {"hash": now[name], "chunk_ids": ids}
            added_chunks += len(ids)
        return {"added": len(added), "changed": len(changed), "removed": len(removed),
                "chunks added": added_chunks, "chunks dropped": dropped,
                "chunks now": len(self.chunks)}

    def search(self):
        return Search(drop_shared(pd.DataFrame(self.chunks.values())))

index = DocIndex()
def show(label, r, started):
    files_part = f"{r['added']} added, {r['changed']} changed, {r['removed']} removed"
    chunk_part = (f"chunks +{r['chunks added']} -{r['chunks dropped']}"
                  f" = {r['chunks now']}")
    ms = 1000 * (time.time() - started)
    print(f"{label}: {files_part}; {chunk_part}; {ms:.0f} ms")

for label in ["first run", "second run"]:
    t0 = time.time()
    show(label, index.refresh(), t0)

# %% cell c09
import copy
old_index = copy.deepcopy(index)                     # an index nobody refreshed

# a week passes: one page is edited, one is deleted, one is new
page = open("docs/delivery.html").read().replace("costs $9.99", "costs $11.99")
open("docs/delivery.html", "w").write(page)
os.remove("docs/payments.html")
open("docs/care_cushions.md", "w").write(
    "# Caring for Cushion Covers\n\n## Washing\n\nCushion covers can be washed at 30 "
    "degrees. Remove the zip pad first and dry the cover flat.\n")
files = sorted(os.listdir("docs"))                   # the list that build_chunks reads

t0 = time.time()
show("refresh", index.refresh(), t0)
show("again  ", index.refresh(), time.time())

for question in ["How much does express delivery cost?",
                 "Which payment methods do you accept?",
                 "How do I wash cushion covers?"]:
    new = index.search().top(question, 1, public).iloc[0]
    old = old_index.search().top(question, 1, public).iloc[0]
    print(f"\nQ: {question}")
    print(f"   refreshed index: {new['doc_id']}: ...{new['text'][-60:]}")
    print(f"   old index:       {old['doc_id']}: ...{old['text'][-60:]}")

# %% cell c10
import quality as q                                  # the checks of Chapter 7

def check_index(idx, usual_chunks):
    table = pd.DataFrame(idx.chunks.values())
    table["n_chars"] = table["text"].str.len()
    without_text = [n for n, m in idx.manifest.items() if not m["chunk_ids"]]
    repeated = table["text"].map(norm).duplicated().mean()
    return [q.is_unique(table, "chunk_id"),
            q.in_range(table, "n_chars", 40, 1500),
            q.one_of(table, "status", {"current", "superseded"}),
            q.one_of(table, "audience", {"public", "staff"}),
            q.result("files with no text", not without_text,
                     f"{len(without_text)}: {without_text}", level="warn"),
            q.result("share of files with no text under 10%",
                     len(without_text) / len(idx.manifest) < 0.10,
                     f"{len(without_text)} of {len(idx.manifest)} files"),
            q.result("repeated chunk share", repeated < 0.05, f"{repeated:.1%}",
                     "warn"),
            q.near_usual("chunk count", len(table), usual_chunks, 0.3)]

def report(title, results):
    bad = [r for r in results if not r["passed"]]
    print(f"{title}: {len(results) - len(bad)} of {len(results)} checks pass")
    for r in bad:
        print(f"   {r['level'].upper():<5} {r['check']}: {r['detail']}")

report("after the weekly refresh", check_index(index, [98, 98]))

# a bad day: every PDF suddenly arrives as a picture, like the scan we met earlier
shutil.copytree("docs", "docs_bad")
for name in os.listdir("docs_bad"):
    if name.endswith(".pdf"):
        shutil.copy("docs/size_guide_scan.pdf", "docs_bad/" + name)
candidate = copy.deepcopy(index)
candidate.refresh("docs_bad")                        # build the new index on the side
results = check_index(candidate, [98, 98, 93])
report("candidate index, PDFs broken", results)
try:
    q.gate(results)
    index = candidate                                # only a passing index goes live
except ValueError as e:
    print("gate:", str(e)[:100], "...  the old index stays live")
print("chunks in the live index:", len(index.chunks))

# %% cell c12
# 1. a customer asks about the size of the lamps: what does the index say?
question = "What size are the lamps?"
top = index.search().top(question, 1, public).iloc[0]
print("answer comes from:", top["doc_id"])
print("the size guide is a scan with no text:",
      not index.manifest["size_guide_scan.pdf"]["chunk_ids"])

# 2. change the window to 5 sentences and compare the hit rates
print(evaluate(build_chunks(extract_clean, sentence_windows(5, 3))))
