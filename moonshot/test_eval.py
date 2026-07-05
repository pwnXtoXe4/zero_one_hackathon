"""Tests for moonshot/eval.py — every core number is hand-computed.

Run:  python -m pytest moonshot/test_eval.py -q
"""

import math

import numpy as np
import pytest

from moonshot.eval import (
    LeakageError,
    WalkForwardSplit,
    assert_features_at_origin,
    assert_no_test_leakage,
    band_coverage,
    benjamini_hochberg,
    crps_quantile,
    daily_splits,
    diebold_mariano,
    empirical_coverage,
    mase,
    mase_scale,
    monthly_splits,
    newey_west_lrv,
    pinball_loss,
    qlike,
    validate_split,
    walk_forward_splits,
)


# ---------------------------------------------------------------------------
# (b) metrics — hand-computed
# ---------------------------------------------------------------------------


class TestPinball:
    def test_hand_computed_tau_090(self):
        # y=10, q=8  -> 0.9*(10-8)        = 1.8
        # y=10, q=12 -> (0.9-1)*(10-12)   = 0.2
        assert pinball_loss([10.0], [8.0], 0.9) == pytest.approx(1.8)
        assert pinball_loss([10.0], [12.0], 0.9) == pytest.approx(0.2)
        assert pinball_loss([10.0, 10.0], [8.0, 12.0], 0.9) == pytest.approx(1.0)

    def test_hand_computed_tau_025(self):
        # y=0, q=1 -> (1-0.25)*1 = 0.75 ; y=4, q=1 -> 0.25*3 = 0.75
        assert pinball_loss([0.0, 4.0], [1.0, 1.0], 0.25) == pytest.approx(0.75)

    def test_pointwise(self):
        pw = pinball_loss([10.0, 10.0], [8.0, 12.0], 0.9, pointwise=True)
        assert pw == pytest.approx([1.8, 0.2])

    def test_perfect_forecast_is_zero(self):
        assert pinball_loss([3.0, 5.0], [3.0, 5.0], 0.5) == 0.0

    def test_invalid_tau(self):
        with pytest.raises(ValueError):
            pinball_loss([1.0], [1.0], 1.0)

    def test_matches_utilsforecast(self):
        pd = pytest.importorskip("pandas")
        uf = pytest.importorskip("utilsforecast.losses")
        y = [10.0, 10.0, 0.0]
        q = [8.0, 12.0, 1.0]
        df = pd.DataFrame({"unique_id": ["s"] * 3, "y": y, "m": q})
        theirs = float(uf.quantile_loss(df, models={"m": "m"}, q=0.9)["m"].iloc[0])
        assert pinball_loss(y, q, 0.9) == pytest.approx(theirs)  # both 0.7


class TestCRPS:
    def test_hand_computed_two_quantiles(self):
        # y=0, q25=-1, q75=2:
        # pinball 0.25: 0.25*(0-(-1)) = 0.25 ; pinball 0.75: 0.25*(2-0) = 0.5
        # CRPS = 2 * mean = 2 * 0.375 = 0.75
        val = crps_quantile([0.0], {0.25: [-1.0], 0.75: [2.0]})
        assert val == pytest.approx(0.75)

    def test_array_input_matches_mapping(self):
        y = [0.0, 1.0]
        mapping = {0.25: [-1.0, 0.0], 0.75: [2.0, 3.0]}
        arr = np.array([[-1.0, 2.0], [0.0, 3.0]])
        assert crps_quantile(y, mapping) == pytest.approx(
            crps_quantile(y, arr, taus=[0.25, 0.75])
        )

    def test_converges_to_analytic_normal_crps(self):
        # CRPS(N(0,1), y=0) = 2*phi(0) - 1/sqrt(pi) = 0.2336950
        from scipy import stats

        taus = np.arange(1, 200) / 200.0
        preds = {t: [stats.norm.ppf(t)] for t in taus}
        analytic = 2.0 * stats.norm.pdf(0.0) - 1.0 / math.sqrt(math.pi)
        assert crps_quantile([0.0], preds) == pytest.approx(analytic, abs=2e-3)

    def test_matches_2x_utilsforecast_mqloss(self):
        pd = pytest.importorskip("pandas")
        uf = pytest.importorskip("utilsforecast.losses")
        y = [0.0, 1.0]
        mapping = {0.25: [-1.0, 0.0], 0.75: [2.0, 3.0]}
        df = pd.DataFrame(
            {
                "unique_id": ["s", "s"],
                "y": y,
                "m-lo": mapping[0.25],
                "m-hi": mapping[0.75],
            }
        )
        theirs = float(
            uf.mqloss(
                df,
                models={"m": ["m-lo", "m-hi"]},
                quantiles=np.array([0.25, 0.75]),
            )["m"].iloc[0]
        )
        assert crps_quantile(y, mapping) == pytest.approx(2.0 * theirs)


