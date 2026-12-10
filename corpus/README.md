# The Larkspur corpus

Eighty-one documents from **Larkspur**, a payments company that does not
exist: its employee handbook, engineering docs, runbooks, product docs,
postmortems and FAQs. Everything in the course retrieves from these files,
and the eval sets in `eval/` ask questions about them.

They were written for this course, so every fact is checkable: if the
service says the meal limit is EUR 60 a day, you can open
`handbook/expenses.md` and see whether it's right. The documents are
deliberately realistic in the ways that make retrieval hard: two policies
exist in an old and a new version, several runbooks share most of their
vocabulary, some answers sit deep inside long pages, and some are tables.

Each file starts with a small front matter block:

```
---
title: Expenses policy (2025)
tags: [handbook, money]
updated: 2025-01-10
superseded_by: handbook/expenses.md
---
```

A document's **source**, its path relative to this folder (for example
`handbook/expenses.md`), is its identity everywhere: in the database, in
search results, in citations and in the eval sets.

The corpus is fiction written for this course and may be reused under the
same licence as the rest of the repository.
