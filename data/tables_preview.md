# Table extraction preview

## Table 1.2.1 - page 6 - 1.2 Data, Features and Targets
*A toy housing dataset. Each row is one example; the last column is the target.*

| House | Area (m2) | Bedrooms | Age (years) | Distance to centre (km) | Price ($1000) |
|---|---|---|---|---|---|
| 1 | 82 | 2 | 15 | 6.5 | 210 |
| 2 | 120 | 3 | 4 | 9.0 | 345 |
| 3 | 65 | 1 | 32 | 2.1 | 190 |
| 4 | 150 | 4 | 10 | 14.2 | 360 |
| 5 | 98 | 3 | 22 | 4.8 | 268 |

## Table 1.3.1 - page 7 - 1.3 Types of Learning
*The main learning paradigms at a glance.*

| Paradigm | Training signal | Typical goal | Example algorithms |
|---|---|---|---|
| Supervised | Inputs with correct labels | Predict labels for new cases | Linear and logistic regression, trees, SVM, neural networks |
| Unsupervised | Inputs only | Discover hidden structure | k-means, Gaussian mixtures, PCA |
| Reinforcement | Rewards from actions | Maximise longterm reward | Q-learning, policy-gradient methods |
| Self-supervised | Labels derived from the data itself | Learn reusable representations | Masked-word prediction, contrastive learning |

## Table 2.3.1 - page 13 - 2.3 Optimisation
*Optimisation methods compared.*

| Method | Cost per step | Stability | Typical use |
|---|---|---|---|
| Batch gradient descent | whole dataset | very smooth | small, convex problems |
| Stochastic (SGD) | one example | noisy | streaming or very large data |
| Mini-batch SGD | small batch | balanced | standard for neural networks |
| SGD with momentum | small batch | smoother | deep networks, long valleys |
| Adam | small batch | robust default | most deep-learning applications |

## Table 3.5.1 - page 18 - 3.5 Regularisation
*Ordinary, ridge and lasso regression compared.*

|  | Ordinary least squares | Ridge | Lasso |
|---|---|---|---|
| Penalty on weights | none | sum of squares | sum of absolute values |
| Direct formula available | yes | yes | no |
| Sets weights exactly to zero | no | no | yes |
| Handles correlated features | poorly | well | keeps one, drops others |
| Main benefit | simplicity | stability | feature selection |

## Table 4.4.1 - page 22 - 4.4 Generative and Discriminative Approaches
*Generative versus discriminative classification.*

|  | Generative | Discriminative |
|---|---|---|
| What it learns | how each class produces data | where the class boundary lies |
| Examples | Naïve Bayes, discriminant analysis | logistic regression, SVM, neural nets |
| With little data | often better | may overfit |
| With lots of data | limited by its assumptions | usually more accurate |
| Can create new examples | yes | no |
| Missing feature values | handled naturally | need filling in first |

## Table 5.3.1 - page 25 - 5.3 Measuring Classification Performance
*The binary confusion matrix.*

| Actual / Predicted | Positive | Negative |
|---|---|---|
| Positive | True positive (TP) | False negative (FN) |
| Negative | False positive (FP) | True negative (TN) |

## Table 5.3.2 - page 26 - 5.3 Measuring Classification Performance
*Classification measures derived from the confusion matrix.*

| Measure | Calculation | Question answered |
|---|---|---|
| Accuracy | (TP + TN) / all | What fraction is correct? |
| Precision | TP / (TP + FP) | How reliable are the alarms? |
| Recall | TP / (TP + FN) | How many positives were found? |
| Specificity | TN / (TN + FP) | How many negatives were cleared? |
| F1 score | harmonic mean of precision and recall | Balance of the two |

## Table 5.5.1 - page 28 - 5.5 Diagnosing Problems
*Reading training and validation errors.*