class TestMASE:
    def test_hand_computed_naive_scale(self):
        # train=[1..5], m=1 -> scale = mean(|1,1,1,1|) = 1
        assert mase_scale([1, 2, 3, 4, 5], 1) == pytest.approx(1.0)
        # test MAE = mean(|6-6.5|,|7-7.5|) = 0.5 -> MASE = 0.5
        assert mase([6, 7], [6.5, 7.5], [1, 2, 3, 4, 5], 1) == pytest.approx(0.5)

    def test_hand_computed_seasonal_scale(self):
        # m=2: |3-1|,|4-2|,|5-3| = 2,2,2 -> scale 2 ; MAE=1 -> MASE=0.5
        assert mase([6.0], [7.0], [1, 2, 3, 4, 5], 2) == pytest.approx(0.5)

    def test_degenerate_train_raises(self):
        with pytest.raises(ValueError):
            mase_scale([3, 3, 3, 3], 1)


class TestQLIKE:
    def test_hand_computed(self):
        # r=2, f=1: 2 - ln 2 - 1 = 0.30685281
        assert qlike([2.0], [1.0]) == pytest.approx(1.0 - math.log(2.0))
        # perfect forecast -> 0
        assert qlike([3.0], [3.0]) == pytest.approx(0.0)
        # mean of the two
        assert qlike([2.0, 3.0], [1.0, 3.0]) == pytest.approx(
            (1.0 - math.log(2.0)) / 2.0
        )

    def test_nonnegative_and_asymmetric(self):
        pw = qlike([1.0, 1.0], [2.0, 0.5], pointwise=True)
        assert np.all(pw > 0)
        # under-prediction (f=0.5) penalized more than over-prediction (f=2)
        assert pw[1] > pw[0]

    def test_rejects_nonpositive(self):
        with pytest.raises(ValueError):
            qlike([0.0], [1.0])
        with pytest.raises(ValueError):
            qlike([1.0], [-1.0])


class TestCoverage:
    def test_hand_computed(self):
        y = [1.0, 2.0, 3.0, 4.0]
        lo = [0.0, 0.0, 0.0, 3.5]
        hi = [1.5, 1.5, 10.0, 10.0]
        # inside: 1 yes, 2 no, 3 yes, 4 yes -> 0.75
        assert empirical_coverage(y, lo, hi) == pytest.approx(0.75)

    def test_band_coverage_80_90(self):
        y = np.array([0.0, 0.0, 5.0, 0.0])
        preds = {
            0.05: np.full(4, -2.0),
            0.10: np.full(4, -1.0),
            0.90: np.full(4, 1.0),
            0.95: np.full(4, 2.0),
        }
        cov = band_coverage(y, preds, levels=(0.8, 0.9))
        assert cov[0.8] == pytest.approx(0.75)  # 5.0 outside [-1, 1]
        assert cov[0.9] == pytest.approx(0.75)  # 5.0 outside [-2, 2]

    def test_missing_quantile_raises(self):
        with pytest.raises(KeyError):
            band_coverage([0.0], {0.5: [0.0]}, levels=(0.8,))


# ---------------------------------------------------------------------------
# (c) Diebold-Mariano + Newey-West + HLN — hand-computed
# ---------------------------------------------------------------------------


class TestNeweyWest:
    def test_lag0_is_population_variance(self):
        # d=[1,2,3,4]: demeaned [-1.5,-.5,.5,1.5], gamma0 = 5/4 = 1.25
        assert newey_west_lrv(np.array([1.0, 2.0, 3.0, 4.0]), 0) == pytest.approx(1.25)

    def test_lag1_bartlett_hand_computed(self):
        # gamma1 = (0.75 - 0.25 + 0.75)/4 = 0.3125 ; weight = 1 - 1/2 = 0.5
        # lrv = 1.25 + 2*0.5*0.3125 = 1.5625
        assert newey_west_lrv(np.array([1.0, 2.0, 3.0, 4.0]), 1) == pytest.approx(
            1.5625
        )


