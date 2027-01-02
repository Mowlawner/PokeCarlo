"""Power of the prediction test by simulation (stdlib + numpy). Model: P(set won by X) = sigmoid(b_r * rating_diff/100 + b_z * z), z = the pilot's standardized logit prediction (measured,
so measurement noise is already in b_z), rating_diff ~ N(0, 1.2) per 100 points (ladder games at ratings around 1100-1900 pair players of similar rating), b_r = 0.58 per 100 points (Elo).
A test 'passes' when the lower end of the 95% interval of b_z (Wald, inflated by the design effect of the player/team caps) is above 0. Usage: pred_power.py"""
import numpy as np

def fit(X, y, it=25):
    b = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ b)); W = p * (1 - p); g = X.T @ (y - p); H = X.T @ (X * W[:, None]) + 1e-9 * np.eye(len(b)); b = b + np.linalg.solve(H, g)
    p = 1 / (1 + np.exp(-X @ b)); H = X.T @ (X * (p * (1 - p))[:, None]); return b, np.sqrt(np.diag(np.linalg.inv(H)))

def power(n, bz, rho=0.2, deff=1.15, reps=1500, seed=1):
    rng = np.random.default_rng(seed); hit = 0
    for _ in range(reps):
        r = rng.normal(0, 1.2, n); z = rho * r / 1.2 + np.sqrt(1 - rho ** 2) * rng.normal(0, 1, n); y = (rng.random(n) < 1 / (1 + np.exp(-(0.58 * r + bz * z)))).astype(float)
        b, se = fit(np.c_[r, z], y); hit += b[1] - 1.96 * se[1] * np.sqrt(deff) > 0
    return hit / reps

if __name__ == "__main__":
    print("sets needed for 80% power (lower 95% end of b_z above 0), rating/pilot correlation 0.2, design effect 1.15")
    for name, bz in (("weak b_z=0.10 (odds x1.11 per SD, AUC gain about 0.02)", 0.10), ("moderate b_z=0.25 (odds x1.28 per SD, AUC gain about 0.05)", 0.25)):
        for n in (300, 500, 800, 1200, 2000, 3000, 4000):
            pw = power(n, bz, reps=600)
            print(f"  {name}: {n:5d} sets -> power {pw:.2f}")
