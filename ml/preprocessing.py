"""
Data cleaning and class balancing.                               Owner: Member 1

IMPORTANT: SMOTE must be applied to the TRAINING split only.
Oversampling before the split leaks synthetic copies of test rows into
training and makes the evaluation look better than it really is.
"""

import pandas as pd
from imblearn.over_sampling import SMOTE
from sklearn.model_selection import train_test_split


def clean_data(df: pd.DataFrame) -> pd.DataFrame:
    """Basic cleaning: drop duplicates and rows with missing values."""
    # TODO (Member 1): STUB - add dataset-specific cleaning (types, outliers, encoding).
    df = df.drop_duplicates()
    df = df.dropna()
    return df


def split_and_balance(df: pd.DataFrame, target_col: str = "is_fraud",
                      test_size: float = 0.2, random_state: int = 42):
    """
    Split into train/test, then apply SMOTE to the training split only.

    Returns:
        X_train_balanced, X_test, y_train_balanced, y_test
    """
    X = df.drop(columns=[target_col])
    y = df[target_col]

    # Stratify so both splits keep the same fraud ratio.
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, stratify=y, random_state=random_state
    )

    # SMOTE only needs numeric columns.
    # TODO (Member 1): encode categorical columns before this step.
    smote = SMOTE(random_state=random_state)
    X_train_balanced, y_train_balanced = smote.fit_resample(X_train, y_train)

    return X_train_balanced, X_test, y_train_balanced, y_test