class TestDieboldMariano:
    # Construct losses whose differential is exactly d=[1,2,3,4]
    LOSS_B = np.zeros(4)
    LOSS_A = np.array([1.0, 2.0, 3.0, 4.0])

    def test_h1_uncorrected_statistic(self):
        # mean=2.5, se = sqrt(1.25/4) -> DM = 2.5/0.5590170 = 4.4721360
        r = diebold_mariano(
            self.LOSS_A, self.LOSS_B, horizon=1, harvey_correction=False
        )
        assert r.statistic == pytest.approx(4.4721360, abs=1e-6)
        assert r.mean_d == pytest.approx(2.5)
        assert r.max_lag == 0

    def test_h1_hln_statistic_and_pvalue(self):
        # HLN factor h=1,T=4: sqrt((4+1-2)/4) = sqrt(0.75) = 0.8660254
        # DM* = 4.4721360 * 0.8660254 = 3.8729833, t with df=3
        r = diebold_mariano(self.LOSS_A, self.LOSS_B, horizon=1)
        assert r.statistic == pytest.approx(3.8729833, abs=1e-6)
        assert r.df == 3
        # 2 * P(t_3 > 3.8729833) = 0.0304663
        assert r.p_value == pytest.approx(0.0304663, abs=1e-5)

    def test_h2_uses_lag1_and_hln(self):
        # lag = h-1 = 1 -> lrv = 1.5625 -> se = 0.625 -> DM = 4.0
        # HLN h=2,T=4: sqrt((4+1-4+2/4)/4) = sqrt(0.375) = 0.6123724
        # DM* = 4.0 * 0.6123724 = 2.4494897
        r = diebold_mariano(self.LOSS_A, self.LOSS_B, horizon=2)
        assert r.statistic_uncorrected == pytest.approx(4.0, abs=1e-9)
        assert r.statistic == pytest.approx(2.4494897, abs=1e-6)
        assert r.max_lag == 1

    def test_one_sided_alternatives(self):
        # a has HIGHER loss: 'greater' should be small, 'less' near 1
        rg = diebold_mariano(self.LOSS_A, self.LOSS_B, alternative="greater")
        rl = diebold_mariano(self.LOSS_A, self.LOSS_B, alternative="less")
        r2 = diebold_mariano(self.LOSS_A, self.LOSS_B, alternative="two-sided")
        assert rg.p_value == pytest.approx(0.0152331, abs=1e-5)
        assert rl.p_value == pytest.approx(1.0 - 0.0152331, abs=1e-5)
        assert r2.p_value == pytest.approx(2.0 * rg.p_value, abs=1e-9)

    def test_sign_convention(self):
        # a better than b -> mean_d < 0 -> 'less' significant
        r = diebold_mariano(self.LOSS_B, self.LOSS_A, alternative="less")
        assert r.mean_d == pytest.approx(-2.5)
        assert r.p_value < 0.05

    def test_identical_losses_degenerate(self):
        r = diebold_mariano([1.0, 1.0, 1.0], [1.0, 1.0, 1.0])
        assert r.statistic == 0.0
        assert r.p_value == pytest.approx(1.0)

    def test_hln_guard_small_T_large_h(self):
        with pytest.raises(ValueError):
            diebold_mariano([1.0, 2.0, 3.0], [0.0, 0.0, 0.0], horizon=21)

    def test_length_mismatch_raises(self):
        with pytest.raises(ValueError):
            diebold_mariano([1.0, 2.0], [0.0, 0.0, 0.0])


# ---------------------------------------------------------------------------
# (d) Benjamini-Hochberg — hand-computed
# ---------------------------------------------------------------------------


class TestBenjaminiHochberg:
    def test_hand_computed_small(self):
        # p=[0.01,0.04,0.2], q=0.1, m=3 -> thresholds 0.0333,0.0667,0.1
        # sorted p: 0.01<=0.0333 R, 0.04<=0.0667 R, 0.2>0.1 fail
        # adjusted: [3*0.01/1, 3*0.04/2, 3*0.2/3] = [0.03, 0.06, 0.2]
        reject, padj = benjamini_hochberg([0.01, 0.04, 0.2], q=0.10)
        assert reject.tolist() == [True, True, False]
        assert padj == pytest.approx([0.03, 0.06, 0.2])

    def test_order_invariance(self):
        reject, padj = benjamini_hochberg([0.2, 0.01, 0.04], q=0.10)
        assert reject.tolist() == [False, True, True]
        assert padj == pytest.approx([0.2, 0.03, 0.06])

    def test_bh1995_original_example(self):
        # Benjamini & Hochberg (1995), Section 5: 15 p-values, q=0.05
        # -> exactly the 4 smallest are rejected.
        p = [
            0.0001, 0.0004, 0.0019, 0.0095, 0.0201, 0.0278, 0.0298, 0.0344,
            0.0459, 0.3240, 0.4262, 0.5719, 0.6528, 0.7590, 1.000,
        ]
        reject, _ = benjamini_hochberg(p, q=0.05)
        assert reject.tolist() == [True] * 4 + [False] * 11

    def test_step_up_rescues_intermediate(self):
        # p=[0.03, 0.04], q=0.1: p_(2)=0.04 <= 2/2*0.1 -> BOTH rejected
        # even though p_(1)=0.03 > 1/2*0.1 (the step-up property).
        reject, _ = benjamini_hochberg([0.03, 0.04], q=0.10)
        assert reject.tolist() == [True, True]

    def test_nan_counts_toward_m_but_never_rejected(self):
        reject, padj = benjamini_hochberg([0.01, float("nan")], q=0.10)
        assert reject.tolist() == [True, False]
        assert padj[0] == pytest.approx(0.02)  # m=2 still
        assert padj[1] == pytest.approx(1.0)

    def test_none_rejected(self):
        reject, _ = benjamini_hochberg([0.5, 0.9], q=0.10)
        assert not reject.any()

    def test_invalid_inputs(self):
        with pytest.raises(ValueError):
            benjamini_hochberg([], q=0.10)
        with pytest.raises(ValueError):
            benjamini_hochberg([1.5], q=0.10)
        with pytest.raises(ValueError):
            benjamini_hochberg([0.5], q=0.0)


