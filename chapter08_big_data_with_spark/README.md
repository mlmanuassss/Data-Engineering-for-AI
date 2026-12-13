# Chapter 8: Big Data with Spark Basics

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/MLManuals/Data-Engineering-for-AI/blob/main/chapter08_big_data_with_spark/notebook.ipynb)

Part 3: Working at Scale

The code cells of Chapter 8 of *Data Engineering for AI*, in the order of the chapter.

- `script.py` runs every cell from the top: `python script.py`
- `notebook.ipynb` has the same cells, one for each cell of the book
- Generated data and outputs go to a `work/` folder, which is ignored by git

Run time: about 8 minutes and about 13 GB of memory (the cells make 42 million order lines).
Extra packages: pyspark (needs Java 17 or newer).

Local mode only: no cluster is used. Lower the size of the data in the first cell if your computer has less than 16 GB of memory.

Numbers that depend on the speed of your computer (timings) will differ from the book. Counts, totals and scores should match.
