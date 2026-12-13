# Chapter 6: Scheduling and Orchestration

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/MLManuals/Data-Engineering-for-AI/blob/main/chapter06_scheduling_and_orchestration/notebook.ipynb)

Part 2: Building Pipelines

The code cells of Chapter 6 of *Data Engineering for AI*, in the order of the chapter.

- `script.py` runs every cell from the top: `python script.py`
- `notebook.ipynb` has the same cells, one for each cell of the book
- Generated data and outputs go to a `work/` folder, which is ignored by git

Run time: about 3 minutes (Apache Airflow is installed and initialised on the first run).
Extra packages: apache-airflow, croniter.

The first run installs nothing by itself: install Apache Airflow first (`pip install apache-airflow`). The cells initialise a throwaway Airflow home inside `work/`.

Numbers that depend on the speed of your computer (timings) will differ from the book. Counts, totals and scores should match.
