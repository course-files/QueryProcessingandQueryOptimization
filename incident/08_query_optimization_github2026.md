# Case 8: A Routine Schema Migration Became a Production Performance Incident

## Module: Query Processing and Query Optimization

## Learning Outcome

By the end of this case, you should be able to:

- **Diagnose** complex database performance incidents
- **Appraise** query execution and resource contention
- **Evaluate** competing mitigation strategies
- **Design** adaptive operational controls for production database systems

## Case type: Real incident, adapted for teaching

> **Important:** This case is based on GitHub's May 2026 public availability report. It is intentionally written as a capstone investigation rather than as a direct retelling of the company's report.


> **Important:** This is a lecturer-created teaching case based on [GitHub's May 2026 public availability report](https://github.blog/news-insights/company-news/github-availability-report-may-2026/). It has been paraphrased and reorganized for classroom use.

## Original technical incident report

**GitHub Blog:**  
https://github.blog/news-insights/company-news/github-availability-report-may-2026/

An indexed copy on **[Postmortem.io](https://postmortem.io)**: [https://postmortem.io/incidents/github--2026-05-04--availability-report-may-2026/](https://postmortem.io/incidents/github--2026-05-04--availability-report-may-2026/)

---

# 1. Business context

GitHub operates a very large production platform in which database performance affects many customer-facing services.

The platform uses large, heavily accessed database tables.

As part of normal engineering operations, GitHub performs online schema migrations against production databases.

The objective of an online migration is to change database structures while continuing to serve customer traffic.

This creates a fundamental tension:

> Production traffic must continue while the database structure is being changed.

---

# 2. The planned operation

A routine online schema migration was started against a large, heavily accessed table.

For several hours, the migration appeared to be proceeding normally.

The production system was also operating normally.

The team therefore had evidence that:

- the migration was functioning;
- the database remained available;
- customer traffic was being served;
- no immediate severe errors were occurring.

Then normal traffic began increasing toward a weekly peak.

The migration workload and production workload interacted.

---

# 3. The incident

As traffic increased:

- database resource utilisation increased;
- connection capacity became constrained;
- query contention increased;
- requests began waiting;
- dependent services experienced timeouts;
- several GitHub services degraded simultaneously.

The migration itself had not necessarily "failed."

The problem was that its resource consumption was no longer compatible with the production workload at that time.

The incident therefore illustrates a more subtle form of database performance failure:

> A database operation can be individually reasonable but collectively unsafe when combined with production workload.

---

# 4. Conceptual workload model

Reason about the database as handling multiple workloads:

```text
                   Database
                      |
          +-----------+-----------+
          |                       |
          v                       v
    Production queries       Schema migration
          |                       |
          +-----------+-----------+
                      |
                      v
             Shared resources
                      |
       +--------------+--------------+
       |              |              |
       v              v              v
    CPU/IO       Connections       Locks
```

The important question is not:

> "Was the migration efficient?"

It is:

> **"Was the migration efficient enough under the actual production workload?"**

---

# 5. Investigation evidence

Assume the response team has the following observations:

| Observation | Finding |
|---|---|
| Customer traffic | Rising toward weekly peak |
| Migration | Running continuously |
| Database connections | Near capacity |
| Query latency | Increasing |
| Error rate | Increasing |
| Lock time | Elevated |
| Migration progress | Continuing |
| CPU utilisation | High |
| Application timeouts | Increasing |
| Multiple services affected | Yes |

The migration was paused.

Database pressure subsequently declined and dependent services recovered.

---

# 6. The deeper question

The immediate solution was:

> Pause the migration.

But a Master's-level investigation should go further.

You should determine:

1. Why did the migration create enough pressure to affect production?
2. Why was the migration allowed to continue as workload increased?
3. Could the migration have been throttled?
4. Should migrations run only during low-traffic periods?
5. Should the database automatically stop migrations when customer-facing latency rises?
6. How should migration capacity be planned?
7. How should connection capacity be managed?
8. What metrics should determine whether an online migration is safe?

---

# 7. Connection to query processing and optimisation

Students should connect the incident to the DBMS execution model.

A database does not execute only application queries.

It also performs:

- maintenance;
- index creation;
- schema changes;
- statistics collection;
- vacuuming;
- replication;
- background processing.

These activities compete for resources.

The query optimiser may also choose different plans as:

- statistics change;
- data volumes change;
- indexes change;
- system resources change.

Therefore, performance is an interaction between:

**workload + data + physical design + optimiser + resources + concurrency**

---

# 8. Questions for class discussion

## A. Diagnosis

1. What was the immediate cause of the incident?
2. What was the underlying cause?
3. Was the migration itself defective?
4. Why did the incident appear only when traffic increased?
5. Why did connection saturation matter?
6. What evidence would distinguish CPU saturation from connection saturation?
7. What evidence would indicate lock contention?

## B. Query processing

8. What happens inside a DBMS when many queries compete for resources?
9. How does increased concurrency affect query latency?
10. How can queueing arise inside the database?
11. How can one expensive operation affect many otherwise normal queries?
12. What role do execution plans play in database performance?

## C. Optimisation

13. What is cost-based optimisation?
14. What is cardinality estimation?
15. Why can inaccurate cardinality estimates lead to poor execution plans?
16. How could data distribution affect optimiser decisions?
17. What database statistics should be monitored?

## D. Production operations

18. Should an online migration be allowed to run continuously?
19. Should migrations have a resource budget?
20. Should migration tools automatically throttle themselves?
21. What should happen if database latency exceeds a predefined threshold?
22. Should the migration automatically pause?
23. How should a migration resume safely after pausing?

## E. Architectural trade-offs

24. Is running migrations during low-traffic periods sufficient?
25. What if the service operates globally and has no genuinely low-traffic period?
26. Would a separate database replica solve the problem?
27. Could a migration on a replica create a different problem?
28. What is the cost of maintaining separate migration infrastructure?

## F. Capstone questions

29. What is your recommended solution?
30. What evidence supports your recommendation?
31. What new failure mode could your solution introduce?
32. How would you test your proposed solution before production?
33. What monitoring would prove that your solution is working?

---

# 9. Capstone exercise

> **Form a database reliability team. Design a production-safe online migration framework for a high-traffic database.**

The design must specify:

### 1. Pre-migration checks

- table size;
- traffic;
- connection utilisation;
- replication health;
- lock activity;
- available capacity.

### 2. Migration controls

- maximum resource usage;
- batch size;
- rate limits;
- pause/resume;
- timeout;
- rollback strategy.

### 3. Monitoring

Specify at least ten metrics.

### 4. Automatic safety mechanisms

Define the conditions under which the migration should:

- continue;
- slow down;
- pause;
- abort.

### 5. Validation

Explain how the team would prove that the migration did not damage:

- correctness;
- availability;
- performance;
- replication.

---

# 11. Final question for the semester

> **"Is database performance a property of the query, the database, the application, or the workload?"**

A strong Master's-level answer should be:

> **It is an emergent property of the interaction among all of them.**

---
