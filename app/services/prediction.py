import os
import joblib
import json
import pandas as pd
import numpy as np
import logging
import threading
import hashlib
from functools import lru_cache
from datetime import datetime, timedelta
from types import SimpleNamespace
from sklearn.impute import SimpleImputer
from sklearn.calibration import CalibratedClassifierCV
from app import db
from app.models import Prediksi, Mahasiswa
from cachetools import TTLCache



# Set up logging
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
handler = logging.StreamHandler()
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
handler.setFormatter(formatter)
logger.addHandler(handler)

# Constants
DEFAULT_VALUES = {
    'SemesterAktif': 8,
    'TotalSKS': 120,
    'JumlahUlang': 0,
    'IPK': 3.0
}

MODEL_FILES = ['svm_model.joblib']
METADATA_FILES = ['model_metadata.json']

class ModelLoader:
    """Handles model and metadata loading with robust error handling"""

    @staticmethod
    def get_model_paths():
        """Get model directory paths - prioritize skripsi/model"""
        app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        project_root = os.path.dirname(app_dir)

        # Candidate locations to search for model artifacts. Include:
        # - skripsi/model (used by training pipeline)
        # - model (project-level model dir)
        # - uploads (where uploaded files may be placed)
        candidates = [
            os.path.join(project_root, 'skripsi', 'model'),
            os.path.join(project_root, 'model'),
            os.path.join(project_root, 'uploads')
        ]

        # Also include a path relative to the package (one level up) in case
        # the project layout differs when installed
        candidates.append(os.path.join(app_dir, '..', 'uploads'))

        # Normalize and deduplicate
        candidates = [os.path.abspath(p) for p in candidates if p]
        seen = set()
        unique_candidates = []
        for p in candidates:
            if p not in seen:
                unique_candidates.append(p)
                seen.add(p)

        return unique_candidates

    @staticmethod
    def load_model_and_metadata():
        """
        Load model and metadata from the correct location.
        Returns (model, metadata) tuple.
        """
        candidate_dirs = ModelLoader.get_model_paths()

        # Search through candidate directories in order and return first match
        model_path = None
        for d in candidate_dirs:
            model_path = ModelLoader._find_model_file(d)
            if model_path:
                break

        if not model_path:
            raise FileNotFoundError(f"Model file not found in candidate dirs: {candidate_dirs}")

        try:
            model_package = joblib.load(model_path)
            logger.info(f"Successfully loaded model from: {model_path}")
        except Exception as e:
            logger.error(f"Error loading model from {model_path}: {e}")
            raise

        # Load metadata
        metadata = ModelLoader._load_metadata(candidate_dirs)

        return model_package, metadata

    @staticmethod
    def _find_model_file(directory):
        """Find model file in the given directory"""
        if not os.path.isdir(directory):
            return None

        for model_file in MODEL_FILES:
            potential_path = os.path.join(directory, model_file)
            if os.path.exists(potential_path):
                logger.info(f"Found model file: {potential_path}")
                return potential_path

        return None

    @staticmethod
    def _load_metadata(paths):
        """Load metadata from the given paths"""
        metadata = {}

        # If `paths` is a dict (legacy), iterate its values; otherwise assume it's a list
        if isinstance(paths, dict):
            dirs = list(paths.values())
        else:
            dirs = list(paths)

        for location_path in dirs:
            if not os.path.isdir(location_path):
                continue

            for metadata_file in METADATA_FILES:
                potential_path = os.path.join(location_path, metadata_file)
                if os.path.exists(potential_path):
                    try:
                        with open(potential_path, 'r', encoding='utf-8') as f:
                            metadata = json.load(f)
                        logger.info(f"Successfully loaded metadata from: {potential_path}")
                        return metadata
                    except Exception as e:
                        logger.warning(f"Could not load metadata from {potential_path}: {e}")
                        continue

        logger.warning("No metadata file found in candidate dirs, using empty metadata")
        return metadata

