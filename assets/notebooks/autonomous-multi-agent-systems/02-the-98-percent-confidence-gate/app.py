import gradio as gr

WEIGHTS = {
    "Clarity": 0.30,
    "Verification": 0.25,
    "Measurability": 0.20,
    "Tooling": 0.15,
    "Evidence": 0.10,
}


def calculate_confidence(clarity, verification, measurability, tooling, evidence):
    scores = {
        "Clarity": clarity,
        "Verification": verification,
        "Measurability": measurability,
        "Tooling": tooling,
        "Evidence": evidence,
    }

    total = sum(scores[k] * WEIGHTS[k] for k in scores)

    if total >= 0.98:
        decision = "✅ Execute autonomously"
        advice = "All five factors are sufficient. Proceed."
    elif total >= 0.90:
        decision = "⚠️ Proceed with caution"
        advice = "Score is high but below the 98% execution threshold. Review the gaps below before starting."
    elif total >= 0.75:
        decision = "🟠 Escalate — significant gaps"
        advice = "Execution readiness is insufficient. Escalate to human review with the gap report below."
    else:
        decision = "🔴 Stop — do not execute"
        advice = "Execution confidence is too low. Address all gaps before attempting this task."

    gap_lines = []
    for factor, score in scores.items():
        weighted = score * WEIGHTS[factor]
        max_weighted = WEIGHTS[factor]
        gap = max_weighted - weighted
        if gap > 0.005:
            gap_lines.append(
                f"- **{factor}** ({int(WEIGHTS[factor]*100)}%): "
                f"scored {score:.2f} → {weighted:.3f} of max {max_weighted:.2f} "
                f"*(gap: −{gap:.3f})*"
            )

    gap_text = (
        "\n".join(gap_lines)
        if gap_lines
        else "No gaps — all factors at maximum contribution."
    )

    return f"""## {decision}

**Confidence Score: {total:.1%}**

{advice}

---

### Gap Analysis

{gap_text}

---

### Threshold Reference

| Threshold | Decision |
|-----------|----------|
| ≥ 98% | ✅ Execute autonomously |
| 90–97% | ⚠️ Review before proceeding |
| 75–89% | 🟠 Escalate |
| < 75% | 🔴 Stop |

---

*The 98% threshold is calibrated against known failure modes. It is a floor, not a guarantee.*

*[Read the full framework →](https://sriharshacr.github.io/blogs/autonomous-multi-agent-systems/the-98-percent-confidence-gate/)*
"""


with gr.Blocks(title="Execution Confidence Gate Calculator") as demo:
    gr.Markdown("""
# Execution Confidence Gate Calculator

**Should your agent act or escalate?**
Score the five execution readiness factors and get a routing decision.

From the series [Autonomous Multi-Agent Systems](https://sriharshacr.github.io/blogs/autonomous-multi-agent-systems/) · [Connecting Dots 👉](https://sriharshacr.github.io/blogs/)
""")

    with gr.Row():
        with gr.Column(scale=1):
            gr.Markdown("### Score each factor\n`0.0` = missing · `0.5` = partial · `1.0` = complete")
            clarity = gr.Slider(0.0, 1.0, value=0.5, step=0.05,
                                label="Clarity (30%) — Success criteria explicit and testable?")
            verification = gr.Slider(0.0, 1.0, value=0.5, step=0.05,
                                     label="Verification (25%) — Can success be confirmed independently?")
            measurability = gr.Slider(0.0, 1.0, value=0.5, step=0.05,
                                      label="Measurability (20%) — Can progress be measured?")
            tooling = gr.Slider(0.0, 1.0, value=0.5, step=0.05,
                                label="Tooling (15%) — Required tools validated on this task?")
            evidence = gr.Slider(0.0, 1.0, value=0.5, step=0.05,
                                 label="Evidence (10%) — Has this pattern succeeded before?")

        with gr.Column(scale=1):
            result = gr.Markdown()

    all_sliders = [clarity, verification, measurability, tooling, evidence]
    for s in all_sliders:
        s.change(fn=calculate_confidence, inputs=all_sliders, outputs=result)

    gr.Markdown("""
---

### When this gate misleads you

**You can game it.** All factors are self-assessed. Setting every slider high to avoid escalation gives false confidence, not safety.

**High evidence, changed context.** A task run successfully last week scores 1.0 on evidence — but if a dependency or rate limit changed since then, historical success doesn't protect you.

**Verification score ≠ test quality.** Automated tests score 1.0. Tests that always pass regardless of output also score 1.0 and catch nothing.

**Unknown unknowns score zero.** The gate measures what you can observe. A silently revoked API permission, an upstream schema change — none of these appear in the scoring at all.
""")


if __name__ == "__main__":
    demo.launch()
