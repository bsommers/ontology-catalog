# Message routing

How a message bridge decides where a message goes: the brokers it connects, the routes that match a
topic, the rules that screen a message before routing, and what happens to a message that no route
matches. The module follows the bridge in the repository `PostOffice`. It is not a model of an MQTT
broker. That bridge applies MQTT-style topic filters to messages from several kinds of source.

## Competency questions

Written before the classes. The module is done when data using it can answer each one.

1. Which route source filters match the topic of a message?
2. Which action did each screened message get, and from which rule and category?
3. What happened to a message that no route matched?
4. Which deny patterns does a routing configuration apply before routing, from which rule, and with what action?

## Scope

In: broker connections, topic filters, routes, routing configurations, ingress rules and rule
chains, messages, the screening of a message with its action and refusal category, and records of
what a router did with a message.

Waiting:

- A server's publish and subscribe allowlist. No question reads one, and no source holds a
  configured allowlist.
- Sender ledgers, sender reports, strikes and time windows.
- Dead-letter envelopes, budgets, fingerprints and retry limits.
- Circuit breakers, message schemas and conversion.

Out: control messages, signing, rollout, tracing, metrics, quality of service, sessions and delivery
guarantees.
