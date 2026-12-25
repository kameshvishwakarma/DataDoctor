# Synthetic sample datasets
Generated from datadoctor/demo.py using fixed seeds. They do not contain real customer data. demo_current.csv is deliberately corrupted; demo_reference.csv is the clean baseline. demo_rules.json contains its validation contract. demo_predictions.csv includes actual churn labels and predictions from logistic regression trained on a separate generated dataset. Regenerate demo pairs via demo_pair() or download from the application's API.

v2 public benchmark: wine_reference.csv (115 training rows), wine_current.csv (63 held-out rows, 10% planted corruption per type), wine_rules.json. Source: scikit-learn's bundled UCI Wine Recognition dataset (https://archive.ics.uci.edu/dataset/109/wine). Measurements are public; errors are simulated. Do not treat the current file as an unmodified dataset.

## Wine attribution

Aeberhard, S. & Forina, M. (1992). Wine [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5PC7J. Licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Source page: https://archive.ics.uci.edu/dataset/109/wine. The copies here use scikit-learn's bundled dataset, renamed columns, zero-based class labels, a seeded training/test split, and simulated errors in the current batch. These changes are for experimental demonstration.
