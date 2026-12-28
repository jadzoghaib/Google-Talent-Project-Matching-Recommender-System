#!/usr/bin/env python3
"""
Matrix Factorization for TeamMatch (Recommender Systems — Unit 6).

Learns latent factors from the *interaction/rating matrix* exactly as taught:
predict a rating as the dot product of a user vector and an item vector (plus
bias terms), and learn those vectors by minimising squared error with SGD and
L2 regularisation (Funk/Koren "SVD"; the family behind the Netflix Prize).

We factorise the **employee × domain** matrix, NOT employee × project, because:
  * every *pipeline* project is a brand-new (cold-start) item that MF cannot
    score — the limitation called out in lecture.
  * domains are a small, recurring item set (11), so the matrix is dense enough to
    learn factors, and every project HAS a domain, so predictions generalise to
    brand-new projects.

Rating(employee, domain) = the composite review ((pm_review + peer_collaboration_avg
+ delivery_score) / 3) of an assignment in that domain. Every assignment is a rating
of its own: averaging them first gives an engineer with ten projects in a domain the
same weight as one with a single project.

Outputs (to ../../data/, also copied into the frontend):
  * mf_employee_domain.csv  — predicted affinity for every employee × domain
  * mf_heldout.csv          — for every past assignment, the prediction of a model
                              that was not trained on it (for the evaluation in the app)
  * mf_metrics.json         — held-out RMSE for the baselines and MF

Run (about half a minute):
    python src/models/train_matrix_factorization.py
"""

import json
import numpy as np
import pandas as pd
from pathlib import Path

SEED = 42
CANDIDATES = [(2, 0.10), (4, 0.05)]  # (latent factors, L2 regularisation); the validation slice decides
LR = 0.02          # learning rate
MAX_EPOCHS = 150
PATIENCE = 10      # early stopping on the validation slice
TEST_FRAC = 0.2
VAL_FRAC = 0.15    # carved out of the training set
FOLDS = 5

SCRIPT_DIR = Path(__file__).resolve().parent
DATA_DIR = SCRIPT_DIR.parent.parent / "data"


def rmse(pred, actual):
    return float(np.sqrt(np.mean((np.asarray(pred) - np.asarray(actual)) ** 2)))


def fit(train, n_users, n_items, k, reg, epochs, val=None):
    """
    SGD on (user, item, rating) rows. Returns the predicted rating of every user × item
    and the number of epochs used. With a validation slice it stops early.
    """
    rng = np.random.default_rng(SEED)
    rows = [(int(u), int(i), float(r)) for u, i, r in train]
    mu = float(np.mean([r for _, _, r in rows]))
    bu, bi = [0.0] * n_users, [0.0] * n_items
    P = rng.normal(0, 0.1, (n_users, k)).tolist()
    Q = rng.normal(0, 0.1, (n_items, k)).tolist()

    def table():
        full = mu + np.array(bu)[:, None] + np.array(bi)[None, :] + np.array(P) @ np.array(Q).T
        return np.clip(full, 1, 5)

    best, best_val, best_epoch = None, float("inf"), 0
    for epoch in range(1, epochs + 1):
        for n in rng.permutation(len(rows)):
            u, i, r = rows[n]
            pu, qi = P[u], Q[i]
            err = r - (mu + bu[u] + bi[i] + sum(a * b for a, b in zip(pu, qi)))
            bu[u] += LR * (err - reg * bu[u])
            bi[i] += LR * (err - reg * bi[i])
            P[u] = [a + LR * (err * b - reg * a) for a, b in zip(pu, qi)]
            Q[i] = [b + LR * (err * a - reg * b) for a, b in zip(pu, qi)]
        if val is None:
            continue
        now = table()
        v = rmse(now[val[:, 0].astype(int), val[:, 1].astype(int)], val[:, 2])
        if v < best_val - 1e-4:
            best, best_val, best_epoch = now, v, epoch
        elif epoch - best_epoch >= PATIENCE:
            break
    return (table(), epochs) if val is None else (best, best_epoch, best_val)