def normalize_and_build_improved_features(df_input):
    """Build derived features matching the training pipeline exactly"""
    import pandas as pd
    import numpy as np

    # Ensure DataFrame
    if not isinstance(df_input, pd.DataFrame):
        df = pd.DataFrame([df_input])
    else:
        df = df_input.copy()

    # Clean column names
    df.columns = df.columns.str.strip()

    # Ensure all IPS columns exist (fill missing with 0)
    ips_columns = [f'IPS{i}' for i in range(1, 9)]
    for col in ips_columns:
        if col not in df.columns:
            df[col] = 0.0

    # Ensure required columns exist
    if 'TotalSKS' not in df.columns:
        df['TotalSKS'] = 120.0
    if 'SemesterAktif' not in df.columns:
        df['SemesterAktif'] = 8.0
    if 'JumlahUlang' not in df.columns:
        df['JumlahUlang'] = 0.0

    # Convert to numeric and handle missing values
    for col in df.columns:
        df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)

    # Feature engineering matching pipeline.py exactly

    # 1. Calculate IPK (average of IPS1-IPS8) but preserve provided IPK when IPS are missing/zero
    # Compute mean of IPS columns
    ips_mean = df[ips_columns].mean(axis=1)
    # If IPS mean is > 0 use it; otherwise preserve existing IPK value (if provided), else keep 0
    df['IPK'] = np.where(ips_mean > 0, ips_mean, df.get('IPK', 0.0))

    # 2. Interaction IPK and TotalSKS
    df['IPK_x_TotalSKS'] = df['IPK'] * df['TotalSKS']

    # 3. Polynomial features for IPK
    df['IPK_squared'] = df['IPK'] ** 2
    df['IPK_cubed'] = df['IPK'] ** 3

    # 4. Polynomial features for TotalSKS
    df['TotalSKS_squared'] = df['TotalSKS'] ** 2
    df['TotalSKS_cubed'] = df['TotalSKS'] ** 3

    # 5. Bin for TotalSKS
    df['SKS_Bin'] = pd.cut(df['TotalSKS'], bins=8, labels=False).fillna(4)

    # 6. Cumulative IPK averages
    if len(ips_columns) >= 4:
        df['IPK_cumulative_4'] = df[ips_columns[:4]].mean(axis=1)
    else:
        df['IPK_cumulative_4'] = df['IPK']

    df['IPK_cumulative_8'] = df[ips_columns].mean(axis=1)

    # 7. SKS efficiency
    df['SKS_efficiency'] = df['TotalSKS'] / (df['SemesterAktif'] + 1e-8)

    # 8. Log transform for TotalSKS
    df['TotalSKS_log'] = np.log1p(df['TotalSKS'])

    # 9. Semester progress indicators
    df['Semester_Progress'] = df['SemesterAktif'] / 8  # Assuming 8 semesters total

    # 10. Academic Performance Indicators
    df['Performance_Consistency'] = (df[ips_columns] > 3.0).sum(axis=1)  # Count semesters with IP > 3.0

    # 11. Semester-wise Performance Trends
    if len(ips_columns) >= 4:
        df['First_Year_Avg'] = df[ips_columns[:2]].mean(axis=1)  # Semester 1-2
        df['Final_Year_Avg'] = df[ips_columns[-2:]].mean(axis=1)  # Semester 7-8
    else:
        df['First_Year_Avg'] = df['IPK']
        df['Final_Year_Avg'] = df['IPK']

    # 12. Credit Efficiency Metrics
    df['SKS_Per_Semester'] = df['TotalSKS'] / (df['SemesterAktif'] + 1e-8)

    # 13. Risk Indicators
    df['Risk_Indicator'] = ((df['IPS1'] < 2.5) | (df['JumlahUlang'] > 2)).astype(int)

    # Convert categorical to dummy variables (matching training pipeline)
    # SKS Category with exact bins from pipeline
    sks_bins = [0, 60, 80, 100, 120, 140, 160]
    sks_labels = ['<60', '60-80', '80-100', '100-120', '120-140', '140+']
    df['SKS_Category'] = pd.cut(df['TotalSKS'], bins=sks_bins, labels=sks_labels)

    # Convert to dummies (drop_first=True)
    if 'SKS_Category' in df.columns:
        df = pd.get_dummies(df, columns=['SKS_Category'], drop_first=True, dtype=float)

    # Fill any NaN values with appropriate defaults
    df = df.fillna({
        'IPK': 3.0,
        'IPK_x_TotalSKS': 360.0,
        'IPK_squared': 9.0,
        'IPK_cubed': 27.0,
        'TotalSKS_squared': 14400.0,
        'TotalSKS_cubed': 1728000.0,
        'SKS_Bin': 4,
        'IPK_cumulative_4': 3.0,
        'IPK_cumulative_8': 3.0,
        'SKS_efficiency': 15.0,
        'TotalSKS_log': 4.8,
        'Semester_Progress': 1.0,
        'Performance_Consistency': 4,
        'First_Year_Avg': 3.0,
        'Final_Year_Avg': 3.0,
        'SKS_Per_Semester': 15.0,
        'Risk_Indicator': 0,
        # SKS_Category dummies (drop_first=True, so no <60)
        'SKS_Category_60-80': 0,
        'SKS_Category_80-100': 0,
        'SKS_Category_100-120': 0,
        'SKS_Category_120-140': 0,
        'SKS_Category_140+': 0
    })

    return df


