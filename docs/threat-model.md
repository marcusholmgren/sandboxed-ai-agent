# Threat Model: Finance & Insurance AI Agent (Top 5 Blast-Radius Risks)

**Context:** An AI agent that evaluates claims/decisions and runs generated code in a finance or insurance environment (Week 1 goal: a Dockerized Python/FastAPI sandboxed runner with a read-only filesystem, disabled network egress, and automated test validation).

---

## 1. Hallucinated or Ungrounded Decisions

**Risk:** The agent fabricates facts, misreads policy terms, invents evidence, or cites non-existent records when evaluating a claim or generating calculation logic.

**Blast Radius:**
- Wrongful denials leave policyholders without coverage they are entitled to, creating legal, regulatory, and reputational damage.
- Wrongful approvals lead to direct financial loss and distorted actuarial/reserve figures.
- In code-execution flows, a subtle hallucinated formula (e.g., wrong deductible or coverage cap) can silently affect thousands of claims before it is caught.

**Mitigations:**
- Require structured citations to verified source documents and deterministic rule outputs rather than free-form LLM reasoning.
- Run automated test validation against known ground-truth claim fixtures before accepting agent-generated code or patches.
- Route low-confidence, high-value, or edge-case decisions to human review.

---

## 2. Algorithmic Bias & Discriminatory Decision Criteria

**Risk:** The agent bases decisions on protected attributes (directly or via proxies) rather than legitimate underwriting or claims merit—for example, letting a policyholder's name, postal code, or writing style influence a car theft claim assessment.

**Blast Radius:**
- Violates fair-lending, anti-discrimination, and insurance regulation (fines, mandatory remediation, license risk).
- Erodes customer trust and exposes the organization to class-action or individual legal challenges.
- Because the bias can be hidden inside free-text reasoning or opaque code, it can systematically skew outcomes at scale while appearing plausible case-by-case.

**Mitigations:**
- Strip or pseudonymize unnecessary personal identifiers (such as names) before passing claim data to the agent.
- Enforce explicit, auditable decision criteria and run automated fairness/parity checks across demographic proxies on test suites.
- Maintain full decision logs so every factor used in a claim evaluation can be inspected and audited.

---

## 3. AML, CTF, and Sanctions Evasion

**Risk:** Fraudsters exploit gaps or manipulation (including prompt injection embedded in claim documents) in AI-evaluated decisions to move illicit funds, approve staged/synthetic claims, or route payouts to sanctioned entities—enabling money laundering (AML) or counter-terrorist financing (CTF).

**Blast Radius:**
- Severe regulatory penalties, criminal liability, loss of banking/payment partnerships, and potential suspension of operating licenses.
- High-velocity automated approvals amplify exposure: an attacker who finds one bypass can replay it rapidly across many claims or accounts.
- Reputational fallout from facilitating illicit finance is often irreversible.

**Mitigations:**
- Never let the AI agent bypass deterministic AML, KYC, sanctions-screening, and fraud-scoring controls.
- Treat all external claim inputs (PDFs, descriptions, emails) as untrusted data to defend against prompt injection.
- Enforce hard payout thresholds, rate limits, and mandatory human sign-off for flagged or anomalous cases.

---

## 4. Sensitive Data Exfiltration (PII & Financial Records)

**Risk:** Because finance and insurance workflows handle highly sensitive data (names, bank details, national IDs, medical/police reports, internal pricing models), an agent running generated code could leak that data—either accidentally (verbose logging, debug dumps, wrong output path) or maliciously via prompt injection or compromised dependencies.

**Blast Radius:**
- Triggers mandatory breach notifications and major privacy fines (e.g., GDPR, financial privacy rules).
- Exposes policyholders to identity theft and fraud.
- Leaking proprietary underwriting models or claims logic creates competitive and security exposure.

**Mitigations:**
- Disable network egress completely inside the execution container so generated code cannot phone home.
- Use minimal, anonymized, or scoped inputs; never mount production secrets, credentials, or unrelated tenant data into the sandbox.
- Sanitize stdout, stderr, and returned artifacts before exposing them outside the runner.

---

## 5. Unauthorized State Mutation & Logic Tampering

**Risk:** An agent executing code with overly broad permissions modifies core systems directly—mutating ledgers, triggering unauthorized payouts, deleting audit logs, or altering validation tests so broken or malicious code appears to pass.

**Blast Radius:**
- Direct, potentially irreversible financial loss from erroneous or fraudulent mass payouts.
- Corrupted financial records and broken audit trails make incident response, forensics, and regulatory reporting extremely difficult.
- Compromised tests create a false sense of safety, allowing silent defects to persist in production.

**Mitigations:**
- Run the agent inside an isolated, read-only container with no write access to production databases, payout queues, or host paths.
- Keep test suites and acceptance checks immutable and owned by the runner, outside the agent's writable workspace.
- Enforce least-privilege, read-only credentials (or none at all) and require human approval or deterministic pipelines to apply accepted patches.

---

## Summary: Mapping Risks to Week 1 Sandbox Controls

| # | Blast-Radius Risk | Primary Category | Key Sandbox / Runner Control |
|---|-------------------|------------------|------------------------------|
| 1 | Hallucinated or ungrounded decisions | Decision Integrity | Automated test validation & grounded fixtures |
| 2 | Algorithmic bias & discriminatory criteria | Fairness & Compliance | Pseudonymized inputs, explicit rules, audit logs |
| 3 | AML, CTF, and sanctions evasion | Financial Crime | Deterministic screening gates, untrusted-input isolation, human sign-off |
| 4 | Sensitive data exfiltration | Confidentiality | Network egress disabled, scoped inputs, output sanitization |
| 5 | Unauthorized state mutation & logic tampering | System Integrity | Isolated read-only container, immutable test suite, least privilege |