# ---------------------------------------------------------------------------
# (a) walk-forward splitters
# ---------------------------------------------------------------------------


class TestSplitters:
    def test_daily_counts_and_indices(self):
        # n=1010, h=5: origins 999 (test 1004) and 1004 (test 1009);
        # origin 1009 would need test 1014 >= n -> excluded.
        splits = daily_splits(1010, horizon=5)
        assert [(s.origin, s.test_index) for s in splits] == [
            (999, 1004),
            (1004, 1009),
        ]
        assert splits[0].supervised_feature_end == 994  # purge = h

    def test_monthly_counts(self):
        # n=134, h=6: origins 59..127 -> 69 splits, last test = 133
        splits = monthly_splits(134, horizon=6)
        assert len(splits) == 69
        assert splits[0].origin == 59
        assert splits[-1].origin == 127
        assert splits[-1].test_index == 133

        # h=1: origins 59..132 -> 74 splits
        assert len(monthly_splits(134, horizon=1)) == 74

    def test_expanding_window(self):
        splits = monthly_splits(134, horizon=1)
        sizes = [s.train_indices.size for s in splits]
        assert sizes[0] == 60
        assert all(b > a for a, b in zip(sizes, sizes[1:]))
        # train always ends at origin, never touches the test point
        for s in splits:
            assert s.train_indices.max() == s.origin < s.test_index

    def test_purge_embargo_equals_horizon(self):
        for h in (1, 3, 6):
            for s in monthly_splits(134, horizon=h):
                # last supervised feature-origin + h stays inside train window
                assert s.supervised_feature_end + h == s.origin

    def test_horizon_whitelists(self):
        with pytest.raises(ValueError):
            daily_splits(2000, horizon=2)
        with pytest.raises(ValueError):
            monthly_splits(134, horizon=12)

    def test_too_short_series_yields_nothing(self):
        assert list(walk_forward_splits(60, min_train=60, step=1, horizon=1)) == []

    def test_validate_split_catches_tampering(self):
        bad = WalkForwardSplit(
            origin=10, horizon=5, test_index=14, supervised_feature_end=5
        )
        with pytest.raises(LeakageError):
            validate_split(bad, n=100)


# ---------------------------------------------------------------------------
# (e) leakage asserts
# ---------------------------------------------------------------------------


class TestLeakageGuards:
    def test_features_at_origin_ok(self):
        assert_features_at_origin([1, 2, 3], 3)  # boundary inclusive

    def test_features_after_origin_raise(self):
        with pytest.raises(LeakageError, match="after the forecast origin"):
            assert_features_at_origin([1, 4], 3)

    def test_datetime_features(self):
        times = np.array(["2026-01-01", "2026-02-01"], dtype="datetime64[D]")
        origin = np.datetime64("2026-02-01")
        assert_features_at_origin(times, origin)
        with pytest.raises(LeakageError):
            assert_features_at_origin(times, np.datetime64("2026-01-15"))

    def test_no_test_leakage_embargo(self):
        assert_no_test_leakage(list(range(10)), 10, horizon=1)  # 9+1 <= 10 ok
        with pytest.raises(LeakageError):
            assert_no_test_leakage(list(range(10)), 10, horizon=2)  # 9+2 > 10

    def test_empty_inputs_are_noops(self):
        assert_features_at_origin([], 0)
        assert_no_test_leakage([], 5)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
