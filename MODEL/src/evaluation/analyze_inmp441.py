import csv
import pathlib
import re
import sys
import wave
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

MODEL_DIR = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MODEL_DIR / "src" / "preprocessing"))

from frontend import compute_microfrontend, load_frontend_config

WAV_DIR = MODEL_DIR / "reports" / "s12_peripheral_02a_controlled"
LOG_PATH = WAV_DIR / "inmp441_controlled_signal_log.txt"
OUT_DIR = MODEL_DIR / "reports" / "s12_peripheral_02b_investigation"
OUT_DIR.mkdir(parents=True, exist_ok=True)

RECORDINGS = [
    ("1_quiet_room", "Silence", WAV_DIR / "1_quiet_room.wav"),
    ("2_english_speech", "Speech", WAV_DIR / "2_english_speech.wav"),
    ("3_hindi_speech", "Speech", WAV_DIR / "3_hindi_speech.wav"),
    ("4_quiet_room_2", "Silence", WAV_DIR / "4_quiet_room_2.wav"),
    ("5_speech_30cm", "Speech", WAV_DIR / "5_speech_30cm.wav"),
]


def load_wav_and_verify(path: pathlib.Path) -> tuple[dict, np.ndarray]:
    with wave.open(str(path), "rb") as wf:
        meta = {
            "channels": wf.getnchannels(),
            "sampwidth_bytes": wf.getsampwidth(),
            "sample_rate": wf.getframerate(),
            "nframes": wf.getnframes(),
            "comptype": wf.getcomptype(),
        }
        raw = wf.readframes(meta["nframes"])
    pcm = np.frombuffer(raw, dtype="<i2").copy()
    assert meta["channels"] == 1, f"{path.name}: expected mono"
    assert meta["sampwidth_bytes"] == 2, f"{path.name}: expected PCM16"
    assert meta["sample_rate"] == 16000, f"{path.name}: expected 16kHz"
    assert meta["nframes"] == 16000 and len(pcm) == 16000, f"{path.name}: expected 16000 samples"
    return meta, pcm


def parse_logged_wav_dumps(log_path: pathlib.Path) -> dict[str, np.ndarray]:
    text = log_path.read_text(encoding="utf-8-sig")
    dumps = {}
    cur_label = None
    cur_vals = []
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith("WAV_START "):
            parts = s.split()
            cur_label = parts[1]
            cur_vals = []
        elif s.startswith("WAV_END "):
            if cur_label is not None:
                dumps[cur_label] = np.array(cur_vals, dtype=np.int16)
            cur_label = None
            cur_vals = []
        elif cur_label is not None and s:
            cur_vals.extend(int(x) for x in s.split(","))
    return dumps


def parse_cond_lines(log_path: pathlib.Path, encoding: str) -> pd.DataFrame:
    rows = []
    for ln in log_path.read_text(encoding=encoding).splitlines():
        m = re.match(
            r"COND\s+(\S+)\s+WIN=(\d+)\s+n=(\d+)\s+min=(-?\d+)\s+max=(-?\d+)\s+mean=([-\d.]+)\s+rms=([\d.]+)\s+peak=(\d+)\s+zero_pct=([\d.]+)\s+clip_pct=([\d.]+)\s+errs=(\d+)",
            ln.strip(),
        )
        if m:
            rows.append({
                "condition": m.group(1),
                "win": int(m.group(2)),
                "n": int(m.group(3)),
                "min": int(m.group(4)),
                "max": int(m.group(5)),
                "mean": float(m.group(6)),
                "rms": float(m.group(7)),
                "peak": int(m.group(8)),
                "zero_pct": float(m.group(9)),
                "clip_pct": float(m.group(10)),
                "errs": int(m.group(11)),
            })
    return pd.DataFrame(rows)


