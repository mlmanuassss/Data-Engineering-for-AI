# Chapter 13: Embedding and Vector Pipelines

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/MLManuals/Data-Engineering-for-AI/blob/main/chapter13_embedding_and_vector_pipelines/notebook.ipynb)

Part 4: Data for AI

The code cells of Chapter 13 of *Data Engineering for AI*, in the order of the chapter.

- `script.py` runs every cell from the top: `python script.py`
- `notebook.ipynb` has the same cells, one for each cell of the book
- Generated data and outputs go to a `work/` folder, which is ignored by git

Run time: about 1 minute.
Extra packages: wordllama, hnswlib.

WordLlama ships its weights inside the package. If loading fails with a missing `tokenizer` folder, create a link inside the installed package: `ln -s tokenizers tokenizer`.

Numbers that depend on the speed of your computer (timings) will differ from the book. Counts, totals and scores should match.
