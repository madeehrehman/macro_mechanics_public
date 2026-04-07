"""Baseline Random Forest Classifier for Market Regime Classification.

This module implements a supervised learning approach to regime classification
using Random Forest, which serves as the baseline before implementing the
RL-based approach.

Features:
- Train/test split with temporal ordering (no future leakage)
- Cross-validation for robust evaluation
- Feature importance analysis
- Model persistence
- Prediction with confidence scores
"""

from __future__ import annotations

import pickle
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from loguru import logger
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.model_selection import (
    TimeSeriesSplit,
    cross_val_score,
)
from sklearn.preprocessing import LabelEncoder

from macro_mechanics.config import DatabaseSettings
from macro_mechanics.wealth_effect.ground_truth_regimes import MarketRegime
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline


@dataclass
class ClassificationResult:
    """Result of regime classification."""
    regime: str
    confidence: float
    probabilities: Dict[str, float]
    features_used: Dict[str, float]


@dataclass
class TrainingMetrics:
    """Metrics from model training."""
    accuracy: float
    f1_macro: float
    cv_scores: List[float]
    cv_mean: float
    cv_std: float
    classification_report: str
    confusion_matrix: np.ndarray
    feature_importances: Dict[str, float]


class RegimeClassifier:
    """
    Random Forest classifier for market regime prediction.
    
    Uses temporal train/test split to avoid look-ahead bias.
    """
    
    MODEL_VERSION = "1.0.0"
    DEFAULT_MODEL_PATH = Path("models/regime_classifier.pkl")
    
    def __init__(
        self,
        database_settings: DatabaseSettings,
        n_estimators: int = 100,
        max_depth: Optional[int] = 10,
        min_samples_split: int = 10,
        min_samples_leaf: int = 5,
        random_state: int = 42,
    ):
        """
        Initialize the classifier.
        
        Args:
            database_settings: Database configuration
            n_estimators: Number of trees in the forest
            max_depth: Maximum depth of trees (None = unlimited)
            min_samples_split: Minimum samples required to split
            min_samples_leaf: Minimum samples required in leaf
            random_state: Random seed for reproducibility
        """
        self.database_settings = database_settings
        self.feature_pipeline = RegimeFeaturePipeline(database_settings)
        
        # Initialize model with hyperparameters
        self.model = RandomForestClassifier(
            n_estimators=n_estimators,
            max_depth=max_depth,
            min_samples_split=min_samples_split,
            min_samples_leaf=min_samples_leaf,
            random_state=random_state,
            class_weight='balanced',  # Handle class imbalance
            n_jobs=-1,  # Use all cores
        )
        
        self.label_encoder = LabelEncoder()
        self.feature_names: List[str] = []
        self.is_trained: bool = False
        self._training_metrics: Optional[TrainingMetrics] = None
    
    def train(
        self,
        test_size: float = 0.2,
        cv_folds: int = 5,
    ) -> TrainingMetrics:
        """
        Train the classifier on historical data.
        
        Uses temporal split: oldest data for training, newest for testing.
        No shuffling to prevent look-ahead bias.
        
        Args:
            test_size: Fraction of data to use for testing (from end)
            cv_folds: Number of cross-validation folds
            
        Returns:
            TrainingMetrics with evaluation results
        """
        logger.info("Loading training data...")
        X, y = self.feature_pipeline.get_training_data()
        
        if X.empty or y.empty:
            raise ValueError("No training data available")
        
        logger.info(f"Training data: {len(X)} samples, {X.shape[1]} features")
        logger.info(f"Class distribution:\n{y.value_counts().to_string()}")
        
        # Store feature names
        self.feature_names = list(X.columns)
        
        # Encode labels
        y_encoded = self.label_encoder.fit_transform(y)
        logger.info(f"Classes: {list(self.label_encoder.classes_)}")
        
        # Temporal train/test split (no shuffling!)
        split_idx = int(len(X) * (1 - test_size))
        X_train, X_test = X.iloc[:split_idx], X.iloc[split_idx:]
        y_train, y_test = y_encoded[:split_idx], y_encoded[split_idx:]
        
        logger.info(f"Train size: {len(X_train)}, Test size: {len(X_test)}")
        
        # Train the model
        logger.info("Training Random Forest...")
        self.model.fit(X_train, y_train)
        self.is_trained = True
        
        # Evaluate on test set
        y_pred = self.model.predict(X_test)
        
        accuracy = accuracy_score(y_test, y_pred)
        f1 = f1_score(y_test, y_pred, average='macro')
        
        logger.info(f"Test Accuracy: {accuracy:.3f}")
        logger.info(f"Test F1 (macro): {f1:.3f}")
        
        # Cross-validation with time series split
        logger.info(f"Running {cv_folds}-fold time series cross-validation...")
        tscv = TimeSeriesSplit(n_splits=cv_folds)
        cv_scores = cross_val_score(
            self.model, X, y_encoded, cv=tscv, scoring='accuracy'
        )
        
        logger.info(f"CV Scores: {cv_scores}")
        logger.info(f"CV Mean: {cv_scores.mean():.3f} (+/- {cv_scores.std() * 2:.3f})")
        
        # Generate detailed classification report
        y_test_labels = self.label_encoder.inverse_transform(y_test)
        y_pred_labels = self.label_encoder.inverse_transform(y_pred)
        
        report = classification_report(y_test_labels, y_pred_labels)
        cm = confusion_matrix(y_test_labels, y_pred_labels, labels=self.label_encoder.classes_)
        
        # Feature importances
        importances = dict(zip(
            self.feature_names,
            self.model.feature_importances_
        ))
        importances = dict(sorted(importances.items(), key=lambda x: -x[1]))
        
        logger.info("Feature Importances:")
        for feat, imp in list(importances.items())[:5]:
            logger.info(f"  {feat}: {imp:.4f}")
        
        # Store metrics
        self._training_metrics = TrainingMetrics(
            accuracy=accuracy,
            f1_macro=f1,
            cv_scores=cv_scores.tolist(),
            cv_mean=cv_scores.mean(),
            cv_std=cv_scores.std(),
            classification_report=report,
            confusion_matrix=cm,
            feature_importances=importances,
        )
        
        return self._training_metrics
    
    def predict(
        self,
        X: pd.DataFrame,
    ) -> List[ClassificationResult]:
        """
        Predict regime for feature vectors.
        
        Args:
            X: DataFrame with feature columns
            
        Returns:
            List of ClassificationResult for each row
        """
        if not self.is_trained:
            raise ValueError("Model not trained. Call train() first.")
        
        # Ensure columns match training
        X = X[self.feature_names].copy()
        
        # Get predictions and probabilities
        y_pred = self.model.predict(X)
        y_proba = self.model.predict_proba(X)
        
        results = []
        for i, (pred, proba) in enumerate(zip(y_pred, y_proba)):
            regime = self.label_encoder.inverse_transform([pred])[0]
            confidence = proba.max()
            
            # Build probability dict
            proba_dict = dict(zip(
                self.label_encoder.classes_,
                proba
            ))
            
            # Build feature values dict
            feature_dict = dict(X.iloc[i])
            
            results.append(ClassificationResult(
                regime=regime,
                confidence=confidence,
                probabilities=proba_dict,
                features_used=feature_dict,
            ))
        
        return results
    
    def predict_current(self) -> ClassificationResult:
        """
        Predict regime for the current market state.
        
        Returns:
            ClassificationResult for today
        """
        # Build feature matrix for today
        df = self.feature_pipeline.build_feature_matrix(
            start_date=date.today() - pd.Timedelta(days=300),  # Need lookback for percentiles
            end_date=date.today(),
            include_labels=False,
        )
        
        if df.empty:
            raise ValueError("No current data available")
        
        # Get the latest row
        latest = df.iloc[[-1]]
        
        # Extract features
        X = latest[self.feature_names].copy()
        
        # Handle any NaN by forward-filling
        X = X.ffill(axis=1)
        
        results = self.predict(X)
        return results[0]
    
    def save(self, path: Optional[Path] = None) -> None:
        """
        Save trained model to disk.
        
        Args:
            path: Path to save model (default: models/regime_classifier.pkl)
        """
        if not self.is_trained:
            raise ValueError("Model not trained. Call train() first.")
        
        path = path or self.DEFAULT_MODEL_PATH
        path.parent.mkdir(parents=True, exist_ok=True)
        
        model_data = {
            'version': self.MODEL_VERSION,
            'model': self.model,
            'label_encoder': self.label_encoder,
            'feature_names': self.feature_names,
            'training_metrics': self._training_metrics,
        }
        
        with open(path, 'wb') as f:
            pickle.dump(model_data, f)
        
        logger.info(f"Model saved to {path}")
    
    def load(self, path: Optional[Path] = None) -> None:
        """
        Load trained model from disk.
        
        Args:
            path: Path to load model from
        """
        path = path or self.DEFAULT_MODEL_PATH
        
        if not path.exists():
            raise FileNotFoundError(f"Model file not found: {path}")
        
        with open(path, 'rb') as f:
            model_data = pickle.load(f)
        
        # Check version compatibility
        saved_version = model_data.get('version', 'unknown')
        if saved_version != self.MODEL_VERSION:
            logger.warning(
                f"Model version mismatch: saved={saved_version}, current={self.MODEL_VERSION}"
            )
        
        self.model = model_data['model']
        self.label_encoder = model_data['label_encoder']
        self.feature_names = model_data['feature_names']
        self._training_metrics = model_data.get('training_metrics')
        self.is_trained = True
        
        logger.info(f"Model loaded from {path}")
    
    def get_feature_importance_report(self) -> str:
        """Generate a human-readable feature importance report."""
        if self._training_metrics is None:
            return "No training metrics available"
        
        lines = ["Feature Importance Ranking:", "=" * 40]
        for i, (feat, imp) in enumerate(self._training_metrics.feature_importances.items(), 1):
            bar = "#" * int(imp * 50)
            lines.append(f"{i:2d}. {feat:25s} {imp:.4f} {bar}")
        
        return "\n".join(lines)


# =============================================================================
# CLI for training and evaluation
# =============================================================================

if __name__ == "__main__":
    from macro_mechanics.config import Config
    
    config = Config()
    
    print("\n" + "="*70)
    print("TRAINING REGIME CLASSIFIER")
    print("="*70)
    
    classifier = RegimeClassifier(config.database)
    
    # Train the model
    metrics = classifier.train(test_size=0.2, cv_folds=5)
    
    print("\n" + "="*70)
    print("TRAINING RESULTS")
    print("="*70)
    
    print(f"\nTest Accuracy: {metrics.accuracy:.3f}")
    print(f"Test F1 (macro): {metrics.f1_macro:.3f}")
    print(f"CV Mean Accuracy: {metrics.cv_mean:.3f} (+/- {metrics.cv_std * 2:.3f})")
    
    print("\nClassification Report:")
    print(metrics.classification_report)
    
    print("\nConfusion Matrix:")
    print(metrics.confusion_matrix)
    
    print("\n" + classifier.get_feature_importance_report())
    
    # Save the model
    classifier.save()
    
    print("\n" + "="*70)
    print("MODEL SAVED")
    print("="*70)

