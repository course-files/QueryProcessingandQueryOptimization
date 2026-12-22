# Case 7: Deleting an Index Took Down a Payment API

## Module: Query Processing and Query Optimization

## Learning Outcome

By the end of this case, you should be able to:

- **Explain** how physical database structures such as indexes influence query execution cost and how database performance problems can cascade into application-level outages.

## Case type: Real incident, adapted for teaching

> **Important:** This is a lecturer-created teaching case based on [Stripe's](https://web.archive.org/web/20151013214401/https://support.stripe.com/questions/outage-postmortem-2015-10-08-utc) public incident report. It has been paraphrased and reorganized for classroom use.

## Original technical incident report

**Stripe Support (From Internet Archive):**  
https://web.archive.org/web/20151013214401/https://support.stripe.com/questions/outage-postmortem-2015-10-08-utc

An indexed copy on **[Postmortem.io](https://postmortem.io)**: [https://postmortem.io/incidents/stripe--2015-10-08--outage-postmortem/](https://postmortem.io/incidents/stripe--2015-10-08--outage-postmortem/)

---

## 1. Business context

Stripe operates payment infrastructure used by businesses to process payments through APIs.

Its API performance depends heavily on database performance.

The organisation routinely performs database maintenance and schema changes, including creating and removing indexes.

An index is not merely a database object.

It can be a critical component of the execution strategy selected by the DBMS.

---

## 2. The planned change

A developer was working on database performance improvements.

The intended migration was conceptually:

```text
1. Create replacement index
2. Confirm replacement works
3. Remove obsolete index
```

However, the internal tooling represented the operation as separate requests.

The deletion request did not clearly communicate that it depended on the successful creation of the replacement index.

A database operator later processed the deletion request.

The old index was removed from production.

---

## 3. What happened next?

Some API operations depended heavily on the removed index.

Without the index, the database had to perform substantially more expensive work.

Queries became slow.

Slow queries consumed application workers.

Application workers became unavailable to process other requests.

The incident therefore propagated:

```text
Index removed
      |
      v
Query becomes expensive
      |
      v
Database latency increases
      |
      v
API workers wait
      |
      v
Worker pool starvation
      |
      v
Unrelated API requests fail
```

Approximately two thirds of API operations failed during the incident.

---

## 4. Why rebuilding the index was not an immediate solution

The engineering team began rebuilding the index.

However, rebuilding the index required significant time.

Therefore, the system needed a temporary mitigation strategy.

The team modified the application so that affected requests could avoid the slow path and return degraded responses.

Eventually:

- the index rebuild completed;
- application performance recovered;
- normal operation resumed.

---

## 5. Why this is a query-optimization case

Students should recognise the difference between:

> "The SQL query is logically correct."

and

> "The SQL query has an efficient physical execution strategy."

The DBMS can produce correct results using:

- an index scan;
- a sequential scan;
- a hash join;
- a nested-loop join;
- a sort;
- other operators.

Indexes influence the cost of those alternatives.

The incident therefore connects:

**SQL → query optimisation → access paths → indexes → execution cost → application performance**

---

## 6. Questions for class discussion

### A. Indexes

1. What problem does an index solve?
2. Why can an index dramatically reduce query cost?
3. Why does an index not automatically improve every query?
4. What are the costs of maintaining an index?
5. How can an index become critical to application availability?

### B. Query processing

6. What does the query optimiser do?
7. What is an execution plan?
8. What is an access path?
9. How might a DBMS choose between an index scan and a sequential scan?
10. What information does the optimiser need to estimate cost?

### C. Performance

11. Why can one slow query affect unrelated API requests?
12. What is worker-pool starvation?
13. How can database latency propagate into application-level failure?
14. How would you identify whether the database or application tier is the bottleneck?

### D. Operational safety

15. Should production indexes ever be deleted manually?
16. What evidence should be required before deleting an index?
17. How should schema migration dependencies be represented?
18. What rollback mechanism should exist for index changes?
19. Could the database automatically detect that an index is critical?

### E. Design

20. Should an index migration be treated as a code deployment?
21. How would you safely remove an index in a production system?
22. What monitoring should be performed during the migration?

---
