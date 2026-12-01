from sklearn.ensemble import RandomForestClassifier

# shallow random forest for non-linear cell/gene interactions
def build_random_forest():
    return RandomForestClassifier(
        n_estimators=200,
        max_depth=3,
        min_samples_leaf=2,
        class_weight="balanced",
        random_state=42,
    )