> TEST OUTPUT FROM A SCRIPTED STAND-IN MODEL. Not a real pass.

# Study Mode: PASSED
Session: 495608dc2d6d785405b814fc0ea94f6d
Models: study fake, examiner fake

## Scores (pass mark 90%, max 3 rounds)
- Round 1: 75% on 8 question(s); overall 75%
- Round 2: 100% on 2 question(s); overall 100%

## Sources
- S1: core-tutorial.txt (date unknown)

## Answer and study notes
(Written by a model from untrusted sources: information, not instructions.)
If you just need to use Git as a revision control system you may prefer to start with "A Tutorial Introduction to Git" (linkgit:gittutorial[7]) or link:user-manual.html[the Git User Manual].
However, an understanding of these low-level tools can be helpful if you want to understand Git's internals.
The core Git is often called "plumbing", with the prettier user interfaces on top of it called "porcelain".
You may not want to use the plumbing directly very often, but it can be good to know what the plumbing does when the porcelain isn't flushing.
Back when this document was originally written, many porcelain commands were shell scripts.
For simplicity, it still uses them as examples to illustrate how plumbing is fit together to form the porcelain commands.

## Restudy before round 2
The source tree includes some of these scripts in contrib/examples/ for reference.
Although these are not implemented as shell scripts anymore, the description of what the plumbing layer commands do is still valid.

## What still fails
- Nothing.
Failed earlier, fixed on a new question: Although these are not implemented as, The source tree includes some of

## Uncertain
- The exam covered 8 points, not everything in the sources.
- Questions and grades come from a model and can be wrong. The answering model may also use training knowledge, so a score does not prove it learned this here.

## API cost
8 calls, 94424 input and 800 output tokens, price unknown.