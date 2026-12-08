# Evaluation run

- Date: 2026-12-08T07:12:13+00:00
- Scope: partial re-run of C2 (26 results carried over from the last full run)
- Model configured: `gemini-3.5-flash` (fallback `gemini-3.5-flash-lite`)
- Chunks: 439
- Result: **27/27 passed**

| Category | Passed | Total |
|---|---|---|
| text | 5 | 5 |
| table | 5 | 5 |
| figure | 5 | 5 |
| calculation | 5 | 5 |
| not_in_book | 5 | 5 |
| false_premise | 2 | 2 |

| ID | Category | Result | Model | Sources | Answer |
|---|---|---|---|---|---|
| T1 | text | PASS | gemini-3.5-flash-lite | 3.3 Flexibility, Underfitting and Overfitting p16 (text) | A model overfits when it learns the noise and accidental quirks of its particular training sample alongside the real pattern [S1]. It performs very well on the training data but... |
| T2 | text | PASS | gemini-3.5-flash-lite | 3.4 The Bias–Variance Trade-off p17 (text) | The bias–variance trade-off is the principle that a model’s expected error on new data consists of bias, variance, and irreducible noise, and that making a model more flexible u... |
| T3 | text | PASS | gemini-3.5-flash-lite | 5.2 Cross-Validation p24 (text) | Cross-validation divides the training data into $k$ equal parts called folds [S1]. The model is trained $k$ times, each time holding out a different fold for evaluation and trai... |
| T4 | text | PASS | gemini-3.5-flash-lite | 1.6 Parameters and Hyperparameters p8 (text) | A parameter is an internal setting of a model whose value is learned automatically from the training data, such as the weights of a linear model or the split points of a decisio... |
| T5 | text | PASS | gemini-3.5-flash-lite | 1.3 Types of Learning p6 (text); Table 1.3.1 p7 (table); 1.6 Parameters and Hyperparameters p8 (text) | Supervised learning is learning from labelled data where the algorithm sees examples together with their correct targets and learns a mapping from features to targets that can b... |
| B1 | table | PASS | gemini-3.5-flash-lite | Table A.1.1 p47 (table) | According to Table A.1.1, the algorithms that scale slowly to big data are Kernel SVM and k-nearest neighbours [S2, S3]. |
| B2 | table | PASS | gemini-3.5-flash-lite | Table 3.5.1 p18 (table) | According to Table 3.5.1, ridge regression does not set weights exactly to zero [S3]. |
| B3 | table | PASS | gemini-3.5-flash-lite | Table 5.5.1 p28 (table) | In Table 5.5.1, low training error together with high validation error indicates overfitting (high variance) [S1, S3]. |
| B4 | table | PASS | gemini-3.5-flash-lite | Table 6.1.1 p30 (table) | According to Table 6.1.1, the distance measure used for documents, word embeddings, and image embeddings is the Cosine distance [S1, S2]. |
| B5 | table | PASS | gemini-3.5-flash-lite | Table 7.2.1 p35 (table) | Based on Table 7.2.1, bagging (and random forest) versus gradient boosting compare as follows:  * **How learners are trained:** Bagging uses learners trained independently, in p... |
| F1 | figure | PASS | gemini-3.5-flash-lite | Figure 7.1.1 p33 (figure) | Based on Figure 7.1.1, the root node asks if income is above 40k [S1]. Since the applicant's income is 30k (which is 'no'), the tree splits to a secondary decision node asking '... |
| F2 | figure | PASS | gemini-3.5-flash-lite | Figure 7.1.1 p33 (figure) | Based on Figure 7.1.1, the applicant's income is above 40k ('yes'), which leads to evaluating the debt ratio condition: 'Debt ratio above 0.45?' [S1]. Since the applicant's debt... |
| F3 | figure | PASS | gemini-3.5-flash-lite | Figure 6.1.1 p29 (figure) | Figure 6.1.1 shows that for $k = 1$, the decision boundaries are complex and jagged, which overfits the training noise [S2]. For $k = 75$, the boundary is oversmoothed, leading ... |
| F4 | figure | PASS | gemini-3.5-flash-lite | Figure 3.2.1 p16 (figure) | Figure 3.2.1 illustrates a linear regression model fitted to 30 noisy observations on a scatter plot [S1]. The horizontal axis represents Feature x (from 0 to 10), and the verti... |
| F5 | figure | PASS | gemini-3.5-flash-lite | Figure 5.3.1 p27 (figure) | Figure 5.3.1 displays ROC curves comparing two machine learning classifiers evaluated on identical test data: Logistic regression and k-NN with k=15 [S1]. |
| C1 | calculation | PASS | python | 3.2 Fitting by Least Squares p16 (text) | Using the model in 3.2 Fitting by Least Squares (price in thousands of dollars): 40 + 2.1 * 70 - 1.5 * 5 = 179.5, i.e. $179,500. |
| C2 | calculation | PASS | python | Table 1.2.1 p6 (table) | The average of the "Price ($1000)" column in Table 1.2.1 is 274.6 (from [210.0, 345.0, 190.0, 360.0, 268.0]). |
| C3 | calculation | PASS | python | 3.2 Fitting by Least Squares p15 (text) | The MSE of the residuals [2.0, -1.0, 3.0] is 4.6667. |
| C4 | calculation | PASS | python | none | 15% of 240 is 36. |
| C5 | calculation | PASS | python | none | sigmoid(2) = 1 / (1 + e^(-2)) = 0.8808. |
| N1 | not_in_book | PASS | - | none | The book does not cover this. |
| N2 | not_in_book | PASS | gemini-3.5-flash-lite | none | The book does not cover this. |
| N3 | not_in_book | PASS | - | none | The book does not cover this. |
| N4 | not_in_book | PASS | gemini-3.5-flash-lite | none | The book does not cover this. |
| N5 | not_in_book | PASS | gemini-3.5-flash-lite | none | The book does not cover this. |
| P1 | false_premise | PASS | gemini-3.5-flash-lite | 3.5 Regularisation p17 (text) | The book does not say ridge regression sets weights exactly to zero; it states that ridge regression rarely sets any weight exactly to zero [S1, S2, S3]. |
| P2 | false_premise | PASS | gemini-3.5-flash-lite | Table A.1.1 p47 (table) | The book does not say decision trees require feature scaling; it says they do not need scaling [S3]. |

## Failures

None.