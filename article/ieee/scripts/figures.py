"""Figures of the IEEE article, built only from result files of the project."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parents[1] / "figures"
ROOT = Path(__file__).resolve().parents[3]          # .../outputs
VR = ROOT / "validation_regionale"
plt.rcParams.update({
    "font.family": "serif", "font.size": 7, "axes.titlesize": 7.5, "axes.labelsize": 7,
    "legend.fontsize": 6.2, "xtick.labelsize": 6.5, "ytick.labelsize": 6.5,
    "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 300,
})
COL = 3.45
C = {"siam": "#4C72B0", "comb": "#2A9D8F", "lr": "#E07A1F", "lra": "#8D5FA8", "grey": "#9A9A9A"}


def fig_split():
    d = pd.read_csv(VR / "partitions_disparition.csv")
    d = d[d.target >= 0]
    fig, ax = plt.subplots(1, 2, figsize=(COL, 1.9))
    x, y = (d.x - d.x.min()) / 1000, (d.y - d.y.min()) / 1000
    pal = ["#4C72B0", "#DD8452", "#55A868", "#8172B3", "#C9A227"]
    for r in range(5):
        m = d.region == r
        ax[0].scatter(x[m], y[m], s=0.15, c=pal[r], lw=0, rasterized=True)
        ax[0].text(x[m].median(), y[m].median(), f"R{r}", fontsize=7, weight="bold", ha="center", va="center",
                   bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.8))
    pos = d.target == 1
    ax[0].scatter(x[pos], y[pos], s=0.6, c="black", lw=0, rasterized=True)
    ax[0].set_title("(a) regions (black: disappeared)")
    roles = {"train": ("#C8C8C8", "training"), "val": ("#4C72B0", "validation"),
             "test": ("#DD8452", "test (R0)"), "tampon": ("#C0392B", "50 m buffer")}
    for k, (c, lab) in roles.items():
        m = d.pli_0 == k
        ax[1].scatter(x[m], y[m], s=0.15 if k != "tampon" else 0.5, c=c, lw=0, rasterized=True, label=lab)
    ax[1].set_title("(b) fold 0")
    leg = ax[1].legend(loc="upper left", bbox_to_anchor=(-0.02, 0.02), ncol=2, markerscale=8, frameon=False, handletextpad=0.1, columnspacing=0.5, fontsize=5.8)
    leg.get_frame().set_linewidth(0)
    for a in ax:
        a.set_aspect("equal"); a.set_xticks([]); a.set_yticks([])
        for s in a.spines.values(): s.set_visible(False)
    ax[0].plot([0.2, 1.2], [-0.35, -0.35], c="black", lw=1); ax[0].text(0.7, -0.55, "1 km", ha="center", va="top", fontsize=6)
    fig.tight_layout(w_pad=0.3)
    fig.savefig(OUT / "split_regions.pdf"); plt.close(fig)
    buf = {k: int((d[f"pli_{k}"] == "tampon").sum()) for k in range(5)}
    return {"trees": len(d), "positives": int(pos.sum()), "buffer_per_fold": buf}


def fig_regions():
    p = pd.read_csv(VR / "resultats" / "par_region.csv")
    p = p[p.tache == "disparition"]
    eff = pd.read_csv(VR / "resultats" / "effectifs_test.csv")
    eff = eff[eff.tache == "disparition"].set_index("region")
    models = [("deux_dates", "Siamese v2 (2 dates)", C["siam"], "o"),
              ("combine", "Combined Siamese v2", C["comb"], "D"),
              ("mlr_logistique", "Logistic reg., texture, co-reg.", C["lr"], "s")]
    fig, ax = plt.subplots(figsize=(COL, 1.9))
    for i, (m, lab, c, mk) in enumerate(models):
        q = p[p.variante == m].set_index("region").sort_index()
        xx = q.index.values + (i - 1) * 0.22
        ax.errorbar(xx, q.ap_test, yerr=[q.ap_test - q.ic_bas, q.ic_haut - q.ap_test], fmt=mk, ms=3.2, c=c,
                    elinewidth=0.8, capsize=1.5, label=lab)
    ax.scatter(eff.index, eff.prevalence, marker="_", s=90, c="black", lw=1, label="chance (prevalence)", zorder=3)
    ax.set_xticks(range(5))
    ax.set_xticklabels([f"R{r}\n{eff.loc[r,'positifs']} pos." for r in range(5)], fontsize=6)
    ax.set_ylabel("Test AP (95% CI, blocks)"); ax.set_ylim(0, 1)
    ax.legend(loc="upper left", ncol=2, frameon=False, columnspacing=0.8, handletextpad=0.3)
    ax.grid(axis="y", lw=0.3, alpha=0.5)
    fig.tight_layout(); fig.savefig(OUT / "regions_ap.pdf"); plt.close(fig)


def fig_zones():
    z = pd.read_csv(ROOT / "pouilles" / "test_par_zone.csv")
    fig, axs = plt.subplots(1, 2, figsize=(COL, 1.75), sharey=True)
    models = [("dinov2", "Siamese, DINOv2 pre-trained", C["siam"], "o"),
              ("siamese_zero", "Siamese, from scratch", C["grey"], "^"),
              ("logistique_aug", "Logistic reg. + aug.", C["lr"], "s"),
              ("boosting", "Gradient boosting", C["lra"], "D")]
    for ax, task, title in [(axs[0], "detection", "(a) detection"), (axs[1], "anticipation", "(b) anticipation")]:
        t = z[z.tache == task]
        zones = t[t.modele == "dinov2"].sort_values("ap", ascending=False).zone.tolist()
        for i, (m, lab, c, mk) in enumerate(models):
            if task == "detection" and m == "boosting":
                continue
            if task == "anticipation" and m == "logistique_aug":
                continue
            q = t[t.modele == m].set_index("zone").loc[zones]
            ax.plot(range(len(zones)), q.ap, mk, c=c, ms=3, label=lab, alpha=0.9)
        base = t[t.modele == "dinov2"].set_index("zone").loc[zones]
        ax.scatter(range(len(zones)), base.positifs / base.paires, marker="_", s=60, c="black", lw=1,
                   label="chance")
        ax.set_xticks(range(len(zones))); ax.set_xticklabels(zones, rotation=0, fontsize=5.8)
        ax.set_title(title); ax.grid(axis="y", lw=0.3, alpha=0.5); ax.set_ylim(0, 1)
    axs[0].set_ylabel("Test AP per area")
    h, l = [], []
    for a in axs:
        for hh, ll in zip(*a.get_legend_handles_labels()):
            if ll not in l: h.append(hh); l.append(ll)
    fig.legend(h, l, loc="lower center", ncol=3, frameon=False, fontsize=5.8, columnspacing=0.8, handletextpad=0.2)
    fig.tight_layout(rect=(0, 0.13, 1, 1), w_pad=0.4)
    fig.savefig(OUT / "zones_ap.pdf"); plt.close(fig)


def fig_transfer():
    r = json.load(open(ROOT / "disparition_v7" / "tests_v7_resultats.json", encoding="utf-8"))
    fig, axs = plt.subplots(1, 2, figsize=(COL, 1.8), sharey=True)
    vers = [("v4", "v4 (default)", C["siam"]), ("v6", "v6", C["grey"]), ("v7", "v7 (wide mode)", C["comb"])]
    for ax, key, title in [(axs[0], "test_p", "(a) Apulia (80 blocks)"), (axs[1], "test_m", "(b) Meknes (20 squares)")]:
        for j, met in enumerate(["rappel", "precision", "mcc"]):
            for i, (v, lab, c) in enumerate(vers):
                g = r[key][v]["global"][met]
                x = j + (i - 1) * 0.25
                ax.bar(x, g["valeur"], width=0.23, color=c, label=lab if j == 0 else None)
                ax.errorbar(x, g["valeur"], yerr=[[g["valeur"] - g["ic95"][0]], [g["ic95"][1] - g["valeur"]]],
                            c="black", lw=0.6, capsize=1.2)
        ax.set_xticks(range(3)); ax.set_xticklabels(["Recall", "Prec.", "MCC"])
        ax.set_title(title); ax.set_ylim(0, 1.05); ax.grid(axis="y", lw=0.3, alpha=0.5)
    axs[0].set_ylabel("Weighted value, 95% CI")
    fig.legend(*axs[0].get_legend_handles_labels(), loc="lower center", ncol=3, frameon=False, fontsize=6)
    fig.tight_layout(rect=(0, 0.1, 1, 1), w_pad=0.5)
    fig.savefig(OUT / "transfer_wayback.pdf"); plt.close(fig)


def fig_robust():
    r = pd.read_csv(VR / "resultats" / "robustesse.csv")
    pert = ["reference", "2021 plus claire (x1,2)", "contraste 2021 x0,7", "2021 plus sombre (x0,8)", "ombre portee sur 2021"]
    names = ["reference", "brighter x1.2", "contrast x0.7", "darker x0.8", "cast shadow"]
    models = [("deux_dates", "Siamese v2", C["siam"], "o"), ("combine", "Combined Siamese v2", C["comb"], "D"),
              ("mlr_logistique", "Logistic reg. (co-reg.)", C["lr"], "s"),
              ("mlra_logistique", "Logistic reg. (co-reg. + strong aug.)", C["lra"], "^")]
    fig, axs = plt.subplots(1, 2, figsize=(COL, 1.85), sharey=True)
    for i, (m, lab, c, mk) in enumerate(models):
        q = r[r.variante == m].set_index("perturbation").loc[pert]
        yy = np.arange(len(pert)) + (i - 1.5) * 0.15
        axs[0].plot(q.ap, yy, mk, c=c, ms=3, label=lab)
        axs[1].plot(q.b5_alertes / 1000, yy, mk, c=c, ms=3)
    axs[0].set_yticks(range(len(pert))); axs[0].set_yticklabels(names); axs[0].invert_yaxis()
    axs[0].set_xlabel("Mean AP (5 regions)"); axs[0].set_xlim(0.15, 0.45)
    axs[1].set_xlabel("Alerts at frozen 5% thr. (k)")
    axs[1].axvline(3.583, ls=":", c="black", lw=0.7); axs[1].text(3.7, 4.35, "5% of trees", fontsize=5.5)
    for a in axs: a.grid(axis="x", lw=0.3, alpha=0.5)
    fig.legend(*axs[0].get_legend_handles_labels(), loc="lower center", ncol=2, frameon=False, fontsize=5.8,
               columnspacing=0.8, handletextpad=0.2)
    fig.tight_layout(rect=(0, 0.13, 1, 1), w_pad=0.4)
    fig.savefig(OUT / "robustness.pdf"); plt.close(fig)


def fig_examples():
    """Re-lays out the OQDS vignettes of the earlier report (Siamese v2 ensemble scores) as 2 dates x 4 cases."""
    src = ROOT / "rapport_v3" / "figures" / "examples_confusion_compact.png"
    im = Image.open(src).convert("RGB")
    xs = [(82, 360), (648, 926)]                       # 2019, 2021 columns of the source
    ys = [(67, 345), (371, 649), (675, 953), (979, 1257)]
    cases = [("True positive", "0.95"), ("False positive", "0.94"), ("False negative", "0.14"), ("True negative", "0.16")]
    t, g, top, left = 278, 8, 62, 58
    out = Image.new("RGB", (left + 4 * (t + g), top + 2 * (t + g)), "white")
    d = ImageDraw.Draw(out)
    f = ImageFont.truetype("C:/Windows/Fonts/times.ttf", 24)
    for c, (lab, sc) in enumerate(cases):
        x0 = left + c * (t + g)
        d.text((x0 + t // 2, 4), lab, fill="black", font=f, anchor="ma")
        d.text((x0 + t // 2, 32), f"score {sc}", fill="black", font=f, anchor="ma")
        for r, (xa, xb) in enumerate(xs):
            ya, yb = ys[c]
            out.paste(im.crop((xa, ya, xa + t, ya + t)), (x0, top + r * (t + g)))
    for r, yr in enumerate(["2019", "2021"]):
        lab = Image.new("RGB", (t, 40), "white")
        ImageDraw.Draw(lab).text((t // 2, 6), yr, fill="black", font=f, anchor="ma")
        out.paste(lab.rotate(90, expand=True), (8, top + r * (t + g)))
    out.save(OUT / "examples.png")


if __name__ == "__main__":
    info = fig_split()
    fig_regions(); fig_zones(); fig_transfer(); fig_robust(); fig_examples()
    print(json.dumps(info))