| Training error | Validation error | Diagnosis | Remedies |
|---|---|---|---|
| High | High | Underfitting (high bias) | richer features, more flexible model, less regularisation, longer training |
| Low | High | Overfitting (high variance) | more data, regularisation, simpler model, early stopping, augmentation |
| Low | Low and close | Good fit | confirm once on the test set |

## Table 6.1.1 - page 30 - 6.1 k-Nearest Neighbours
*Common distance measures and where they are used.*

| Distance | Idea | Typical use |
|---|---|---|
| Euclidean | straight-line distance | continuous measurements |
| Manhattan | sum of differences along each axis | grid-like data, robustness to outliers |
| Cosine | difference in direction only | documents, word and image embeddings |
| Hamming | number of positions that differ | binary codes, categorical data |

## Table 6.2.1 - page 31 - 6.2 Naïve Bayes
*k-nearest neighbours versus Naïve Bayes.*

|  | k-NN | Naïve Bayes |
|---|---|---|
| Training effort | none (stores data) | one pass of counting |
| Prediction effort | high (compares with all data) | very low |
| Main assumption | similar inputs, similar outputs | features independent within class |
| Needs feature scaling | yes | no |
| Many features | struggles | handles well |
| Typical strength | flexible boundaries | text classification |

## Table 7.2.1 - page 35 - 7.2 Ensemble Methods
*Bagging versus boosting.*

|  | Bagging / random forest | Gradient boosting |
|---|---|---|
| How learners are trained | independently, in parallel | one after another |
| Typical base learner | deep trees | shallow trees |
| Mainly reduces | variance | bias |
| Risk of overfitting | low | higher; needs early stopping |
| Key settings | number of trees, features per split | number of trees, depth, learning rate |

## Table 7.3.1 - page 36 - 7.3 Support Vector Machines
*Common kernels.*

| Kernel | Effect | Settings to tune |
|---|---|---|
| Linear | straight boundaries in the original space | C only |
| Polynomial | boundaries built from feature interactions | degree, C |
| Radial basis function | smooth, flexible, local boundaries | width (gamma), C |

## Table 8.2.1 - page 40 - 8.2 Activation Functions
*Activation functions at a glance.*

| Name | Output range | Typical role and notes |
|---|---|---|
| Sigmoid | 0 to 1 | output for binary classification; saturates |
| tanh | −1 to 1 | centred on zero; saturates; common in recurrent nets |
| ReLU | 0 upwards | default for hidden layers; fast and simple |
| Leaky ReLU | all values | small slope for negatives avoids “dead” units |
| Softmax | 0 to 1, sums to 1 | output layer for multiclass classification |

## Table 9.3.1 - page 46 - 9.3 Dimensionality Reduction
*Summary of the unsupervised methods in this chapter.*

| Method | Output | How it is fitted | Main choice |
|---|---|---|---|
| k-means | one cluster per example | assign–update rounds | number of clusters |
| Gaussian mixture | membership probabilities | expectation– maximisation | number and shape of components |
| DBSCAN | clusters of any shape, plus noise | density search | neighbourhood size |
| PCA | compact coordinates | eigendecomposition | number of components |
| Autoencoder | learned compact code | back-propagation | size of the bottleneck |

## Table A.1.1 - page 47 - A.1 Algorithm Selection Guide
*A practical guide to the algorithms in this book.*

| Algorithm | Interpretability | Needs scaling | Scales to big data | Best suited for |
|---|---|---|---|---|
| Linear / logistic regression | high | yes | yes | baselines, explanation, many sparse features |
| k-nearest neighbours | medium | yes | slow | small, low-dimensional data |
| Naïve Bayes | medium | no | yes | text classification |
| Decision tree | high | no | yes | readable rules, mixed feature types |
| Random forest | medium | no | yes | robust default for tables |
| Gradient boosting | low | no | yes | highest accuracy on tables |
| Kernel SVM | low | yes | slow | medium-sized, high-dimensional data |
| Neural network | low | yes | yes | images, audio, text, very large data |
