# Chapter 7: Data Quality as Automated Tests

Part 2: Building Pipelines

The code cells of Chapter 7 of *Data Engineering for AI*, in the order of the chapter.

- `script.py` runs every cell from the top: `python script.py`
- `notebook.ipynb` has the same cells, one for each cell of the book
- Generated data and outputs go to a `work/` folder, which is ignored by git

Run time: about 2 minutes (uses Apache Airflow).
Extra packages: apache-airflow, pytest.

The first run installs nothing by itself: install Apache Airflow first (`pip install apache-airflow`). The cells initialise a throwaway Airflow home inside `work/`.

Numbers that depend on the speed of your computer (timings) will differ from the book. Counts, totals and scores should match.
