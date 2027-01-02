# The open pull-request backlog, and what "the queue is clear" means

On 2 January 2027 the repository had **203 open pull requests**. On the first page of 100, 24 were
drafts and 76 were marked ready, and the oldest of those go back to mid-December. The freeze queue
that was worked through on 1 and 2 January is a different thing: it was the named set of branches
carrying the freeze-scope work, and every one of those is merged and deployed.

So "the queue is clear" means the freeze queue is clear. It does not mean the repository is clean,
and anyone reading it later should not assume it does.

## Why the backlog is not being merged in the freeze window

The freeze scope is no new features, plus defects that stop the app being usable. An older feature
branch is neither of those, and merging unrun branches against a master that has moved a long way
since they were cut is the fastest way to break an app that is being stabilised. The decision on
2 January was that the whole backlog waits until after 5 January, including the branches that are
marked ready and including #831 and #832, which remove the v1 lap-sim modules and are parked for
the same reason.

## How to get the number again

    curl -s "https://api.github.com/search/issues?q=repo:omarmomen1/suspentionlab+is:pr+is:open" | jq .total_count

Per-page listings cap at 100, so the search endpoint is the one that gives the true count.