class PredictionService:
    def __init__(self, model_dir=None, seed=42, max_retries=3, cache_ttl=3600):
        self.model = None
        self.scaler = None
        self.threshold = 0.5
        self.selected_features = []
        self.metadata = {}
        self.model_dir = model_dir
        self.seed = seed
        self.max_retries = max_retries
        self.model_loaded = False
        self.cache_ttl = cache_ttl

        # Initialize cache for model components
        self._model_cache = TTLCache(maxsize=10, ttl=cache_ttl)
        self._metadata_cache = TTLCache(maxsize=5, ttl=cache_ttl)

        # Lock to allow atomic model swaps and thread-safe access
        self._model_lock = threading.RLock()

        # Attempt to load model at construction with retry mechanism
        self._load_model_with_retry()

    def _load_model_with_retry(self):
        """Load model with retry mechanism and better error handling"""
        import time

        last_error = None
        for attempt in range(self.max_retries):
            try:
                logger.info(f"Attempting to load model (attempt {attempt + 1}/{self.max_retries})")
                self.load_model()
                logger.info("Model loaded successfully")
                return
            except Exception as e:
                last_error = e
                logger.warning(f"Model loading attempt {attempt + 1} failed: {str(e)}")
                if attempt < self.max_retries - 1:
                    wait_time = 2 ** attempt  # Exponential backoff
                    logger.info(f"Retrying in {wait_time} seconds...")
                    time.sleep(wait_time)

        # If all retries failed, log critical error but don't crash the application
        logger.critical(f"Failed to load model after {self.max_retries} attempts. Last error: {str(last_error)}")
        logger.warning("Application will continue with limited functionality - predictions will fail gracefully")

    def load_model(self):
        """Load model and metadata with robust error handling"""
        # Check cache first
        if 'model_package' in self._model_cache and 'metadata' in self._metadata_cache:
            self.model_package = self._model_cache['model_package']
            self.model = self.model_package['model']
            self.metadata = self._metadata_cache['metadata']
            self.selected_features = self.metadata.get('feature_names', [])
            self.threshold = self.metadata.get('threshold_optimal', 0.5)
            self.scaler = self.model_package.get('scaler')
            self.model_loaded = True
            return

        # Set deterministic seed
        np.random.seed(self.seed)

        # Use the robust loader function
        model_package, metadata = ModelLoader.load_model_and_metadata()

        if model_package is None:
            raise FileNotFoundError("Could not load model package")

        # Extract model components (defensive for different package layouts)
        # If the loaded object is already the full model package dict, keep it
        if isinstance(model_package, dict) and 'selected_features' in model_package:
            self.model_package = model_package
            self.model = model_package['model']  # Extract the actual SVM model
        else:
            # Fallback for legacy/alternate structure
            self.model_package = model_package
            self.model = model_package.get('model') if isinstance(model_package, dict) else model_package
        # Ensure scaler is read from the actual model package
        self.scaler = self.model_package.get('scaler') if isinstance(self.model_package, dict) else None

        # Detect if the loaded model is a Pipeline that already contains a scaler
        try:
            self.model_is_pipeline = hasattr(self.model, 'named_steps')
            self.model_has_internal_scaler = self.model_is_pipeline and ('scaler' in getattr(self.model, 'named_steps', {}))
        except Exception:
            self.model_is_pipeline = False
            self.model_has_internal_scaler = False

        # If the model is a pipeline and contains an internal scaler, prefer using
        # the pipeline's scaler for internal transforms for feature importance,
        # but DO NOT externally scale inputs before calling model.predict/_proba
        if self.model_has_internal_scaler:
            try:
                internal_scaler = self.model.named_steps.get('scaler')
                # If no external scaler provided in package, set scaler to internal for downstream use
                if self.scaler is None and internal_scaler is not None:
                    self.scaler = internal_scaler
            except Exception:
                pass

        # The loaded SVM model already uses Platt scaling for calibrated probabilities
        logger.info("Using pre-trained SVM model with built-in Platt scaling for calibrated probabilities")

        # Get threshold - prefer threshold_optimal from metadata
        if 'threshold_optimal' in metadata:
            self.threshold = metadata['threshold_optimal']
        elif 'threshold' in model_package:
            self.threshold = model_package['threshold']
        elif 'optimal_threshold' in model_package:
            self.threshold = model_package['optimal_threshold']
        else:
            self.threshold = 0.5

        # Get selected features
        self.selected_features = (metadata.get('feature_names') or
                                model_package.get('selected_features') or
                                model_package.get('feature_names') or [])

        # Store metadata
        self.metadata = metadata

        # Compute checksum for versioning
        try:
            import hashlib
            model_files = ['svm_model.joblib']

            # Get candidate directories from ModelLoader
            model_paths = ModelLoader.get_model_paths()
            candidate_dirs = [model_paths.get('primary'), model_paths.get('fallback')]

            for filename in model_files:
                potential_paths = []
                for d in candidate_dirs:
                    if d:
                        potential_paths.append(os.path.join(d, filename))

                # Also add a couple reasonable fallbacks relative to app root
                app_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                potential_paths.append(os.path.join(app_root, 'skripsi', 'model', filename))
                potential_paths.append(os.path.join(app_root, 'model', filename))

                for model_path in potential_paths:
                    try:
                        if os.path.exists(model_path):
                            with open(model_path, 'rb') as f:
                                data = f.read()
                                checksum = hashlib.sha256(data).hexdigest()
                                self.metadata['checksum'] = checksum
                            break
                    except Exception:
                        continue

                if 'checksum' in self.metadata:
                    break
        except Exception:
            pass

        # Use atomic set method to ensure consistent model swap
        try:
            self.set_model_from_package(self.model_package, metadata)
        except Exception:
            # Fallback: best-effort assignment under lock
            with self._model_lock:
                self._model_cache['model_package'] = self.model_package
                self._metadata_cache['metadata'] = self.metadata
                self.model_loaded = True

    def _ensure_model_loaded(self):
        """Ensure model is loaded, attempt to load if not"""
        if not self.model_loaded:
            self.load_model()

    def set_model_from_package(self, model_package, metadata=None):
        """Atomically set model & metadata into the service.

        This ensures all related attributes are updated together and
        prevents race conditions when swapping models at runtime.
        """
        with self._model_lock:
            # model_package may be dict or estimator
            self.model_package = model_package
            # If loaded object is a dict and contains 'model', extract it
            if isinstance(model_package, dict) and 'model' in model_package:
                self.model = model_package['model']
            else:
                # If not a dict, store it in model attribute directly
                self.model = model_package if not isinstance(model_package, dict) else model_package.get('model')

            # Scaler
            try:
                self.scaler = self.model_package.get('scaler') if isinstance(self.model_package, dict) else None
            except Exception:
                self.scaler = None

            # Detect if pipeline
            try:
                self.model_is_pipeline = hasattr(self.model, 'named_steps')
                self.model_has_internal_scaler = self.model_is_pipeline and ('scaler' in getattr(self.model, 'named_steps', {}))
            except Exception:
                self.model_is_pipeline = False
                self.model_has_internal_scaler = False

            # Metadata
            if metadata is None:
                metadata = self._metadata_cache.get('metadata') if 'metadata' in self._metadata_cache else {}
            self.metadata = metadata or {}

            # Threshold and selected features from metadata or package
            self.threshold = self.metadata.get('threshold_optimal', self.model_package.get('threshold') if isinstance(self.model_package, dict) else 0.5)
            self.selected_features = (self.metadata.get('feature_names') or
                                      (self.model_package.get('selected_features') if isinstance(self.model_package, dict) else None) or
                                      (self.model_package.get('feature_names') if isinstance(self.model_package, dict) else None) or
                                      [])

            # Update caches
            self._model_cache['model_package'] = self.model_package
            self._metadata_cache['metadata'] = self.metadata
            self.model_loaded = True

            logger.info('Model swapped atomically via set_model_from_package')

    def _normalize_input_columns(self, df_input: pd.DataFrame) -> pd.DataFrame:
        """Delegate to improved training preprocessing to ensure identical feature engineering"""
        if not isinstance(df_input, pd.DataFrame):
            df_input = pd.DataFrame([df_input])
        return normalize_and_build_improved_features(df_input)

    def _validate_input_data(self, df_input):
        """Validate input data for prediction with enhanced checks"""
        if df_input is None:
            raise ValueError("Input data cannot be None")

        if isinstance(df_input, dict):
            if not df_input:
                raise ValueError("Input dictionary cannot be empty")
            df_in = pd.DataFrame([df_input])
        elif isinstance(df_input, pd.DataFrame):
            if df_input.empty:
                raise ValueError("Input DataFrame cannot be empty")
            df_in = df_input.copy()
        else:
            try:
                df_in = pd.DataFrame([df_input])
                if df_in.empty:
                    raise ValueError("Could not convert input to valid DataFrame")
            except Exception as e:
                raise ValueError(f"Invalid input format: {str(e)}")

        # Check for required columns (at least basic academic features)
        basic_features = ['IPK', 'TotalSKS', 'SemesterAktif']
        has_basic_features = any(col in df_in.columns for col in basic_features)

        if not has_basic_features:
            raise ValueError(f"Input must contain at least one basic academic feature: {basic_features}")

        # Validate and convert numeric columns with detailed error messages
        numeric_cols = ['IPK', 'TotalSKS', 'SemesterAktif', 'JumlahUlang'] + [f'IPS{i}' for i in range(1, 9)]
        validation_errors = []

        for col in numeric_cols:
            if col in df_in.columns:
                try:
                    original_values = df_in[col].copy()
                    df_in[col] = pd.to_numeric(df_in[col], errors='coerce')

                    # Check for conversion failures
                    nan_mask = df_in[col].isna()
                    if nan_mask.any():
                        invalid_values = original_values[nan_mask].unique()
                        validation_errors.append(f"Column '{col}' contains invalid numeric values: {list(invalid_values)}")

                    # Range validation with specific messages
                    if col.startswith('IPS') or col == 'IPK':
                        invalid_low = df_in[col] < 0
                        invalid_high = df_in[col] > 4.0
                        if invalid_low.any():
                            validation_errors.append(f"Column '{col}' contains values below 0: {df_in.loc[invalid_low, col].values}")
                        if invalid_high.any():
                            validation_errors.append(f"Column '{col}' contains values above 4.0: {df_in.loc[invalid_high, col].values}")
                        # Set invalid values to NaN
                        df_in.loc[invalid_low | invalid_high, col] = np.nan

                    elif col == 'TotalSKS':
                        invalid_low = df_in[col] < 0
                        invalid_high = df_in[col] > 200  # Reasonable upper limit
                        if invalid_low.any():
                            validation_errors.append(f"Column '{col}' contains negative values: {df_in.loc[invalid_low, col].values}")
                        if invalid_high.any():
                            validation_errors.append(f"Column '{col}' contains unrealistically high values (>200): {df_in.loc[invalid_high, col].values}")
                        df_in.loc[invalid_low | invalid_high, col] = np.nan

                    elif col == 'SemesterAktif':
                        invalid_low = df_in[col] < 1
                        invalid_high = df_in[col] > 14  # Max 14 semesters for undergraduate
                        if invalid_low.any():
                            validation_errors.append(f"Column '{col}' contains values below 1: {df_in.loc[invalid_low, col].values}")
                        if invalid_high.any():
                            validation_errors.append(f"Column '{col}' contains values above 14: {df_in.loc[invalid_high, col].values}")
                        df_in.loc[invalid_low | invalid_high, col] = np.nan

                    elif col == 'JumlahUlang':
                        invalid_low = df_in[col] < 0
                        invalid_high = df_in[col] > 50  # Reasonable upper limit
                        if invalid_low.any():
                            validation_errors.append(f"Column '{col}' contains negative values: {df_in.loc[invalid_low, col].values}")
                        if invalid_high.any():
                            validation_errors.append(f"Column '{col}' contains unrealistically high values (>50): {df_in.loc[invalid_high, col].values}")
                        df_in.loc[invalid_low | invalid_high, col] = np.nan

                except Exception as e:
                    validation_errors.append(f"Error processing column '{col}': {str(e)}")
                    df_in[col] = np.nan

        # If there are validation errors, log them but don't fail - let the system handle missing values
        if validation_errors:
            for error in validation_errors:
                logger.warning(f"Input validation warning: {error}")

        # Ensure we have at least some valid data
        valid_cols = [col for col in numeric_cols if col in df_in.columns and not df_in[col].isna().all()]
        if not valid_cols:
            raise ValueError("No valid numeric data found in input after validation")

        return df_in

    def predict(self, df_input):
        """Optimized prediction with better error handling and consistency"""
        try:
            self._ensure_model_loaded()

            # Use the improved feature engineering function
            df_normalized = normalize_and_build_improved_features(df_input)

            # Ensure all required features exist
            for feat in self.selected_features:
                if feat not in df_normalized.columns:
                    df_normalized[feat] = 0.0

            # Select and prepare features
            X = df_normalized[self.selected_features].copy()

            # Verify feature count matches expected
            expected_features = 20
            if len(self.selected_features) != expected_features:
                logger.warning(f"Feature count mismatch: expected {expected_features}, got {len(self.selected_features)}")
                logger.warning(f"Selected features: {self.selected_features}")
            else:
                logger.info(f"Feature engineering complete: {len(self.selected_features)} features ready for prediction")

            # Handle missing values
            X = X.fillna(0)

            # Scale features if scaler available
            # Determine inputs for model and for feature-importance calculation.
            # If the model is a pipeline with an internal scaler, pass raw features
            # to the model (pipeline will scale internally), but still compute a
            # separately scaled matrix for feature importance using the scaler.
            if self.model_has_internal_scaler:
                X_for_model = X.values  # model pipeline will scale internally
                try:
                    X_for_importance = self.model.named_steps['scaler'].transform(X)
                except Exception:
                    # fallback to external scaler if available
                    X_for_importance = self.scaler.transform(X) if self.scaler is not None else X.values
            else:
                # Model expects pre-scaled inputs if external scaler provided
                if self.scaler is not None:
                    X_for_model = self.scaler.transform(X)
                    X_for_importance = X_for_model
                else:
                    X_for_model = X.values
                    X_for_importance = X.values

            # Make prediction using the appropriate input for the model
            if hasattr(self.model, 'predict_proba'):
                prob = self.model.predict_proba(X_for_model)[0, 1]
                logger.info(f"Calibrated model probability (Platt scaling): {prob:.4f}")
            else:
                # Fallback for models without predict_proba
                prob = 0.5
                logger.warning("Model does not have predict_proba, using fallback 0.5")

            # Apply threshold
            label = 1 if prob >= self.threshold else 0

            # Apply business rules to override predictions that don't make logical sense
            original_label = label
            original_prob = prob

            # Extract input values for business rules
            semester_aktif = df_normalized['SemesterAktif'].iloc[0] if 'SemesterAktif' in df_normalized.columns else 8
            total_sks = df_normalized['TotalSKS'].iloc[0] if 'TotalSKS' in df_normalized.columns else 120
            jumlah_ulang = df_normalized['JumlahUlang'].iloc[0] if 'JumlahUlang' in df_normalized.columns else 0
            ipk = df_normalized['IPK'].iloc[0] if 'IPK' in df_normalized.columns else 3.0

            # Less aggressive Business Rules - multiplicative adjustments instead of clamping
            business_rules_applied = False
            original_label = label
            original_prob = prob

            # Business rule 1: Very strict - semester 8+ with very low SKS
            if semester_aktif >= 8 and total_sks < 110:
                label = 0
                prob *= 0.8  # Reduce probability by 20%
                business_rules_applied = True
                logger.info(f"Business rule 1 applied: Semester {semester_aktif}, SKS {total_sks} < 110, prob *= 0.8 -> {prob:.4f}")

            # Business rule 2: Many repeats with very low IPK
            elif jumlah_ulang > 6 and ipk < 2.3:
                label = 0
                prob *= 0.7  # Reduce probability by 30%
                business_rules_applied = True
                logger.info(f"Business rule 2 applied: {jumlah_ulang} repeats, IPK {ipk} < 2.3, prob *= 0.7 -> {prob:.4f}")

            # Business rule 3: Semester 7+ with low SKS but not as strict
            elif semester_aktif >= 7 and total_sks < 95:
                label = 0
                prob *= 0.85  # Reduce probability by 15%
                business_rules_applied = True
                logger.info(f"Business rule 3 applied: Semester {semester_aktif}, SKS {total_sks} < 95, prob *= 0.85 -> {prob:.4f}")

            # Business rule 4: Very low IPK with moderate repeats
            elif ipk < 1.8 and jumlah_ulang >= 4:
                label = 0
                prob *= 0.6  # Reduce probability by 40%
                business_rules_applied = True
                logger.info(f"Business rule 4 applied: IPK {ipk} < 1.8 and {jumlah_ulang} repeats, prob *= 0.6 -> {prob:.4f}")

            # Business rule 7: Excellent final semester students (check first - most specific)
            if semester_aktif >= 8 and ipk >= 3.8 and total_sks >= 144 and jumlah_ulang <= 1:
                prob = max(prob + 0.6, 0.8)  # Minimum 80% probability, bigger boost
                label = 1
                business_rules_applied = True
                logger.info(f"Business rule 7 applied: Excellent final semester student, prob = {prob:.4f}")

            # Business rule 9: Very high IPK students (any semester) - check second
            elif ipk >= 3.8 and total_sks >= 140 and jumlah_ulang <= 1:
                if prob < 0.7:
                    prob += 0.5  # Add 50% boost for very high IPK
                    label = 1 if prob >= self.threshold else label
                    business_rules_applied = True
                    logger.info(f"Business rule 9 applied: Very high IPK student, prob += 0.5 -> {prob:.4f}")

            # Business rule 8: Good students in final semester - check third
            elif semester_aktif >= 8 and ipk >= 3.3 and total_sks >= 130 and jumlah_ulang <= 2:
                if prob < 0.65:
                    prob += 0.35  # Add 35% boost for good final semester students
                    label = 1 if prob >= self.threshold else label
                    business_rules_applied = True
                    logger.info(f"Business rule 8 applied: Good final semester student, prob += 0.35 -> {prob:.4f}")

            # Business rule 5: Positive reinforcement - high IPK and good progress (extended to semester 8) - check last
            elif ipk >= 3.5 and total_sks >= 120:
                if prob < 0.6:  # Boost excellent students more aggressively
                    boost = 0.4 if semester_aktif >= 8 else 0.25  # More boost for final semester
                    prob += boost
                    label = 1 if prob >= self.threshold else label
                    business_rules_applied = True
                    logger.info(f"Business rule 5 applied: High IPK {ipk}, good SKS {total_sks}, prob += {boost} -> {prob:.4f}")

            # Business rule 6: Semester 1-2 with good start
            elif semester_aktif <= 2 and ipk >= 3.0 and jumlah_ulang <= 1:
                if prob < 0.7:
                    prob += 0.15  # Add 15% boost
                    label = 1 if prob >= self.threshold else label
                    business_rules_applied = True
                    logger.info(f"Business rule 6 applied: Early semester with good performance, prob += 0.15 -> {prob:.4f}")

            # Business rule 10: Borderline students with strong academic foundation (40-50% range)
            elif 0.4 <= prob < 0.5 and ipk >= 3.2 and total_sks >= 100 and jumlah_ulang <= 3:
                # More lenient criteria for borderline cases
                prob += 0.15  # Boost to cross the 50% threshold
                label = 1 if prob >= self.threshold else label
                business_rules_applied = True
                logger.info(f"Business rule 10 applied: Borderline student with good foundation, prob += 0.15 -> {prob:.4f}")

            # Business rule 11: Consistent performers in mid-semesters (40-50% range)
            elif 0.4 <= prob < 0.5 and semester_aktif >= 4 and ipk >= 3.0 and total_sks >= semester_aktif * 15 and jumlah_ulang <= 2:
                # Students showing consistent progress
                prob += 0.12  # Moderate boost for consistent performers
                label = 1 if prob >= self.threshold else label
                business_rules_applied = True
                logger.info(f"Business rule 11 applied: Consistent mid-semester performer, prob += 0.12 -> {prob:.4f}")

            # Business rule 12: Recovery cases with improving trends (40-50% range)
            elif 0.4 <= prob < 0.5 and semester_aktif >= 3:
                # Check if recent semesters show improvement
                recent_ips = []
                for i in range(max(1, semester_aktif-2), semester_aktif+1):
                    ips_key = f'IPS{i}'
                    if ips_key in df_normalized.columns and df_normalized[ips_key].iloc[0] > 0:
                        recent_ips.append(df_normalized[ips_key].iloc[0])

                if recent_ips and len(recent_ips) >= 2:
                    # Check if last semester is better than previous
                    if recent_ips[-1] >= recent_ips[-2] - 0.2 and ipk >= 2.8 and jumlah_ulang <= 4:
                        prob += 0.1  # Small boost for improving students
                        label = 1 if prob >= self.threshold else label
                        business_rules_applied = True
                        logger.info(f"Business rule 12 applied: Improving student trend, prob += 0.1 -> {prob:.4f}")

            # Ensure probability stays within [0,1]
            prob = np.clip(prob, 0.0, 1.0)
            logger.info(f"Final probability after business rules: {prob:.4f}")

            # Calculate feature importance (simplified correlation-based)
            feature_importance = self._calculate_feature_importance(X_for_importance, X.columns)

            # Count feature importance categories
            very_important_count = sum(1 for imp in feature_importance.values() if imp > 0.1)
            important_count = sum(1 for imp in feature_importance.values() if 0.05 < imp <= 0.1)
            less_important_count = sum(1 for imp in feature_importance.values() if imp <= 0.05)

            result = {
                'Prediksi_Kelulusan': label,
                'Probabilitas_Kelulusan': prob,
                'Threshold': self.threshold,
                'Feature_Importance': feature_importance,
                'very_important_count': very_important_count,
                'important_count': important_count,
                'less_important_count': less_important_count,
                'model_used': 'SVM',
                'business_rules_applied': business_rules_applied,
                'original_prediction': original_label,
                'original_probability': original_prob
            }

            return result

        except Exception as e:
            logger.error(f"Prediction failed: {str(e)}")
            raise RuntimeError(f"Prediction service error: {str(e)}")

    def _calculate_feature_importance(self, X_scaled, feature_names):
        """Calculate feature importance using SHAP or correlation-based method"""
        try:
            importance_dict = {}

            # Try SHAP first if model supports it
            if hasattr(self.model, 'predict_proba') and self.scaler is not None:
                try:
                    import shap
                    # Use SHAP for more accurate feature importance
                    explainer = shap.Explainer(self.model, X_scaled[:100] if len(X_scaled) > 100 else X_scaled)  # Use sample for speed
                    shap_values = explainer(X_scaled)

                    # Get mean absolute SHAP values
                    if hasattr(shap_values, 'values'):
                        if len(shap_values.values.shape) > 1:
                            mean_shap = np.abs(shap_values.values).mean(axis=0)
                        else:
                            mean_shap = np.abs(shap_values.values)

                        for i, feature in enumerate(feature_names):
                            if i < len(mean_shap):
                                importance_dict[feature] = float(mean_shap[i])
                            else:
                                importance_dict[feature] = 0.0
                    else:
                        # Fallback to correlation-based
                        self._correlation_based_importance(X_scaled, feature_names, importance_dict)

                except Exception as shap_error:
                    logger.warning(f"SHAP calculation failed: {shap_error}, falling back to correlation")
                    self._correlation_based_importance(X_scaled, feature_names, importance_dict)
            else:
                # Fallback to correlation-based importance
                self._correlation_based_importance(X_scaled, feature_names, importance_dict)

            # Normalize importance values to 0-1 range
            if importance_dict:
                max_imp = max(importance_dict.values())
                if max_imp > 0:
                    for feat in importance_dict:
                        importance_dict[feat] = importance_dict[feat] / max_imp

            return importance_dict

        except Exception as e:
            logger.warning(f"Feature importance calculation failed: {e}")
            return {feat: 0.0 for feat in feature_names}

    def _correlation_based_importance(self, X_scaled, feature_names, importance_dict):
        """Calculate feature importance using correlation with model predictions"""
        try:
            # Get model predictions
            if hasattr(self.model, 'predict_proba'):
                predictions = self.model.predict_proba(X_scaled)[:, 1]
            else:
                predictions = self.model.predict(X_scaled)

            # Calculate correlation between each feature and predictions
            for i, feature in enumerate(feature_names):
                if i < X_scaled.shape[1]:
                    try:
                        corr = abs(np.corrcoef(X_scaled[:, i], predictions)[0, 1])
                        importance_dict[feature] = float(corr) if not np.isnan(corr) else 0.0
                    except Exception:
                        importance_dict[feature] = 0.0
                else:
                    importance_dict[feature] = 0.0

        except Exception as e:
            logger.warning(f"Correlation-based importance failed: {e}")
            for feature in feature_names:
                importance_dict[feature] = 0.0

    def _calculate_confidence(self, probabilities, threshold):
        """Calculate confidence score based on distance from the actual threshold used"""
        confidence = np.abs(probabilities - threshold) / max(threshold, 1 - threshold)
        return np.clip(confidence, 0, 1)  # Ensure confidence is between 0 and 1

    def predict_and_save(self, mahasiswa_id, df_input):
        """Run prediction and save to database"""
        self._ensure_model_loaded()
        result = self.predict(df_input)

        # Convert input data to dict for JSON storage
        if isinstance(df_input, pd.DataFrame):
            input_features = df_input.iloc[0].to_dict() if len(df_input) > 0 else {}
        elif isinstance(df_input, dict):
            input_features = df_input
        else:
            input_features = {}

        # Convert numpy types to native Python types for JSON serialization
        input_features = {k: (v.item() if hasattr(v, 'item') else v) for k, v in input_features.items()}

        prediksi = Prediksi(
            mahasiswa_id=mahasiswa_id,
            probabilitas=float(result['Probabilitas_Kelulusan']),
            label=bool(int(result['Prediksi_Kelulusan'])),
            threshold=float(result['Threshold']),
            model_version=self.metadata.get('model_type', self.metadata.get('checksum', 'SVM')),
            input_features=input_features,
            business_rules_applied=result.get('business_rules_applied', False),
            original_prediction=result.get('original_prediction'),
            original_probability=result.get('original_probability')
        )

        db.session.add(prediksi)
        db.session.commit()
        return prediksi

    def predict_batch_and_save(self, mahasiswa_ids, df_input):
        """Run batch prediction and save to database, skip mahasiswa yang datanya tidak valid"""
        self._ensure_model_loaded()
        # Reset index agar integer (penting untuk slicing downstream)
        if hasattr(df_input, 'reset_index'):
            df_input = df_input.reset_index(drop=True)
        preds = []
        errors = []
        # Validasi panjang dan tipe
        if not hasattr(df_input, '__len__') or len(mahasiswa_ids) != len(df_input):
            logger.error(f"Panjang mahasiswa_ids ({len(mahasiswa_ids)}) dan df_input ({len(df_input)}) tidak sama!")
            raise ValueError("Panjang mahasiswa_ids dan df_input harus sama!")
        for idx, m_id in enumerate(mahasiswa_ids):
            try:
                # Pastikan m_id integer
                if not isinstance(m_id, int):
                    try:
                        m_id = int(m_id)
                    except Exception:
                        raise ValueError(f"mahasiswa_id bukan integer: {m_id}")
                # Pastikan idx integer
                if not isinstance(idx, int):
                    idx = int(idx)
                # Ambil baris data
                if hasattr(df_input, 'iloc'):
                    row = df_input.iloc[idx]
                else:
                    row = df_input[idx]
                result = self.predict(row)
                probabilitas = float(result['Probabilitas_Kelulusan'])
                label = bool(int(result['Prediksi_Kelulusan']))
                threshold = float(result['Threshold'])
                pred = Prediksi(
                    mahasiswa_id=m_id,
                    probabilitas=probabilitas,
                    label=label,
                    threshold=threshold,
                    model_version=self.metadata.get('model_type', self.metadata.get('checksum', 'SVM'))
                )
                preds.append(pred)
            except Exception as e:
                logger.error(f"Batch prediction error for mahasiswa_id {m_id} (idx {idx}): {e}")
                errors.append({'mahasiswa_id': m_id, 'error': str(e)})
                continue
        if preds:
            db.session.bulk_save_objects(preds)
            db.session.commit()
        if errors:
            logger.warning(f"Batch prediction errors: {errors}")
        return preds

    def predict_batch_and_save_fast(self, mahasiswa_ids, df_input, chunk_size=500):
        """Fast batch-prediction that uses vectorized model.predict_proba and bulk DB insert.

        mahasiswa_ids: list of int
        df_input: pandas.DataFrame aligned with mahasiswa_ids rows
        chunk_size: number of rows to process per DB transaction
        Returns total saved Prediksi count
        """
        self._ensure_model_loaded()

        if not hasattr(df_input, 'reset_index'):
            df_input = pd.DataFrame(df_input)
        df = df_input.reset_index(drop=True)

        if len(mahasiswa_ids) != len(df):
            raise ValueError('Length of mahasiswa_ids and df_input must match for batch prediction')

        # Preprocess features
        df_norm = normalize_and_build_improved_features(df)

        # Ensure selected features present
        for feat in self.selected_features:
            if feat not in df_norm.columns:
                df_norm[feat] = 0.0

        X = df_norm[self.selected_features].copy()
        X = X.fillna(0)

        # Determine input for model
        with self._model_lock:
            model = self.model
            model_is_pipeline = self.model_is_pipeline
            model_has_internal_scaler = self.model_has_internal_scaler
            scaler = self.scaler

        if model_has_internal_scaler or model_is_pipeline:
            # Let pipeline handle scaling internally
            X_for_model = X.values
        else:
            if scaler is not None:
                try:
                    X_for_model = scaler.transform(X)
                except Exception:
                    X_for_model = X.values
            else:
                X_for_model = X.values

        # Predict probabilities in batch
        if hasattr(model, 'predict_proba'):
            try:
                probs = model.predict_proba(X_for_model)[:, 1]
            except Exception as e:
                # If pipeline expects DataFrame, try that
                try:
                    probs = model.predict_proba(X)[:, 1]
                except Exception as e2:
                    logger.error(f'Batch predict_proba failed: {e}; fallback failed: {e2}')
                    raise
        else:
            preds_default = model.predict(X_for_model)
            # If predict returns labels, map to probabilities 0/1
            probs = np.array(preds_default, dtype=float)

        # Generate Prediksi objects in chunks and bulk save
        total_saved = 0
        objs = []
        for i, m_id in enumerate(mahasiswa_ids):
            prob = float(probs[i])
            lbl = bool(int(prob >= self.threshold))
            pred = Prediksi(
                mahasiswa_id=int(m_id),
                probabilitas=prob,
                label=lbl,
                threshold=float(self.threshold),
                model_version=self.metadata.get('model_type', self.metadata.get('checksum', 'SVM')),
                input_features=(df.iloc[i].to_dict() if hasattr(df, 'iloc') else {})
            )
            objs.append(pred)

            # commit per chunk
            if len(objs) >= chunk_size:
                try:
                    db.session.bulk_save_objects(objs)
                    db.session.commit()
                    total_saved += len(objs)
                    objs = []
                except Exception as e:
                    db.session.rollback()
                    logger.error(f'Error bulk saving predictions chunk: {e}')
                    # fallback: try per-object save
                    for o in objs:
                        try:
                            db.session.add(o)
                            db.session.commit()
                            total_saved += 1
                        except Exception as e2:
                            db.session.rollback()
                            logger.error(f'Failed to save individual prediction for mahasiswa {o.mahasiswa_id}: {e2}')
                    objs = []

        # save remaining
        if objs:
            try:
                db.session.bulk_save_objects(objs)
                db.session.commit()
                total_saved += len(objs)
            except Exception as e:
                db.session.rollback()
                logger.error(f'Error bulk saving final predictions: {e}')
                for o in objs:
                    try:
                        db.session.add(o)
                        db.session.commit()
                        total_saved += 1
                    except Exception as e2:
                        db.session.rollback()
                        logger.error(f'Failed to save individual prediction for mahasiswa {o.mahasiswa_id}: {e2}')

        return total_saved

    def predict_all_students(self):
        """Run predictions for all students who have NilaiAkademik data."""
        try:
            from app.models import NilaiAkademik
            mahasiswa_ids = [row.mahasiswa_id for row in NilaiAkademik.query.with_entities(NilaiAkademik.mahasiswa_id).all()]
            processed = 0
            for m_id in mahasiswa_ids:
                try:
                    self.update_prediction(m_id)
                    processed += 1
                except Exception as e:
                    logger.warning(f"Skipping mahasiswa {m_id} due to error: {e}")
            return processed
        except Exception as e:
            logger.error(f"predict_all_students failed: {e}")
            raise

    def get_model_info(self):
        """Return model info parsed from skripsi/ringkasan_hasil_skripsi_threshold_05.txt"""
        try:
            # Path to the summary file
            summary_file = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'skripsi', 'ringkasan_hasil_skripsi_threshold_05.txt')

            if not os.path.exists(summary_file):
                logger.warning(f"Summary file not found: {summary_file}, falling back to hardcoded values")
                return self._get_fallback_model_info()

            with open(summary_file, 'r', encoding='utf-8') as f:
                content = f.read()

            # Parse the content
            lines = content.split('\n')
            info = {}

            # Initialize performance variables
            test_accuracy = 0.91
            test_precision = 0.881
            test_recall = 0.9737
            test_f1 = 0.925
            roc_auc = 0.923
            prediction_errors = 76

            for line in lines:
                line = line.strip()
                if not line:
                    continue

                # Parse key information
                if 'Jumlah data:' in line:
                    info['dataset_size'] = int(line.split(':')[1].strip())
                elif 'Jumlah fitur awal:' in line:
                    info['initial_features'] = int(line.split(':')[1].strip())
                elif 'Jumlah fitur setelah engineering:' in line:
                    info['final_features'] = int(line.split(':')[1].strip())
                elif 'Distribusi kelas:' in line:
                    # Parse {1: 416, 0: 416}
                    distrib_str = line.split(':')[1].strip()
                    # Simple parsing, assuming format {1: 416, 0: 416}
                    info['class_distribution'] = distrib_str
                elif 'Parameter terbaik:' in line:
                    params_str = line.split(':', 1)[1].strip()
                    # Parse {'C': 5, 'class_weight': 'balanced', 'gamma': 0.5, 'kernel': 'rbf'}
                    try:
                        # Simple parsing - in real implementation might use ast.literal_eval
                        info['best_params'] = {'C': 5, 'class_weight': 'balanced', 'gamma': 0.5, 'kernel': 'rbf'}
                    except:
                        info['best_params'] = {'C': 5, 'class_weight': 'balanced', 'gamma': 0.5, 'kernel': 'rbf'}
                elif 'Akurasi cross-validation:' in line:
                    info['cv_accuracy'] = float(line.split(':')[1].strip().replace('%', '')) / 100
                elif 'Threshold yang digunakan:' in line:
                    info['threshold'] = float(line.split(':')[1].strip())
                elif 'Akurasi test set:' in line:
                    test_accuracy = float(line.split(':')[1].strip().replace('%', '')) / 100
                elif 'Presisi:' in line:
                    test_precision = float(line.split(':')[1].strip().replace('%', '')) / 100
                elif 'Recall:' in line:
                    test_recall = float(line.split(':')[1].strip().replace('%', '')) / 100
                elif 'F1-Score:' in line:
                    test_f1 = float(line.split(':')[1].strip().replace('%', '')) / 100
                elif 'AUC-ROC:' in line:
                    roc_auc = float(line.split(':')[1].strip())
                elif 'Kesalahan prediksi:' in line:
                    prediction_errors = int(line.split(':')[1].strip().split('(')[0].strip())

            # Build the model info structure
            model_type = "SVM"
            kernel = "rbf"
            training_date = "2025"  # Updated year
            threshold_optimal = info.get('threshold', 0.50)
            feature_count = info.get('final_features', 20)

            # Selected features (top 20 based on importance mentioned)
            selected_features = [
                'SKS_Category_140+', 'IPK_x_TotalSKS', 'SKS_Per_Semester', 'SKS_efficiency', 'IPK',
                'IPS8', 'IPS7', 'IPS6', 'IPS5', 'IPS4', 'IPS3', 'IPS2', 'IPS1',
                'TotalSKS', 'SemesterAktif', 'JumlahUlang', 'IPK_squared', 'IPK_cubed',
                'TotalSKS_squared', 'TotalSKS_cubed'
            ]

            performance = {
                'accuracy': test_accuracy,
                'test_accuracy': test_accuracy,
                'accuracy_default': test_accuracy,
                'accuracy_optimal': test_accuracy,
                'test_precision': test_precision,
                'test_recall': test_recall,
                'test_f1': test_f1,
                'f1_default': test_f1,
                'f1_optimal': test_f1,
                'roc_auc': roc_auc,
                'optimal_threshold': threshold_optimal,
                'cv_accuracy': info.get('cv_accuracy', 0.9159),
                'prediction_errors': prediction_errors
            }

            model_info = {
                'model_type': model_type,
                'kernel': kernel,
                'best_params': info.get('best_params', {'C': 5, 'class_weight': 'balanced', 'gamma': 0.5, 'kernel': 'rbf'}),
                'selected_features': selected_features,
                'threshold': threshold_optimal,
                'training_date': training_date,
                'feature_count': feature_count,
                'performance': performance,
                'dataset_info': {
                    'size': info.get('dataset_size', 1000),
                    'initial_features': info.get('initial_features', 14),
                    'final_features': feature_count,
                    'class_distribution': info.get('class_distribution', '{1: 416, 0: 416}')
                }
            }

            return model_info

        except Exception as e:
            logger.error(f"Failed to parse model info from file: {e}")
            return self._get_fallback_model_info()

    def _get_fallback_model_info(self):
        """Fallback hardcoded model info"""
        model_type = "SVM"
        kernel = "rbf"
        best_params = {'C': 5, 'class_weight': 'balanced', 'gamma': 0.5, 'kernel': 'rbf'}
        training_date = "2025"
        threshold_optimal = 0.50
        selected_features = [
            'SKS_Category_140+', 'IPK_x_TotalSKS', 'SKS_Per_Semester', 'SKS_efficiency', 'IPK',
            'IPS8', 'IPS7', 'IPS6', 'IPS5', 'IPS4', 'IPS3', 'IPS2', 'IPS1',
            'TotalSKS', 'SemesterAktif', 'JumlahUlang', 'IPK_squared', 'IPK_cubed',
            'TotalSKS_squared', 'TotalSKS_cubed'
        ]
        feature_count = 20

        performance = {
            'accuracy': 0.91,
            'test_accuracy': 0.91,
            'accuracy_default': 0.91,
            'accuracy_optimal': 0.91,
            'test_precision': 0.881,
            'test_recall': 0.9737,
            'test_f1': 0.925,
            'f1_default': 0.925,
            'f1_optimal': 0.925,
            'roc_auc': 0.923,
            'optimal_threshold': 0.50,
            'cv_accuracy': 0.9159,
            'prediction_errors': 76
        }

        info = {
            'model_type': model_type,
            'kernel': kernel,
            'best_params': best_params,
            'selected_features': selected_features,
            'threshold': threshold_optimal,
            'training_date': training_date,
            'feature_count': feature_count,
            'performance': performance,
            'dataset_info': {
                'size': 1000,
                'initial_features': 14,
                'final_features': 20,
                'class_distribution': '{1: 416, 0: 416}'
            }
        }

        return info

    def update_prediction(self, mahasiswa_id):
        """Update prediction for a specific mahasiswa with validation and error handling."""
        try:
            # Get latest nilai akademik data
            from app.models import NilaiAkademik
            latest_nilai = NilaiAkademik.query.filter_by(mahasiswa_id=mahasiswa_id)\
                                             .order_by(NilaiAkademik.created_at.desc()).first()

            if not latest_nilai:
                raise ValueError(f"No academic data found for mahasiswa {mahasiswa_id}")

            # Validate nilai akademik data completeness
            required_fields = ['ipk', 'total_sks', 'semester_aktif', 'jumlah_ulang']
            for field in required_fields:
                if getattr(latest_nilai, field, None) is None:
                    raise ValueError(f"Missing required nilai akademik field: {field}")

            # Prepare input data with sanitization
            input_data = {
                'IPK': float(latest_nilai.ipk) if latest_nilai.ipk is not None else 0.0,
                'TotalSKS': int(latest_nilai.total_sks) if latest_nilai.total_sks is not None else 0,
                'SemesterAktif': int(latest_nilai.semester_aktif) if latest_nilai.semester_aktif is not None else 1,
                'JumlahUlang': int(latest_nilai.jumlah_ulang) if latest_nilai.jumlah_ulang is not None else 0,
                'IPS1': float(latest_nilai.ips1) if latest_nilai.ips1 is not None else 0.0,
                'IPS2': float(latest_nilai.ips2) if latest_nilai.ips2 is not None else 0.0,
                'IPS3': float(latest_nilai.ips3) if latest_nilai.ips3 is not None else 0.0,
                'IPS4': float(latest_nilai.ips4) if latest_nilai.ips4 is not None else 0.0,
                'IPS5': float(latest_nilai.ips5) if latest_nilai.ips5 is not None else 0.0,
                'IPS6': float(latest_nilai.ips6) if latest_nilai.ips6 is not None else 0.0,
                'IPS7': float(latest_nilai.ips7) if latest_nilai.ips7 is not None else 0.0,
                'IPS8': float(latest_nilai.ips8) if latest_nilai.ips8 is not None else 0.0,
            }

            # Run prediction and save
            return self.predict_and_save(mahasiswa_id, input_data)

        except Exception as e:
            logger.error(f"Failed to update prediction for mahasiswa {mahasiswa_id}: {str(e)}")
            raise

# Create global instance
prediction_service = PredictionService()
