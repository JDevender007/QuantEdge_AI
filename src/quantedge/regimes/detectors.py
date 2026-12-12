"""Regime detectors: volatility rules, KMeans clustering, HMM (filtered)."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

REGIME_LABELS = ["BULL_TREND", "BEAR_TREND", "SIDEWAYS", "HIGH_VOLATILITY", "LOW_VOLATILITY"]
# SMA50 (not SMA200) trend: on a 247-bar dataset the train segment (~128 bars)
# has no complete SMA200 windows, which would leave clustering with no train data.
CLUSTER_FEATURES = ["realized_vol_20", "momentum_20", "trend_dist_sma50"]
HMM_FEATURES = ["bench_log_ret_1", "realized_vol_20"]


class VolatilityRuleDetector:
    """Deterministic causal rules with train-fitted vol quantiles."""

    def __init__(
        self, high_quantile: float = 0.75, low_quantile: float = 0.25, trend_bull: float = 0.02
    ):
        self.high_quantile = high_quantile
        self.low_quantile = low_quantile
        self.trend_bull = trend_bull

    def fit(self, df: pd.DataFrame):
        vol = df["realized_vol_20"].dropna()
        self.vol_high_ = float(vol.quantile(self.high_quantile))
        self.vol_low_ = float(vol.quantile(self.low_quantile))
        return self

    def predict(self, df: pd.DataFrame) -> pd.Series:
        def label(row):
            vol, trend = row["realized_vol_20"], row["trend_dist_sma50"]
            if pd.isna(vol):
                return "SIDEWAYS"
            if vol >= self.vol_high_:
                return "HIGH_VOLATILITY"
            if vol <= self.vol_low_:
                return "LOW_VOLATILITY"
            if pd.notna(trend) and trend > self.trend_bull:
                return "BULL_TREND"
            if pd.notna(trend) and trend < -self.trend_bull:
                return "BEAR_TREND"
            return "SIDEWAYS"

        return df.apply(label, axis=1).rename("regime_rule")


class KMeansRegimeDetector:
    """Clustering detector; clusters are named post-hoc by centroid
    momentum/volatility (clusters themselves are unlabeled)."""

    def __init__(self, n_clusters: int = 3, random_state: int = 42):
        self.n_clusters = n_clusters
        self.random_state = random_state

    def fit(self, df: pd.DataFrame):
        train = df.dropna(subset=CLUSTER_FEATURES)
        self.scaler_ = StandardScaler().fit(train[CLUSTER_FEATURES])
        self.kmeans_ = KMeans(n_clusters=self.n_clusters, n_init=10, random_state=self.random_state)
        self.kmeans_.fit(self.scaler_.transform(train[CLUSTER_FEATURES]))
        centers = pd.DataFrame(
            self.scaler_.inverse_transform(self.kmeans_.cluster_centers_),
            columns=CLUSTER_FEATURES,
        )
        order_by_momentum = centers.sort_values("momentum_20").index.tolist()
        names = {order_by_momentum[0]: "BEAR_TREND", order_by_momentum[-1]: "BULL_TREND"}
        for idx in range(self.n_clusters):
            names.setdefault(idx, "SIDEWAYS")
        self.cluster_names_ = names
        self.centers_ = centers
        return self

    def predict(self, df: pd.DataFrame) -> pd.Series:
        work = df.copy()
        filled = work[CLUSTER_FEATURES].copy()
        # median-impute with train-scaled zeros via scaler mean_ equivalent:
        scaled = self.scaler_.transform(
            filled.fillna(pd.Series(self.scaler_.mean_, index=CLUSTER_FEATURES))
        )
        clusters = self.kmeans_.predict(scaled)
        return pd.Series(
            [self.cluster_names_[c] for c in clusters], index=df.index, name="regime_kmeans"
        )


class HMMRegimeDetector:
    """Gaussian HMM (diag covariance) with causal forward filtering.

    hmmlearn's predict_proba uses forward-backward smoothing (future
    peeking), so filtered probabilities are computed manually from the
    fitted parameters: alpha_t ∝ (alpha_{t-1} A) ⊙ B(x_t).
    """

    def __init__(self, n_components: int = 3, random_state: int = 42):
        self.n_components = n_components
        self.random_state = random_state

    def fit(self, df: pd.DataFrame):
        from hmmlearn.hmm import GaussianHMM

        train = df.dropna(subset=HMM_FEATURES).reset_index(drop=True)
        if len(train) < 50:
            raise ValueError("HMM needs >= 50 train rows with complete features")
        self.scaler_ = StandardScaler().fit(train[HMM_FEATURES])
        x = self.scaler_.transform(train[HMM_FEATURES])
        self.model_ = GaussianHMM(
            n_components=self.n_components,
            covariance_type="diag",
            random_state=self.random_state,
            n_iter=200,
        ).fit(x)
        # Name components: highest vol mean -> HIGH_VOLATILITY, lowest -> LOW_VOLATILITY,
        # remaining by return-mean sign (destandardized means).
        means_raw = self.scaler_.inverse_transform(self.model_.means_)
        vol_means = means_raw[:, HMM_FEATURES.index("realized_vol_20")]
        ret_means = means_raw[:, HMM_FEATURES.index("bench_log_ret_1")]
        order = np.argsort(vol_means)
        names: dict[int, str] = {int(order[-1]): "HIGH_VOLATILITY", int(order[0]): "LOW_VOLATILITY"}
        for comp in range(self.n_components):
            if comp not in names:
                names[comp] = "BULL_TREND" if ret_means[comp] > 0 else "BEAR_TREND"
        self.component_names_ = names
        self.means_raw_ = means_raw
        return self

    def _emission_logpdf(self, x_scaled: np.ndarray) -> np.ndarray:
        means = self.model_.means_  # [K, D]
        covars = self.model_.covars_
        n, k, d = len(x_scaled), means.shape[0], means.shape[1]
        out = np.zeros((n, k))
        if covars.ndim == 2:  # diag covariance [K, D]
            vars_ = np.maximum(covars, 1e-6)
            diff = x_scaled[:, None, :] - means[None, :, :]
            return -0.5 * np.sum(np.log(2 * np.pi * vars_) + diff**2 / vars_, axis=2)
        # full covariance [K, D, D]: per-component multivariate normal
        for j in range(k):
            cov = covars[j] + np.eye(d) * 1e-6
            sign, logdet = np.linalg.slogdet(cov)
            if sign <= 0:
                cov = np.diag(np.maximum(np.diag(cov), 1e-6))
                sign, logdet = np.linalg.slogdet(cov)
            prec = np.linalg.inv(cov)
            diff = x_scaled - means[j]
            out[:, j] = -0.5 * (
                d * np.log(2 * np.pi) + logdet + np.einsum("ij,jk,ik->i", diff, prec, diff)
            )
        return out

    def filtered_probabilities(self, df: pd.DataFrame) -> np.ndarray:
        filled = df[HMM_FEATURES].fillna(pd.Series(self.scaler_.mean_, index=HMM_FEATURES))
        x = self.scaler_.transform(filled)
        log_b = self._emission_logpdf(x)
        # stabilize: subtract max per row (normalization cancels it)
        b = np.exp(log_b - log_b.max(axis=1, keepdims=True))
        A = self.model_.transmat_
        alpha = self.model_.startprob_ * b[0]
        alpha = alpha / alpha.sum()
        probs = [alpha]
        for t in range(1, len(x)):
            alpha = (alpha @ A) * b[t]
            total = alpha.sum()
            alpha = alpha / total if total > 0 else np.full_like(alpha, 1.0 / len(alpha))
            probs.append(alpha)
        return np.array(probs)

    def predict(self, df: pd.DataFrame) -> pd.Series:
        probs = self.filtered_probabilities(df)
        comps = np.argmax(probs, axis=1)
        return pd.Series(
            [self.component_names_[int(c)] for c in comps], index=df.index, name="regime_hmm"
        )