def main():
    cfg = load_frontend_config()
    logged_dumps = parse_logged_wav_dumps(LOG_PATH)

    wav_arrays = {}
    time_rows = []
    freq_rows = []
    fe_rows = []
    fe_matrices = {}

    for label, group, wav_path in RECORDINGS:
        meta, pcm = load_wav_and_verify(wav_path)
        log_match = bool(label in logged_dumps and np.array_equal(pcm, logged_dumps[label]))

        x = pcm.astype(np.float64)
        mean_dc = float(np.mean(x))
        x_ac = x - mean_dc
        raw_rms = float(np.sqrt(np.mean(x ** 2)))
        ac_rms = float(np.sqrt(np.mean(x_ac ** 2)))
        std_val = float(np.std(x, ddof=0))
        min_val = int(np.min(pcm))
        max_val = int(np.max(pcm))
        peak_abs = int(np.max(np.abs(x)))
        clip_pct = float(100.0 * np.mean((pcm == 32767) | (pcm == -32768)))
        zero_pct = float(100.0 * np.mean(pcm == 0))

        wav_arrays[label] = (pcm, x, x_ac)
        time_rows.append({
            "recording": wav_path.name,
            "condition": label,
            "group": group,
            "sample_rate": meta["sample_rate"],
            "channels": meta["channels"],
            "nframes": meta["nframes"],
            "log_exact_match": log_match,
            "mean_dc": round(mean_dc, 4),
            "raw_rms": round(raw_rms, 4),
            "ac_rms_mean_subtracted": round(ac_rms, 4),
            "std_dev": round(std_val, 4),
            "min_sample": min_val,
            "max_sample": max_val,
            "peak_abs": peak_abs,
            "zero_pct": round(zero_pct, 4),
            "clip_pct": round(clip_pct, 4),
        })

        # Frequency-domain analysis (unwindowed rfft for exact Parseval energy conservation)
        N = len(x)
        spec = np.fft.rfft(x)
        freqs = np.fft.rfftfreq(N, d=1.0 / 16000.0)
        # Two-sided power per bin scaled to Parseval mean-square energy:
        # sum(x^2)/N = (|X[0]|^2 + 2*sum(|X[1:-1]|^2) + |X[-1]|^2) / N^2
        pwr = (np.abs(spec) ** 2) / (N ** 2)
        pwr[1:-1] *= 2.0

        total_e = float(np.sum(pwr))
        dc_e = float(pwr[0])
        near_dc_e = float(np.sum(pwr[(freqs >= 1.0) & (freqs <= 20.0)]))
        sub125_all_e = float(np.sum(pwr[freqs < 125.0]))
        sub125_ac_e = float(np.sum(pwr[(freqs >= 1.0) & (freqs < 125.0)]))
        band_125_7500_e = float(np.sum(pwr[(freqs >= 125.0) & (freqs <= 7500.0)]))
        above_7500_e = float(np.sum(pwr[freqs > 7500.0]))

        # Top 3 AC peaks (>= 1 Hz)
        ac_mask = freqs >= 1.0
        ac_freqs = freqs[ac_mask]
        ac_pwr = pwr[ac_mask]
        top_idx = np.argsort(ac_pwr)[::-1][:3]
        top_peaks = "; ".join(f"{ac_freqs[i]:.0f}Hz ({100.0*ac_pwr[i]/total_e:.2f}%)" for i in top_idx)

        freq_rows.append({
            "recording": wav_path.name,
            "condition": label,
            "group": group,
            "total_ms_energy": round(total_e, 2),
            "dc_0hz_energy": round(dc_e, 2),
            "dc_0hz_pct": round(100.0 * dc_e / total_e, 2),
            "near_dc_1_20hz_energy": round(near_dc_e, 2),
            "near_dc_1_20hz_pct": round(100.0 * near_dc_e / total_e, 2),
            "below_125hz_total_energy": round(sub125_all_e, 2),
            "below_125hz_total_pct": round(100.0 * sub125_all_e / total_e, 2),
            "below_125hz_ac_energy": round(sub125_ac_e, 2),
            "below_125hz_ac_pct": round(100.0 * sub125_ac_e / total_e, 2),
            "band_125_7500hz_energy": round(band_125_7500_e, 2),
            "band_125_7500hz_pct": round(100.0 * band_125_7500_e / total_e, 2),
            "band_125_7500hz_rms": round(float(np.sqrt(band_125_7500_e)), 4),
            "above_7500hz_energy": round(above_7500_e, 2),
            "above_7500hz_pct": round(100.0 * above_7500_e / total_e, 2),
            "top_ac_peaks": top_peaks,
        })

        # Exact S7 MicroFrontend on unmodified PCM16
        fe = compute_microfrontend(pcm, cfg)
        assert fe.shape == (49, 40) and fe.dtype == np.float32
        fe_matrices[label] = fe
        frame_means = np.mean(fe, axis=1)
        frame_stds = np.std(fe, axis=1)
        fe_rows.append({
            "recording": wav_path.name,
            "condition": label,
            "group": group,
            "shape": f"{fe.shape[0]}x{fe.shape[1]}",
            "fe_mean": round(float(np.mean(fe)), 4),
            "fe_std": round(float(np.std(fe)), 4),
            "fe_min": round(float(np.min(fe)), 4),
            "fe_max": round(float(np.max(fe)), 4),
            "fe_median": round(float(np.median(fe)), 4),
            "fe_p10": round(float(np.percentile(fe, 10)), 4),
            "fe_p90": round(float(np.percentile(fe, 90)), 4),
            "fe_l2_energy_sum": round(float(np.sum(fe ** 2)), 2),
            "frame_mean_min": round(float(np.min(frame_means)), 4),
            "frame_mean_max": round(float(np.max(frame_means)), 4),
            "frame_mean_range": round(float(np.max(frame_means) - np.min(frame_means)), 4),
            "temporal_std_of_frame_means": round(float(np.std(frame_means)), 4),
            "mean_frame_spectral_std": round(float(np.mean(frame_stds)), 4),
        })

    # Reconcile S12-PERIPHERAL-02A aggregate RMS
    df_all = parse_cond_lines(LOG_PATH, "utf-8-sig")
    df_bom_bug = parse_cond_lines(LOG_PATH, "utf-8")

    cond_all = df_all.groupby("condition", sort=False)["rms"].agg(["count", "mean"]).reset_index()
    cond_bug = df_bom_bug.groupby("condition", sort=False)["rms"].agg(["count", "mean"]).reset_index()

    reconcile_rows = []
    for _, r in cond_all.iterrows():
        c = r["condition"]
        b_row = cond_bug[cond_bug["condition"] == c].iloc[0]
        reconcile_rows.append({
            "scope": f"condition_{c}",
            "n_windows_full": int(r["count"]),
            "rms_mean_full": round(float(r["mean"]), 4),
            "n_windows_bom_bug": int(b_row["count"]),
            "rms_mean_bom_bug": round(float(b_row["mean"]), 4),
            "notes": "UTF-8 BOM on line 1 caused WIN=0 of 1_quiet_room to be skipped under utf-8" if c == "1_quiet_room" else "Exact match",
        })

    sil_conds = ["1_quiet_room", "4_quiet_room_2"]
    sp_conds = ["2_english_speech", "3_hindi_speech", "5_speech_30cm"]

    sil_arith_full = float(cond_all[cond_all["condition"].isin(sil_conds)]["mean"].mean())
    sil_pooled_full = float(df_all[df_all["condition"].isin(sil_conds)]["rms"].mean())
    sp_arith_full = float(cond_all[cond_all["condition"].isin(sp_conds)]["mean"].mean())
    sp_pooled_full = float(df_all[df_all["condition"].isin(sp_conds)]["rms"].mean())

    sil_arith_bug = float(cond_bug[cond_bug["condition"].isin(sil_conds)]["mean"].mean())
    sil_pooled_bug = float(df_bom_bug[df_bom_bug["condition"].isin(sil_conds)]["rms"].mean())
    sp_arith_bug = float(cond_bug[cond_bug["condition"].isin(sp_conds)]["mean"].mean())
    sp_pooled_bug = float(df_bom_bug[df_bom_bug["condition"].isin(sp_conds)]["rms"].mean())

    reconcile_rows.extend([
        {
            "scope": "silence_arithmetic_of_cond_means",
            "n_windows_full": 6,
            "rms_mean_full": round(sil_arith_full, 4),
            "n_windows_bom_bug": 5,
            "rms_mean_bom_bug": round(sil_arith_bug, 4),
            "notes": "Reported 678.37 = (683.57 + 673.17)/2; Corrected = (773.3133 + 673.1667)/2 = 723.24",
        },
        {
            "scope": "silence_pooled_windows",
            "n_windows_full": 6,
            "rms_mean_full": round(sil_pooled_full, 4),
            "n_windows_bom_bug": 5,
            "rms_mean_bom_bug": round(sil_pooled_bug, 4),
            "notes": "Equal to arithmetic mean when all conditions have 3 windows; 677.33 under 5-window bug",
        },
        {
            "scope": "speech_arithmetic_of_cond_means",
            "n_windows_full": 9,
            "rms_mean_full": round(sp_arith_full, 4),
            "n_windows_bom_bug": 9,
            "rms_mean_bom_bug": round(sp_arith_bug, 4),
            "notes": "All 9 speech windows parsed identically",
        },
        {
            "scope": "speech_to_silence_ratio_raw",
            "n_windows_full": 15,
            "rms_mean_full": round(sp_arith_full / sil_arith_full, 4),
            "n_windows_bom_bug": 14,
            "rms_mean_bom_bug": round(sp_arith_bug / sil_arith_bug, 4),
            "notes": "Corrected ratio 0.3856x vs reported 0.4111x",
        },
    ])

    # Add WAV-level raw vs AC-coupled summary rows to corrected_rms_summary.csv
    df_time = pd.DataFrame(time_rows)
    wav_sil_raw = float(df_time[df_time["group"] == "Silence"]["raw_rms"].mean())
    wav_sp_raw = float(df_time[df_time["group"] == "Speech"]["raw_rms"].mean())
    wav_sil_ac = float(df_time[df_time["group"] == "Silence"]["ac_rms_mean_subtracted"].mean())
    wav_sp_ac = float(df_time[df_time["group"] == "Speech"]["ac_rms_mean_subtracted"].mean())

    # Also check 4_quiet_room_2 transient localization
    _, x_q2, x_q2_ac = wav_arrays["4_quiet_room_2"]
    peak_idx = int(np.argmax(np.abs(x_q2_ac)))
    transient_win = x_q2_ac[max(0, peak_idx - 800):min(16000, peak_idx + 800)]
    q2_no_trans = np.concatenate([x_q2_ac[:max(0, peak_idx - 800)], x_q2_ac[min(16000, peak_idx + 800):]])
    q2_ac_rms_no_trans = float(np.sqrt(np.mean(q2_no_trans ** 2)))

    # Save CSVs
    df_time.to_csv(OUT_DIR / "inmp441_time_domain_recalc.csv", index=False)
    df_freq = pd.DataFrame(freq_rows)
    df_freq.to_csv(OUT_DIR / "inmp441_frequency_analysis.csv", index=False)
    df_fe = pd.DataFrame(fe_rows)
    df_fe.to_csv(OUT_DIR / "inmp441_frontend_feature_analysis.csv", index=False)
    df_rec = pd.DataFrame(reconcile_rows)
    df_rec.to_csv(OUT_DIR / "inmp441_corrected_rms_summary.csv", index=False)

    # Print key summaries for verification
    print("=== TIME DOMAIN (5 WAVs) ===")
    print(df_time[["recording", "log_exact_match", "mean_dc", "raw_rms", "ac_rms_mean_subtracted", "peak_abs"]].to_string(index=False))
    print(f"WAV Silence raw mean={wav_sil_raw:.2f}, Speech raw mean={wav_sp_raw:.2f}, raw ratio={wav_sp_raw/wav_sil_raw:.4f}x")
    print(f"WAV Silence AC mean={wav_sil_ac:.2f}, Speech AC mean={wav_sp_ac:.2f}, AC ratio={wav_sp_ac/wav_sil_ac:.4f}x")
    print(f"4_quiet_room_2 transient peak_idx={peak_idx} ({peak_idx/16000:.3f}s), AC RMS excluding +/-50ms={q2_ac_rms_no_trans:.2f}")

    # Transient spectrum
    t_spec = np.fft.rfft(transient_win - np.mean(transient_win))
    t_freqs = np.fft.rfftfreq(len(transient_win), d=1.0 / 16000.0)
    t_pwr = np.abs(t_spec) ** 2
    t_pwr[1:-1] *= 2.0
    t_tot = np.sum(t_pwr)
    print(f"4_quiet_room_2 transient (+/-50ms) energy: <125Hz={100*np.sum(t_pwr[t_freqs<125])/t_tot:.2f}%, 125-7500Hz={100*np.sum(t_pwr[(t_freqs>=125)&(t_freqs<=7500)])/t_tot:.2f}%, >7500Hz={100*np.sum(t_pwr[t_freqs>7500])/t_tot:.2f}%")

    print("\n=== FREQUENCY DOMAIN ===")
    print(df_freq[["recording", "dc_0hz_pct", "near_dc_1_20hz_pct", "below_125hz_total_pct", "band_125_7500hz_pct", "top_ac_peaks"]].to_string(index=False))

    print("\n=== S7 MICROFRONTEND (49x40) ===")
    print(df_fe[["recording", "fe_mean", "fe_std", "fe_max", "fe_l2_energy_sum", "frame_mean_range", "temporal_std_of_frame_means"]].to_string(index=False))

    print("\n=== RECONCILED AGGREGATES ===")
    print(df_rec[["scope", "n_windows_full", "rms_mean_full", "n_windows_bom_bug", "rms_mean_bom_bug"]].to_string(index=False))

    # Plot 1: Time-domain Raw vs Mean-Subtracted
    fig, axes = plt.subplots(5, 2, figsize=(13, 11), sharex=True)
    t = np.arange(16000) / 16000.0
    for idx, (label, group, _) in enumerate(RECORDINGS):
        _, x, x_ac = wav_arrays[label]
        axes[idx, 0].plot(t, x, linewidth=0.6, color="#1f77b4")
        axes[idx, 0].axhline(np.mean(x), color="red", linestyle="--", linewidth=0.9, label=f"mean={np.mean(x):.1f}")
        axes[idx, 0].set_ylabel(label, fontsize=8)
        axes[idx, 0].legend(loc="upper right", fontsize=7)
        axes[idx, 0].grid(True, alpha=0.3)
        axes[idx, 1].plot(t, x_ac, linewidth=0.6, color="#2ca02c")
        axes[idx, 1].set_ylim(-2500, 2500) if label != "4_quiet_room_2" else axes[idx, 1].set_ylim(-9500, 9500)
        axes[idx, 1].text(0.98, 0.85, f"AC RMS={np.sqrt(np.mean(x_ac**2)):.1f}", transform=axes[idx, 1].transAxes, ha="right", fontsize=7, bbox=dict(boxstyle="round,pad=0.2", fc="white", alpha=0.8))
        axes[idx, 1].grid(True, alpha=0.3)
    axes[0, 0].set_title("Raw PCM16 (with DC Offset)")
    axes[0, 1].set_title("Mean-Subtracted PCM16 (AC Component)")
    axes[4, 0].set_xlabel("Time (s)")
    axes[4, 1].set_xlabel("Time (s)")
    fig.tight_layout()
    fig.savefig(OUT_DIR / "plot_time_domain_raw_vs_ac.png", dpi=150)
    plt.close(fig)

    # Plot 2: Frequency-Domain PSD (0-250 Hz and 0-8000 Hz)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    for label, group, _ in RECORDINGS:
        _, x, _ = wav_arrays[label]
        spec = np.fft.rfft(x)
        freqs = np.fft.rfftfreq(16000, d=1.0 / 16000.0)
        mag_db = 20.0 * np.log10(np.abs(spec) / 16000.0 + 1e-9)
        ls = "--" if group == "Silence" else "-"
        ax1.plot(freqs[freqs <= 250], mag_db[freqs <= 250], linestyle=ls, linewidth=1.1, label=label)
        # Smooth 125-8000Hz slightly for readability using 20-Hz moving average
        kernel = np.ones(20) / 20.0
        mag_smooth = np.convolve(mag_db, kernel, mode="same")
        ax2.plot(freqs, mag_smooth, linestyle=ls, linewidth=1.1, label=label)
    ax1.axvline(125, color="black", linestyle=":", label="125 Hz S7 Lower Limit")
    ax1.set_title("Low-Frequency Spectrum (0–250 Hz, Raw FFT)")
    ax1.set_xlabel("Frequency (Hz)")
    ax1.set_ylabel("Magnitude (dB rel. 1 LSB)")
    ax1.legend(fontsize=7)
    ax1.grid(True, alpha=0.3)

    ax2.axvline(125, color="black", linestyle=":", label="125 Hz")
    ax2.axvline(7500, color="gray", linestyle=":", label="7500 Hz")
    ax2.set_title("Full-Band Spectrum (0–8000 Hz, 20 Hz Smoothed)")
    ax2.set_xlabel("Frequency (Hz)")
    ax2.set_ylabel("Magnitude (dB rel. 1 LSB)")
    ax2.legend(fontsize=7)
    ax2.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "plot_frequency_spectra.png", dpi=150)
    plt.close(fig)

    # Plot 3: S7 MicroFrontend 49x40 Heatmaps
    fig, axes = plt.subplots(1, 5, figsize=(15, 4), sharey=True)
    vmax = max(float(np.max(m)) for m in fe_matrices.values())
    vmin = min(float(np.min(m)) for m in fe_matrices.values())
    for ax, (label, group, _) in zip(axes, RECORDINGS):
        fe = fe_matrices[label]
        im = ax.imshow(fe.T, origin="lower", aspect="auto", vmin=vmin, vmax=vmax, cmap="magma")
        ax.set_title(f"{label}\n({group})\nmean={np.mean(fe):.2f}, std={np.std(fe):.2f}", fontsize=8)
        ax.set_xlabel("Frame (0–48)")
    axes[0].set_ylabel("Mel Channel (0–39)")
    fig.colorbar(im, ax=axes.ravel().tolist(), shrink=0.85, label="S7 Feature Value (float32)")
    fig.suptitle("Exact S7 MicroFrontend (49x40) on Unmodified PCM16 WAVs", fontsize=11, y=1.06)
    fig.savefig(OUT_DIR / "plot_s7_microfrontend_heatmaps.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()
