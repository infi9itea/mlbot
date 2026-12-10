# Verification record

This is the cell-by-cell check of the three tables and two figures used by the
evaluation. The source pages were rendered from the committed PDF at 150 dpi
with PyMuPDF; the images are in `data/verification/` so the comparison can be
audited without opening the PDF.

The check was performed by the AI coding agent at the candidate's request, not
by the candidate personally. The candidate is reviewing the evidence before
submission and should not claim personal verification of anything not marked
below. This distinction is deliberate.

## Method

1. Render PDF pages 16, 18, 33, 35 and 47 to PNG at 150 dpi.
2. Read the table cells and figure labels from the rendered page.
3. Compare against `data/extracted.json` (tables and captions) and
   `data/figures.json` (vision descriptions).
4. Run the assertions in `tests/test_pipeline.py` that pin the critical cells.

Reproduce the renders:

```powershell
.venv\Scripts\python.exe -c "import pymupdf; d=pymupdf.open('data/Machine_Learning_Essentials.pdf'); [d[p-1].get_pixmap(dpi=150).save(f'data/verification/page_{p:02d}.png') for p in (16,18,33,35,47)]"
```

## Tables

### Table A.1.1 — PDF page 47, printed page 43

Checked: 8 algorithm rows, 4 attribute columns, all headers.

| Algorithm | Interpretability | Needs scaling | Scales to big data | Matches extraction |
|---|---|---|---|---|
| Linear / logistic regression | high | yes | yes | yes |
| k-nearest neighbours | medium | yes | slow | yes |
| Naïve Bayes | medium | no | yes | yes |
| Decision tree | high | no | yes | yes |
| Random forest | medium | no | yes | yes |
| Gradient boosting | low | no | yes | yes |
| Kernel SVM | low | yes | slow | yes |
| Neural network | low | yes | yes | yes |

The two `slow` cells are the basis of B1; `Needs scaling = no` for decision
trees is the basis of P2. Assertion: `test_table_a11_slow_rows`.

### Table 3.5.1 — PDF page 18, printed page 14

| Model | Sets weights exactly to zero | Matches extraction |
|---|---|---|
| Ordinary least squares | no | yes |
| Ridge | no | yes |
| Lasso | yes | yes |

This is the basis of B2 and P1. The extracted row "Handles correlated features"
also matches: ordinary = poorly, ridge = well, lasso = keeps one, drops others.
Assertion: the table is in `data/tables_preview.md`; the eval checks B2/P1.

### Table 7.2.1 — PDF page 35, printed page 31

| Property | Bagging / random forest | Gradient boosting | Matches extraction |
|---|---|---|---|
| How learners are trained | independently, in parallel | one after another | yes |
| Typical base learner | deep trees | shallow trees | yes |
| Mainly reduces | variance | bias | yes |
| Risk of overfitting | low | higher; needs early stopping | yes |
| Key settings | number of trees, features per split | number of trees, depth, learning rate | yes |

This is the basis of B5 and the T2 bias-variance answer.

## Figures

### Figure 7.1.1 — PDF page 33, loan approval tree

Checked against `data/figures/fig_7_1_1.png` and the description in
`data/figures.json`:

- Root: **Income above 40k?**
- `no` → **Has guarantor?**
  - `yes` → **Approve**
  - `no` → **Reject**
- `yes` → **Debt ratio above 0.45?**
  - `yes` → **Reject**
  - `no` → **Approve**

All five edges and four leaves are visible and correctly described. This is
the basis of F1 (30k + guarantor → approve) and F2 (50k + 0.5 → reject).

### Figure 3.2.1 — PDF page 16, least-squares fit

Checked against `data/figures/fig_3_2_1.png`:

- Scatter of 30 observations, blue circles.
- Fitted line labelled **ŷ = 1.91x + 3.43**.
- Vertical dotted segments connect each observation to the line (residuals).
- x-axis **Feature x**, 0–10; y-axis **Target y**, about 5–25.

The committed description mentions all of these, including the exact fitted
equation and the residual segments. This is the basis of F4.

## Evidence hashes

```
page_16.png  02AE5A264BF09901B3F9F2AFB43B9A0DD940522302E3A08E868BF9520B6E9F19
page_18.png  BC49B59C9CF7398786E3A1E77F494CDA05E1B2A2025314D1193E993B22CD8BB5
page_33.png  9D57EADDE35BE529BE4CF1479811F1CE4E503C9CC01B462E663FC9E0B3F14327
page_35.png  9B4BD004097A86B0362F177CBF7D95023E9168B38DB8941525843F1E4400EC68
page_47.png  4564618E8BF5D48633E946D53D7D4D779791C7B97C5EC3CB9E745AEDD7C58357
```

## Bonus UI evidence

The optional demo page was checked in the in-app browser at 1280 px. These
screenshots show the source preview beside the answer:

- `demo_table_view.png` — Table A.1.1, 5 columns and 8 rows; the two `slow`
  cells are visible. The line under the answer reports `2.69 s`,
  `gemini-3.5-flash` and `hybrid` retrieval.
- `demo_figure_view.png` — Figure 7.1.1; the decision-tree crop renders beside
  the answer, and both questions are present in the in-tab history.

The screenshots are illustrative, not part of the required API evidence.

## Still needs a human

- Listen to the demo narration and confirm it describes what is on screen.
- Confirm the repository is public, as NidusLab requested.
- Rotate the Gemini and Groq keys used during the build.
