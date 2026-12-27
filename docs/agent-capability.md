# Agent capability

What a service offers to an AI agent or a person calling it, what each call is declared to risk,
need and cost, and which calls a policy lets through.

## Competency questions

Written before the classes. The module is done when data using it can answer each one.

1. Which capabilities are declared able to spend money, in which modes, by what cost model, and what
   estimates the cost?
2. Under a given policy, which capabilities need approval, in which mode, and why?
3. Which check refused this request, and which other checks failed?
4. Which capabilities may the HTTP and MCP surfaces call under a policy, and which are marked
   read-only or destructive?
5. Which capabilities provide this logical name or concept tag?

## Scope

In: services and their capabilities; operation modes; risk classes; approval needs; cost models, cost
caps and estimators; policies with allow and deny lists, surface limits, approval rules and budgets;
project policies that only tighten; approval grants; policy decisions with the check that refused;
read-only and destructive hints; logical names and concept tags.

Waiting: authorisation scopes, skills, claims graded by evidence, and everything about runs, retries,
locks and spending records.

## Limits

- A capability states what is **declared**. It may be wrong about what the software does. A call that
  spends a provider's credits and declares no cost is missing from question 1.
- Refusal decisions exist here only as invented example data. No recorded decision of a real gateway
  is in the catalog, so question 3 has no answer on real data.
