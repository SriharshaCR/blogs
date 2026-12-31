---
layout: post
title: "Why Your AI Agent Keeps Spamming (And How Hash-Based Dedup Fixes It)"
date: 2026-12-31
description: "An AI agent posted 95 near-identical comments in 5 days. The fix was hash-based deduplication—but choosing what to hash is the real design problem."
image: /assets/images/agent-spam-problem/image-hero.webp
image_alt: "A GitHub issue thread flooded with identical bot comments, with a single hash-gate diverting the duplicates"
audience: "Engineers building autonomous/agentic loops in production"
tags: [ai-agents, llm-idempotency, deduplication, agent-reliability, lessons-learned]
permalink: /blog/agent-spam-problem/
---

95 identical comments. 5 days. One autonomous agent asking the same question over and over.

Here's what broke, how I fixed it, and why choosing what to hash is harder than writing the hash function.

---

## Key Takeaways

- **The problem:** LLM-based "is this the same?" checks fail because slight rewording registers as "different" → spam
- **The fix:** Hash stable state (what matters) and skip on match — but defining "stable state" is the trade-off
- **The trap:** Too fine = still spam. Too coarse = suppressed updates when things actually change.

---

## What Happened

I run an autonomous monitoring agent — the same kind that [curates a decision knowledge base](/blog/decision-archaeology-kba/) with minimal human oversight. Every 30 minutes, it checks unresolved issues, assesses status, and posts questions.

The prompt had an idempotency rule: *"If your last comment reflects current state, skip."*

Over 5 days, it posted 95 near-identical comments on one issue.

**Sample spam:**
```text
Run 1: "Status assessment. Questions: [A, B, C]"
Run 2: "Status assessment. Questions: [A, B, C]"
Run 3: "Status assessment. Questions: [A, B, C]"
...95 times
```

Same questions. Same assessment. Posted every 30 minutes for 5 days straight.

---

## Why "Does This Look the Same?" Fails

The idempotency rule asked the LLM: *"Is your current output the same as the last comment?"*

LLMs can't reliably judge marginal sameness because:

**1. Slight rewording = "different"**
- Run 1: "Need clarification on X"
- Run 2: "Clarification needed for X"
- LLM: "These differ" → posts again

**2. Timestamps differ**
- Run 1: "As of Dec 25..."
- Run 2: "As of Dec 26..."
- LLM: "Date changed" → posts again

**3. Structure variations**
- Run 1: Question A, then B, then C
- Run 2: Question B, then A, then C (same questions, different order)
- LLM: "Order changed" → posts again

**4. Confidence numbers drift**
- Same issue. Same evidence. Different runs.
- Confidence ranged: 72% → 78% → 92% → 74%
- LLM: "Numbers changed" → posts again

The LLM was asked to compare fuzzy natural language output — and failed exactly where it matters most: detecting marginal differences.

---

## The Cost

**Signal buried:** 95 spam comments made the actual thread unreadable
**Delayed response:** Took 5 days to notice the real state had changed
**Trust broken:** System appeared buggy, not intelligent
**Money wasted:** 95 unnecessary API calls
**User frustration:** Critical questions buried in noise

This wasn't specific to my setup. It's a universal failure mode in any autonomous system using LLM judgment for idempotency.

---

## The Fix: Hash Stable State (But What's "Stable"?)

**Core idea:** Stop asking "does this look the same?" Start asking "is the state fingerprint identical?"

