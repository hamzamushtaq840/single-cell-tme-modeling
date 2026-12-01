from sklearn.linear_model import LogisticRegression

# l1 logistic regression baseline
def build_logreg():
    return LogisticRegression(
        l1_ratio=1,
        solver="liblinear",
        C=0.5,
        class_weight="balanced",
        random_state=42,
    )