# docpipe.py: the document pipeline of Chapter 12 as a module (companion repo: ch13/docpipe.py)
import os, re, hashlib, collections
import numpy as np
import pandas as pd
from bs4 import BeautifulSoup
from pypdf import PdfReader
import docx
from docx.table import Table
from docx.text.paragraph import Paragraph
from docs_spec import DOCS, QUESTIONS

META = {d["id"]: d for d in DOCS}
def doc_id(name): return name.rsplit(".", 1)[0]
def norm(s): return re.sub(r"\s+", " ", s.lower())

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


def drop_shared(chunks, min_docs=3):
    # a paragraph that appears under three or more titles is furniture, not knowledge
    body = chunks["text"].map(lambda t: norm(t.split(". ", 2)[-1]))
    return chunks[chunks.groupby(body)["doc_id"].transform("nunique") < min_docs]

current = lambda c: c["status"] == "current"          # a metadata filter
public = lambda c: (c["status"] == "current") & (c["audience"] == "public")


import json, time, shutil
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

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