![Flow diagram: the agent's raw output is reduced to a stable-state fingerprint, hashed, and compared to the last hash — identical hashes skip the post, a changed hash posts.]({{ '/assets/images/agent-spam-problem/image-inline.webp' | relative_url }})

### The Hard Part: Defining Stable State

What actually matters? Not prose. Not timestamps. Not structure.

For my monitoring loop: **the list of unanswered questions.**

**Why questions, not confidence scores?**

Confidence drifted wildly (72% → 92% → 74%) across runs with identical evidence. That's noise, not signal. If I included confidence in the hash, I'd still get 95 comments (every drift = new hash = post again).

**The trade-off I made:** Ignore confidence entirely. Hash only the question list.

```python
import hashlib

def compute_state_hash(unanswered_questions: list[str]) -> str:
    # Sorted list = same questions in any order produce same hash
    state = "|".join(sorted(unanswered_questions))
    return hashlib.md5(state.encode()).hexdigest()[:8]
```

**Example:**
- Input: `questions=["A", "B", "C"]`
- State string: `"A|B|C"`
- Hash: `a3f9b2c1`

### Embedding the Fingerprint

Every comment gets an invisible marker:

```markdown
Status assessment. Questions: [A, B, C]

<!-- state-hash: a3f9b2c1 -->
```

HTML comments aren't shown to readers. Parseable by regex.

### Hard Skip on Match

Before posting:

```python
last_hash = extract_hash(last_comment)  # regex: <!-- state-hash: (\w+) -->
current_hash = compute_state_hash(questions)

if last_hash == current_hash:
    skip()  # No LLM judgment — deterministic gate
```

Same inputs = same hash = skip. No LLM involved.

---

## Why This Works (and What It Costs)

**Before:** 95 comments over 5 days
**After:** 3 comments over 5 days (each when a question was answered)

The agent still runs every 30 minutes. It just doesn't post unless the hash changes.

**Benefits:**
- **Deterministic:** Same inputs always produce same hash (no LLM drift)
- **Cheap:** Regex match vs full LLM comparison
- **Invisible:** HTML comment not shown to users
- **Auditable:** Hash in comment = state fingerprint

**The trade-off I accepted:**

By excluding confidence from the hash, I traded spam risk for suppression risk.

**What I gained:** No more spam when confidence drifts 72% → 92% on the same questions.

**What I risked:** If confidence changed *because* of real new evidence (not drift), and questions stayed the same, the agent wouldn't post — [a silent failure of a different kind](/blog/silent-failure-in-agentic-system/), where the agent runs but says nothing when it should.

For my loop, that's the right trade. Confidence drift was pure noise. The signal was: *"which questions remain unanswered?"*

**For your loop, the answer might differ.** A monitoring alert where severity jumps from WARNING to CRITICAL? You'd hash severity + incident ID. Too coarse (incident ID only) and you suppress the escalation. Too fine (full alert text) and you're back to spam.

Defining stable state is where the judgment lives — not in the hash function.

---

## The Broader Failure Mode

After fixing this, I spotted the same failure in tools I didn't build:

**CI/CD bots on PRs:** Linter warnings re-posted 10+ times because "this comment looks different."

**Monitoring systems:** Alerts re-firing on acknowledged incidents because the bot can't tell if it already notified.

Each one asks an LLM "have I done this before?" instead of keeping a deterministic record.

---

## The Design Rule (And Its Limit)

> **If an autonomous system can produce the same output twice, it needs a deterministic gate — not a probabilistic one.**

**Probabilistic gates fail:**
- "Does this look the same?" (LLM judgment)
- "Is this similar?" (embedding distance)

**Deterministic gates don't:**
- Hash match (content fingerprint)
- Sequence counter (run ID)
- State machine (explicit states)

**But deterministic gates require you to define "same."** That definition encodes a trade-off:

- Hash too much (full text, timestamps, formatting) = still spam
- Hash too little (ignore real state changes) = suppressed updates

The hash function is 3 lines. Choosing what goes into it is the design problem — and the gate itself is just one more piece of [agent scaffolding](/blog/ai-agent-scaffolding-four-failures/), the harness that decides which failures reach production.

---

## One More Thing: Collision Risk

The code uses `md5(...)[:8]` — a 32-bit truncation. At my scale (a few agents, dozens of issues), collision risk is negligible.

If you're running thousands of agents across thousands of issues, consider:
- Full 128-bit hash (no truncation)
- SHA-256 for cryptographic collision resistance
- Append a sequence number as a tiebreaker

I didn't need it. You might. That's another trade-off.

---

## What to Check in Your System

**Do your autonomous loops post/comment/alert repeatedly?**
Check if they use LLM judgment for "is this the same?" If yes, that's your time bomb.

**Can you define stable state in one sentence?**
Not "the whole output." The part that represents real change. For me: unanswered question list. For a CI bot: test results + file hash. For an alert: incident ID + severity. If you can't name it, you can't hash it.

**What would you suppress if you hash too coarsely?**
My risk: confidence jumps on same questions. Your risk: severity escalation? New error type? Timeline slippage? Name the false-negative before you pick the hash input.

**Have you tested your gate at scale?**
One run = works. Ten runs = works. 240 runs = breaks. Idempotency bugs don't show up in unit tests.

---

## Three Questions for Reflection

**What's your stable state?**
Walk through one of your autonomous loops. What actually changes when the system should post again? Not the prose—the signal. Can you name it in one line? That's your hash input. If you can't, you're not ready to dedupe yet.

**What's your false-negative scenario?**
You hash too coarsely and the agent goes silent when it shouldn't. What happens? For me: confidence drift ignored, fine. For you: missed escalation? Undetected outage? Name the danger before you exclude something from the hash.

**How would you know if your gate failed?**
Not "the agent posted." "The agent spammed" vs "The agent went silent when it should've spoken." Do you have observability for both? A spam detector is easy (count comments). A silence detector requires tracking what *should* have happened.

---

**The fix was ten lines; the hash itself, three. Choosing what to hash was the hard part. If your agent can say the same thing twice, you need a gate—but the gate's design encodes a trade-off you can't avoid.**
