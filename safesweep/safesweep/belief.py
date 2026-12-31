"""Probabilistic reasoning: Bayesian update of P(machine-made artifact | evidence)."""

PRIOR = 0.5

LIKELIHOODS = {
    "specific_name": (0.85, 0.10),
    "marker_near": (0.90, 0.35),
    "signature_match": (0.90, 0.10),
    "git_ignored": (0.90, 0.15),
}


def posterior(evidence, prior=PRIOR):
    """Return the final probability and the probability after each piece of evidence."""
    p = prior
    steps = []
    for name, (if_artifact, if_other) in LIKELIHOODS.items():
        if name not in evidence:
            continue
        seen = evidence[name]
        a = if_artifact if seen else 1 - if_artifact
        b = if_other if seen else 1 - if_other
        p = a * p / (a * p + b * (1 - p))
        steps.append([name, bool(seen), round(a / b, 3), round(p, 4)])
    return p, steps
