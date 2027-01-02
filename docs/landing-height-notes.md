# The landing page height budget, and how to measure it

The landing page was cut from 4417 px to 2564 px of scroll height at 1600 px wide between
1 and 2 January, with every figure, status label and failure name still on the page. This note
records what was measured and the two findings that decided where the height actually was, so
the next trim does not repeat the guesses.

## How it is measured

Open the live page at 1600 px wide, let it hydrate (the first read returns before the client
components mount and reports about 800 px), then read `document.querySelector("main").scrollHeight`.
The document element does not scroll; `main` is the scroll container, so `document.documentElement.scrollHeight`
reports the viewport height and is wrong.

`app.suspension-lab.workers.dev` serves the studio's payload verbatim and can stand in when the
studio host itself is unreachable from the measuring browser. Check the build stamp before trusting
a number from either address.

## The measurements

| Cut | Hero | Flagships | Measured panel | Claims | Total |
| --- | --- | --- | --- | --- | --- |
| before | 533 | 1328 | 1738 | 818 | 4417 |
| #864 (panel and chart trim) | 533 | 1328 | 683 | 522 | 3065 |
| #865 (Twin card loses its list) | 533 | 1126 | 683 | 522 | 2864 |
| #866 (Twin detail and open claims behind disclosures) | 521 | 887 | 658 | 297 | 2564 |

At 1280 px wide the same page measured 2581 px after #866, so the wide view is the one with room
to give, not the narrow one.

## Two findings worth keeping

**The flagship cards are a stretched grid, and both measure the same height.** After #866 each
card measured 617 px, and each card's children summed to 615 px. The grid row stretches both cards
to whichever one is intrinsically taller, so trimming the shorter card moves nothing at all. Before
trimming a card, measure the other one and the grid row, not the card you are editing.

**Removing a chart from a card can leave the section unchanged.** The ApexSim card lost its trace
chart in the #864 cut and the section barely moved, because the Twin card beside it was already
setting the row height. The chart was not the height; the taller sibling was.

## Where the remaining height is, if it is ever needed

The section padding between the four proof blocks is about 200 px of the 2564. Below that, the
prose that remains is the prose that makes the figures trustworthy: the ApexSim card's assumption
sentence and the Twin card's design-study note. Those were deliberately kept on the page rather
than cut to reach a round number.

## Pins, and what moves them

A pin is the sha256 of the file at that head. Content moves a pin; a rebase only moves one when
the rebase changes content, which it does not when it applies the same diff to the same blob.

#845 was merged with a note that said master had re-certified quarter_car.py after the branch
forked, and that this was why the pin moved. That was wrong, and it is worth recording because it
is the kind of wrong that gets inherited: 86a52772 is an ancestor of the branch's base and master's
copy of the file is the same blob as the base's copy, so master never moved that file under the
branch at all. The pin moved because of the branch's own withhold-both commit, which changed the
file's content. The predecessor hash recorded beside the pin has to name the hash of the tree the
branch was cut from; when a branch's "merge master" commit has one parent it was never a merge, and
the base it recorded is the point it started from rather than where master had got to.

The 6d5092ce figure that appeared in an earlier sign-off is withdrawn as superseded rather than
corrected: it is not the hash of any version of that file in the branch's current history.