def main():
    rng = np.random.default_rng(SEED)
    print("=" * 60)
    print("TeamMatch — Matrix Factorization (employee × domain)")
    print("=" * 60)

    employees = pd.read_csv(DATA_DIR / "employees.csv")
    projects = pd.read_csv(DATA_DIR / "projects.csv")
    hist = pd.read_csv(DATA_DIR / "historical_assignments.csv")

    hist["domain"] = hist["project_id"].map(dict(zip(projects["project_id"], projects["domain"])))
    hist = hist.dropna(subset=["domain"]).reset_index(drop=True)
    hist["composite"] = (hist["pm_review"] + hist["peer_collaboration_avg"] + hist["delivery_score"]) / 3.0

    # Index maps for all employees and all domains seen in projects.
    emp_ids = list(employees["employee_id"])
    domains = sorted(projects["domain"].unique().tolist())
    emp_idx = {e: i for i, e in enumerate(emp_ids)}
    dom_idx = {d: j for j, d in enumerate(domains)}
    n_users, n_items = len(emp_ids), len(domains)

    ratings = np.column_stack([hist["employee_id"].map(emp_idx), hist["domain"].map(dom_idx), hist["composite"]]).astype(float)
    n_cells = len(hist.groupby(["employee_id", "domain"]))
    density = 100 * n_cells / (n_users * n_items)
    print(f"Employees: {n_users} | Domains: {n_items} | reviews: {len(ratings)} "
          f"| observed (emp,domain) cells: {n_cells} ({density:.1f}% dense)")

    # Train / validation / test split of the reviews
    perm = rng.permutation(len(ratings))
    n_test = int(len(ratings) * TEST_FRAC)
    test, rest = ratings[perm[:n_test]], ratings[perm[n_test:]]
    n_val = int(len(rest) * VAL_FRAC)
    val, train = rest[:n_val], rest[n_val:]
    print(f"Train: {len(train)} | Val: {len(val)} | Test: {len(test)}")
    tu, ti = test[:, 0].astype(int), test[:, 1].astype(int)

    # ---- Baselines (they may use the validation slice too: they have nothing to tune) ----
    mu = rest[:, 2].mean()
    seen = pd.DataFrame(rest, columns=["u", "i", "r"])
    domain_mean = seen.groupby("i")["r"].mean()
    own_mean = seen.groupby(["u", "i"])["r"].mean()
    rmse_global = rmse(np.full(len(test), mu), test[:, 2])
    rmse_domain = rmse([domain_mean.get(i, mu) for i in ti], test[:, 2])
    rmse_own = rmse([own_mean.get((u, i), mu) for u, i in zip(tu, ti)], test[:, 2])

    # ---- Matrix Factorization with biases (SGD) -----------------------------
    tried = []
    for k, reg in CANDIDATES:
        _, epochs, v = fit(train, n_users, n_items, k, reg, MAX_EPOCHS, val)
        print(f"  k={k} reg={reg}: best validation RMSE {v:.4f} at epoch {epochs}")
        tried.append((v, k, reg, epochs))
    _, k, reg, epochs = min(tried)
    table, _ = fit(rest, n_users, n_items, k, reg, epochs)
    rmse_mf = rmse(table[tu, ti], test[:, 2])
    lift = 100 * (rmse_domain - rmse_mf) / rmse_domain

    print("\nHeld-out test RMSE (lower is better):")
    print(f"  global mean                         : {rmse_global:.4f}")
    print(f"  domain mean                         : {rmse_domain:.4f}")
    print(f"  the engineer's own mean in the domain: {rmse_own:.4f}")
    print(f"  matrix factorization (k={k}, reg={reg}) : {rmse_mf:.4f}")
    print(f"  -> MF improves on the domain mean by {lift:.1f}%")

    # ---- A prediction for every past assignment by a model that did not see it ----
    fold = rng.permutation(len(ratings)) % FOLDS
    heldout = np.zeros(len(ratings))
    for f in range(FOLDS):
        part, _ = fit(ratings[fold != f], n_users, n_items, k, reg, epochs)
        out = ratings[fold == f]
        heldout[fold == f] = part[out[:, 0].astype(int), out[:, 1].astype(int)]
    pd.DataFrame({"employee_id": hist["employee_id"], "project_id": hist["project_id"],
                  "mf_prediction": heldout.round(3)}).to_csv(DATA_DIR / "mf_heldout.csv", index=False)

    # ---- The model for the app learns from ALL reviews --------------------------
    # MF generalises across domains WITHIN a row (the lecture point: aptitude
    # transfers between related domains), so every exported employee gets all 11
    # domain predictions. But employees with NO history get NO row — they are a
    # genuine cold-start cohort whose CF signal correctly falls back to the
    # historical average (or the onboarding assessment once they take it).
    table, _ = fit(ratings, n_users, n_items, k, reg, epochs)
    observed = set(hist["employee_id"])
    export_ids = [e for e in emp_ids if e in observed]
    out = pd.DataFrame(table[[emp_idx[e] for e in export_ids]].round(3), columns=domains)
    out.insert(0, "employee_id", export_ids)
    out_path = DATA_DIR / "mf_employee_domain.csv"
    out.to_csv(out_path, index=False)
    print(f"  exported MF rows for {len(export_ids)}/{n_users} employees "
          f"({n_users - len(export_ids)} cold-start employees have no row)")

    metrics = {
        "model": "matrix_factorization_biased_sgd",
        "axis": "employee_x_domain",
        "latent_factors": k,
        "learning_rate": LR,
        "regularization": reg,
        "epochs_trained": epochs,
        "n_employees": n_users,
        "n_domains": n_items,
        "n_reviews": len(ratings),
        "n_observed_cells": n_cells,
        "density_pct": round(density, 2),
        "n_train": len(rest),
        "n_test": len(test),
        "rmse_global_mean": round(rmse_global, 4),
        "rmse_domain_mean": round(rmse_domain, 4),
        "rmse_own_domain_mean": round(rmse_own, 4),
        "rmse_mf": round(rmse_mf, 4),
        "mf_lift_over_domain_mean_pct": round(lift, 2),
    }
    (DATA_DIR / "mf_metrics.json").write_text(json.dumps(metrics, indent=2))

    print(f"\nWrote {out_path}, mf_heldout.csv and mf_metrics.json")
    print("=" * 60)


if __name__ == "__main__":
    main()
